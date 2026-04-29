"""
BaseAgent v3.1 - 加入 Context Compression
=========================================

v3.1 改动（相比 Day 2 的 BaseAgent）:
1. 加入 token monitor：每轮 LLM 调用前估算 messages 总 token
2. 超过 threshold 时触发 compress_messages
3. 压缩失败兜底：hard_truncate_fallback
4. AgentResult 多了 compression_count 字段，记录触发了几次

设计哲学:
- harness 视角：BaseAgent 是 harness，LLM 是 intelligence
- 压缩是 harness 的事，不是 LLM 的事
- LLM 不知道自己被压缩了——它只看到 messages 短了，继续工作

为什么 threshold 是 70% 不是 90%?
- 90% 触发太晚，压缩调用本身要消耗 token
- 70% 留 30% buffer 给压缩调用 + 当前轮输出 + 安全边际
- 这是经验值，learn-claude-code 类似策略也在 70-75%

为什么压缩用相同 model 不用更轻的?
- 我们走中转站，模型选择有限
- 如果是官方 API，可以用 haiku 做压缩（便宜 5x）
- 这是个可优化点，README 列入 limitations
"""

import os
import json
from typing import Callable, Optional
from anthropic import Anthropic
from dotenv import load_dotenv

from token_counter import estimate_messages_tokens
from compression import compress_messages, hard_truncate_fallback

load_dotenv()


# Claude opus/sonnet context window
DEFAULT_CONTEXT_WINDOW = 200_000
DEFAULT_COMPRESSION_THRESHOLD = 0.70  # 70%


class AgentResult:
    """封装 agent 运行结果。"""
    def __init__(
        self,
        final_text: str,
        messages: list[dict],
        iterations: int,
        input_tokens: int = 0,
        output_tokens: int = 0,
        error: Optional[str] = None,
        compression_count: int = 0,  # v3.1 新增
    ):
        self.final_text = final_text
        self.messages = messages
        self.iterations = iterations
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        self.error = error
        self.compression_count = compression_count

    @property
    def success(self) -> bool:
        return self.error is None

    def __repr__(self):
        return (
            f"AgentResult(success={self.success}, "
            f"iterations={self.iterations}, "
            f"tokens={self.input_tokens}+{self.output_tokens}, "
            f"compressions={self.compression_count})"
        )


class BaseAgent:
    """通用 ReAct Agent 基类，含 context compression。"""

    def __init__(
        self,
        name: str,
        system_prompt: str,
        tools: Optional[dict[str, dict]] = None,
        model: str = None,
        max_iterations: int = 10,
        max_tokens: int = 4096,
        verbose: bool = True,
        context_window: int = DEFAULT_CONTEXT_WINDOW,
        compression_threshold: float = DEFAULT_COMPRESSION_THRESHOLD,
        enable_compression: bool = True,
    ):
        """
        Args:
            context_window: 模型 context window 上限（默认 200K，Claude opus/sonnet 标准）
            compression_threshold: 触发压缩的比例（默认 0.70 = 70%）
            enable_compression: 是否启用压缩（False 时退回 v3 行为，便于 A/B 对比）
        """
        self.client = Anthropic(
            api_key=os.getenv("ANTHROPIC_API_KEY"),
            base_url=os.getenv("ANTHROPIC_BASE_URL") or None,
        )

        self.name = name
        self.system_prompt = system_prompt
        self.tools = tools or {}
        self.model = model or os.getenv("ANTHROPIC_MODEL", "claude-3-5-sonnet-20241022")
        self.max_iterations = max_iterations
        self.max_tokens = max_tokens
        self.verbose = verbose
        self.context_window = context_window
        self.compression_threshold = compression_threshold
        self.enable_compression = enable_compression

        self.messages: list[dict] = []
        self.total_input_tokens = 0
        self.total_output_tokens = 0
        self.compression_count = 0  # v3.1 新增

    def _build_tool_schemas(self) -> list[dict]:
        return [
            {
                "name": name,
                "description": meta["description"],
                "input_schema": meta["input_schema"],
            }
            for name, meta in self.tools.items()
        ]

    def _execute_tool(self, tool_name: str, tool_input: dict) -> str:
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
        if self.verbose:
            print(f"[{self.name}] {msg}")

    def _maybe_compress(self) -> bool:
        """检查是否需要压缩 messages，需要则执行。

        Returns:
            True if compression happened, False otherwise.
        """
        if not self.enable_compression:
            return False

        current_tokens = estimate_messages_tokens(self.messages)
        threshold_tokens = int(self.context_window * self.compression_threshold)

        if current_tokens < threshold_tokens:
            return False

        self._log(
            f"⚠️  Context near limit: {current_tokens}/{self.context_window} tokens "
            f"({100 * current_tokens / self.context_window:.0f}%) → compressing..."
        )

        # 尝试 LLM 压缩
        compressed = compress_messages(
            self.messages,
            self.client,
            self.model,
            keep_first=1,
            keep_last=2,
        )

        if compressed is not None:
            old_tokens = current_tokens
            self.messages = compressed
            new_tokens = estimate_messages_tokens(self.messages)
            self.compression_count += 1
            self._log(
                f"✅ Compression done: {old_tokens} → {new_tokens} tokens "
                f"({100 * (1 - new_tokens / old_tokens):.0f}% reduction)"
            )
            return True

        # LLM 压缩失败，硬截断兜底
        self._log("⚠️  LLM compression failed, falling back to hard truncate")
        self.messages = hard_truncate_fallback(self.messages, keep_first=1, keep_last=3)
        self.compression_count += 1
        return True

    def run(self, user_input: str) -> AgentResult:
        self.messages = [{"role": "user", "content": user_input}]
        self.total_input_tokens = 0
        self.total_output_tokens = 0
        self.compression_count = 0

        self._log(f"START: {user_input[:100]}...")

        for iteration in range(self.max_iterations):
            # v3.1 NEW: 每轮 LLM 调用前检查是否需要压缩
            self._maybe_compress()

            try:
                kwargs = {
                    "model": self.model,
                    "max_tokens": self.max_tokens,
                    "system": self.system_prompt,
                    "messages": self.messages,
                }
                if self.tools:
                    kwargs["tools"] = self._build_tool_schemas()

                response = self.client.messages.create(**kwargs)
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
                    compression_count=self.compression_count,
                )

            self.messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "end_turn":
                final_text = "\n".join(
                    block.text for block in response.content if block.type == "text"
                )
                self._log(
                    f"DONE in {iteration + 1} iterations, "
                    f"tokens: {self.total_input_tokens}+{self.total_output_tokens}, "
                    f"compressions: {self.compression_count}"
                )
                return AgentResult(
                    final_text=final_text,
                    messages=self.messages,
                    iterations=iteration + 1,
                    input_tokens=self.total_input_tokens,
                    output_tokens=self.total_output_tokens,
                    compression_count=self.compression_count,
                )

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

            self._log(f"unexpected stop_reason: {response.stop_reason}")
            return AgentResult(
                final_text="",
                messages=self.messages,
                iterations=iteration + 1,
                input_tokens=self.total_input_tokens,
                output_tokens=self.total_output_tokens,
                error=f"Unexpected stop_reason: {response.stop_reason}",
                compression_count=self.compression_count,
            )

        return AgentResult(
            final_text="",
            messages=self.messages,
            iterations=self.max_iterations,
            input_tokens=self.total_input_tokens,
            output_tokens=self.total_output_tokens,
            error=f"Max iterations ({self.max_iterations}) reached",
            compression_count=self.compression_count,
        )
