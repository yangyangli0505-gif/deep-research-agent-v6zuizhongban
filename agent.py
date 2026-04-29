"""
Deep Research Agent - 核心 ReAct Loop
=====================================

设计原则（面试可能会问的"为什么"，每一条都想清楚）:

1. 为什么不用 LangChain/LlamaIndex？
   - 黑盒太多，出问题难以 debug
   - LangChain 的 Agent 抽象在 LLM tool_use 原生支持后已经显得冗余
   - 自己写一遍，每个决策点都可控，也方便面试讲透

2. 为什么用 Anthropic 原生 tool_use 而不是 ReAct 文本解析？
   - Claude 原生支持 tool_use，结构化输出比解析 "Action: xxx\nAction Input: yyy" 更可靠
   - 失败模式更少（不会因为模型输出格式漂移而崩溃）

3. 为什么把 Agent 做成类而不是函数？
   - 需要持有 messages 状态、tool registry、配置参数
   - 后面 Planner / Researcher / Synthesizer 都会继承这个 base class
"""

import os
import json
from typing import Callable, Any
from anthropic import Anthropic
from dotenv import load_dotenv

load_dotenv()


class Agent:
    """最小 ReAct Agent。

    核心循环：
        user_input -> LLM -> (tool_use? -> 执行工具 -> 喂回 LLM) -> end_turn -> 输出
    """

    def __init__(
        self,
        system_prompt: str,
        tools: dict[str, dict],
        model: str = "claude-sonnet-4-6",  # 用 sonnet 性价比最高，opus 留给最终评估
        max_iterations: int = 10,
        verbose: bool = True,
    ):
        """
        Args:
            system_prompt: 系统提示词，决定 Agent 的角色和行为
            tools: 工具字典，格式见 tools/__init__.py 里的 TOOL_REGISTRY
            model: 使用的 Claude 模型
            max_iterations: 最大循环次数，防止无限循环（这是必须的安全护栏）
            verbose: 是否打印中间过程，开发期 True，生产 False
        """
        self.client = Anthropic(
            base_url=os.getenv("https://api.cc-coding.cc.cd"),
        )  # 自动从环境变量读 ANTHROPIC_API_KEY
        self.system_prompt = system_prompt
        self.tools = tools
        self.model = model
        self.max_iterations = max_iterations
        self.verbose = verbose
        self.messages: list[dict] = []

    def _build_tool_schemas(self) -> list[dict]:
        """把 tools 字典转成 Anthropic API 需要的 schema 格式。

        Anthropic tool schema 格式参考：
        https://docs.claude.com/en/docs/build-with-claude/tool-use
        """
        return [
            {
                "name": name,
                "description": meta["description"],
                "input_schema": meta["input_schema"],
            }
            for name, meta in self.tools.items()
        ]

    def _execute_tool(self, tool_name: str, tool_input: dict) -> str:
        """执行单个工具并返回结果字符串。

        关键设计：
        - 工具异常不抛出来打断 loop，而是把错误信息当作 tool_result 返回给 LLM
        - 这样 LLM 可以自己决定要不要重试 / 换工具 / 直接告诉用户失败
        - 这是 Agent 自适应能力的来源之一
        """
        if tool_name not in self.tools:
            return f"Error: tool '{tool_name}' not found. Available tools: {list(self.tools.keys())}"

        try:
            handler: Callable = self.tools[tool_name]["handler"]
            result = handler(**tool_input)
            # 工具结果如果是 dict/list，序列化成 JSON 给模型看更清楚
            if isinstance(result, (dict, list)):
                return json.dumps(result, ensure_ascii=False, indent=2)
            return str(result)
        except Exception as e:
            # 把异常信息原样返回，让 LLM 自己处理
            return f"Tool execution error: {type(e).__name__}: {str(e)}"

    def _log(self, msg: str, color: str = ""):
        """简单的彩色打印。Windows 终端 colorama 已自动 init。"""
        if self.verbose:
            print(msg)

    def run(self, user_input: str) -> str:
        """主循环。

        返回最终的文本答案。中间过程通过 verbose 打印。
        """
        self.messages = [{"role": "user", "content": user_input}]

        self._log(f"\n{'='*60}\n[USER] {user_input}\n{'='*60}")

        for iteration in range(self.max_iterations):
            self._log(f"\n--- Iteration {iteration + 1} ---")

            # 调用 LLM
            response = self.client.messages.create(
                model=self.model,
                max_tokens=4096,
                system=self.system_prompt,
                tools=self._build_tool_schemas(),
                messages=self.messages,
            )

            # 把 assistant 的回复加入历史（必须！否则下一轮 LLM 看不到自己刚说了什么）
            self.messages.append({"role": "assistant", "content": response.content})

            # 判断是否结束
            if response.stop_reason == "end_turn":
                # 提取最终文本输出
                final_text = "\n".join(
                    block.text for block in response.content if block.type == "text"
                )
                self._log(f"\n[FINAL ANSWER]\n{final_text}")
                return final_text

            # 如果是 tool_use，执行所有 tool_use blocks
            if response.stop_reason == "tool_use":
                tool_results = []
                for block in response.content:
                    if block.type == "text" and block.text.strip():
                        # 模型在调工具前可能会说点话，记录一下
                        self._log(f"[THINKING] {block.text}")
                    if block.type == "tool_use":
                        self._log(f"[TOOL CALL] {block.name}({json.dumps(block.input, ensure_ascii=False)})")
                        result = self._execute_tool(block.name, block.input)
                        # 截断过长的输出避免日志爆炸（实际 result 还是完整给 LLM）
                        preview = result[:200] + "..." if len(result) > 200 else result
                        self._log(f"[TOOL RESULT] {preview}")
                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,  # 必须对应！否则 API 报 400
                            "content": result,
                        })

                # 把所有 tool_result 作为一个 user message 喂回去
                # 注意：role 是 "user"，content 是 list，每个 result 一个 block
                self.messages.append({"role": "user", "content": tool_results})
                continue

            # 其他 stop_reason（max_tokens / stop_sequence 等）当作异常
            self._log(f"[WARNING] Unexpected stop_reason: {response.stop_reason}")
            return f"Agent stopped unexpectedly: {response.stop_reason}"

        return f"Agent reached max iterations ({self.max_iterations}) without finishing."
