"""
BaseAgent - 通用 ReAct Agent 基类
=================================

V2 改动说明（面试可能问"v1 到 v2 你改了什么"）:
1. 把 v1 的 Agent 抽象成 BaseAgent，PlannerAgent/ResearcherAgent/SynthesizerAgent 都继承它
2. 把 client 创建抽出来，支持 base_url 配置（中转站 / 本地代理 / 官方 API 都能切）
3. run() 方法返回更丰富的信息（不只是 final_text，还有 messages 历史、token 用量）
4. 加入 name 字段，方便日志区分不同 sub-agent
5. 抽象出"是否使用工具"的开关——Synthesizer 不需要工具，只做总结

为什么这么设计？
- 三个 sub-agent 共享 70% 的代码（loop 结构、tool 执行、错误处理）
- 不同点只在于：system prompt、可用工具、输出格式
- 用继承 + 配置参数把不同点参数化，是经典的模板方法模式
"""

import os
import json
from typing import Callable, Optional
from anthropic import Anthropic
from dotenv import load_dotenv

load_dotenv()


class AgentResult:
    """封装 agent 运行结果。

    为什么不只返回 str？
    - sub-agent 之间需要传递结构化数据，不只是文本
    - 评估时需要 token 用量、迭代次数等指标
    - 调试时需要完整的 messages 历史
    """
    def __init__(
        self,
        final_text: str,
        messages: list[dict],
        iterations: int,
        input_tokens: int = 0,
        output_tokens: int = 0,
        error: Optional[str] = None,
    ):
        self.final_text = final_text
        self.messages = messages
        self.iterations = iterations
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        self.error = error

    @property
    def success(self) -> bool:
        return self.error is None

    def __repr__(self):
        return (
            f"AgentResult(success={self.success}, "
            f"iterations={self.iterations}, "
            f"tokens={self.input_tokens}+{self.output_tokens})"
        )


class BaseAgent:
    """通用 ReAct Agent 基类。

    子类通常只需要重写 system_prompt 和 tools 即可。
    复杂场景可以重写 run() 实现特殊逻辑。
    """

    def __init__(
        self,
        name: str,
        system_prompt: str,
        tools: Optional[dict[str, dict]] = None,
        model: str = None,
        max_iterations: int = 10,
        max_tokens: int = 4096,
        verbose: bool = True,
    ):
        """
        Args:
            name: agent 名字，用于日志区分（"Planner", "Researcher-1" 等)
            system_prompt: 系统提示
            tools: 工具字典，None 表示不用工具（Synthesizer 就不用）
            model: 模型名，默认从环境变量读
            max_iterations: 最大循环次数
            max_tokens: 单次响应最大 token 数
            verbose: 是否打印日志
        """
        # 客户端配置：支持 base_url（中转站 / 官方 API 切换）
        self.client = Anthropic(
            api_key=os.getenv("ANTHROPIC_API_KEY"),
            base_url=os.getenv("ANTHROPIC_BASE_URL") or None,  # 空字符串 → None
        )

        self.name = name
        self.system_prompt = system_prompt
        self.tools = tools or {}
        # 默认模型从环境变量读，方便切换
        self.model = model or os.getenv("ANTHROPIC_MODEL", "claude-3-5-sonnet-20241022")
        self.max_iterations = max_iterations
        self.max_tokens = max_tokens
        self.verbose = verbose

        # 每次 run() 重置
        self.messages: list[dict] = []
        self.total_input_tokens = 0
        self.total_output_tokens = 0

    def _build_tool_schemas(self) -> list[dict]:
        """转换工具为 Anthropic API schema。"""
        return [
            {
                "name": name,
                "description": meta["description"],
                "input_schema": meta["input_schema"],
            }
            for name, meta in self.tools.items()
        ]

    def _execute_tool(self, tool_name: str, tool_input: dict) -> str:
        """执行单个工具，异常作为字符串返回（不抛出）。"""
        if tool_name not in self.tools:
            return f"Error: tool '{tool_name}' not found. Available: {list(self.tools.keys())}"
        try:
            handler: Callable = self.tools[tool_name]["handler"]
            result = handler(**tool_input)
            if isinstance(result, (dict, list)):
                return json.dumps(result, ensure_ascii=False, indent=2)
            return str(result)
        except Exception as e:
            return f"Tool execution error: {type(e).__name__}: {str(e)}"

    def _log(self, msg: str):
        """打印带 agent 名字前缀的日志。"""
        if self.verbose:
            print(f"[{self.name}] {msg}")

    def run(self, user_input: str) -> AgentResult:
        """主循环。返回 AgentResult。

        关键设计:
        - 每次 run() 都重置 messages（agent 是无状态的，状态在 result 里）
        - 这让同一个 agent 实例可以重复使用（节省客户端创建开销）
        """
        self.messages = [{"role": "user", "content": user_input}]
        self.total_input_tokens = 0
        self.total_output_tokens = 0

        self._log(f"START: {user_input[:100]}...")

        for iteration in range(self.max_iterations):
            try:
                # 构造 API 请求参数
                kwargs = {
                    "model": self.model,
                    "max_tokens": self.max_tokens,
                    "system": self.system_prompt,
                    "messages": self.messages,
                }
                # 只有有工具时才传 tools 参数
                if self.tools:
                    kwargs["tools"] = self._build_tool_schemas()

                response = self.client.messages.create(**kwargs)

                # 累计 token（用于评估）
                self.total_input_tokens += response.usage.input_tokens
                self.total_output_tokens += response.usage.output_tokens

            except Exception as e:
                error_msg = f"API error in iteration {iteration + 1}: {type(e).__name__}: {str(e)}"
                self._log(error_msg)
                return AgentResult(
                    final_text="",
                    messages=self.messages,
                    iterations=iteration,
                    input_tokens=self.total_input_tokens,
                    output_tokens=self.total_output_tokens,
                    error=error_msg,
                )

            self.messages.append({"role": "assistant", "content": response.content})

            # 正常结束
            if response.stop_reason == "end_turn":
                final_text = "\n".join(
                    block.text for block in response.content if block.type == "text"
                )
                self._log(f"DONE in {iteration + 1} iterations, "
                         f"tokens: {self.total_input_tokens}+{self.total_output_tokens}")
                return AgentResult(
                    final_text=final_text,
                    messages=self.messages,
                    iterations=iteration + 1,
                    input_tokens=self.total_input_tokens,
                    output_tokens=self.total_output_tokens,
                )

            # 工具调用
            if response.stop_reason == "tool_use":
                tool_results = []
                for block in response.content:
                    if block.type == "text" and block.text.strip():
                        self._log(f"  thinking: {block.text[:150]}")
                    if block.type == "tool_use":
                        self._log(f"  → {block.name}({json.dumps(block.input, ensure_ascii=False)[:100]})")
                        result = self._execute_tool(block.name, block.input)
                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": result,
                        })
                self.messages.append({"role": "user", "content": tool_results})
                continue

            # 其他停止原因
            self._log(f"unexpected stop_reason: {response.stop_reason}")
            return AgentResult(
                final_text="",
                messages=self.messages,
                iterations=iteration + 1,
                input_tokens=self.total_input_tokens,
                output_tokens=self.total_output_tokens,
                error=f"Unexpected stop_reason: {response.stop_reason}",
            )

        # 达到最大迭代
        return AgentResult(
            final_text="",
            messages=self.messages,
            iterations=self.max_iterations,
            input_tokens=self.total_input_tokens,
            output_tokens=self.total_output_tokens,
            error=f"Max iterations ({self.max_iterations}) reached",
        )
