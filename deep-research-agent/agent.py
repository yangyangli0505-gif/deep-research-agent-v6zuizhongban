"""
BaseAgent v3.2 - 修复 Context Compression Timing Bug
====================================================

v3.2 改动（基于 v3.1 实测发现）:

实测 v3.1 发现 threshold 触发时机有问题：
- 设计假设：每轮 LLM 调用前 _maybe_compress()，70% 触发
- 实际现象：经常 100%+ 才触发，原因是 tool_result（web_fetch 网页内容）
  在 LLM 调用之后才入 messages，下一轮才被检查
- 影响：极端情况下单次 fetch 可能把 messages 推到 110-120%，撞 context window 上限

修复（two-layer defense）:
1. 维持事前检查：每轮 LLM 调用前检查（防 messages 已经接近阈值）
2. 新增事后检查：tool_result 入 messages 后立即检查（防单次大 fetch 撑爆）

为什么不一开始就这样设计？
- 这就是 "Test in production" 的价值——只有真跑长 query 才暴露
- 文档里看 ReAct 教程根本不会提这个细节
- 这是工程师从"写得出"到"写得对"的差距，需要实测才知道

设计哲学（面试讲点）:
- 防御性编程：永远假设 messages 大小可能突变（fetch 整个网页）
- Two-layer defense: 事前检查 + 事后检查，互补而非冗余
- Fail safe: 即使两层都漏，hard truncate 兜底，绝不崩溃
"""

import os
import json
from typing import Callable, Optional
from anthropic import Anthropic
from dotenv import load_dotenv

from token_counter import estimate_messages_tokens
from compression import compress_messages, hard_truncate_fallback

load_dotenv()


DEFAULT_CONTEXT_WINDOW = 200_000
DEFAULT_COMPRESSION_THRESHOLD = 0.70


class AgentResult:
    def __init__(
        self,
        final_text: str,
        messages: list[dict],
        iterations: int,
        input_tokens: int = 0,
        output_tokens: int = 0,
        error: Optional[str] = None,
        compression_count: int = 0,
        # v3.2 新增：分别记录两层触发次数
        compression_pre_call: int = 0,
        compression_post_tool: int = 0,
    ):
        self.final_text = final_text
        self.messages = messages
        self.iterations = iterations
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        self.error = error
        self.compression_count = compression_count
        self.compression_pre_call = compression_pre_call
        self.compression_post_tool = compression_post_tool

    @property
    def success(self) -> bool:
        return self.error is None

    def __repr__(self):
        return (
            f"AgentResult(success={self.success}, "
            f"iterations={self.iterations}, "
            f"tokens={self.input_tokens}+{self.output_tokens}, "
            f"compressions={self.compression_count} "
            f"[pre={self.compression_pre_call}, post={self.compression_post_tool}])"
        )


class BaseAgent:
    """v3.2: BaseAgent with two-layer compression defense."""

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
        self.compression_count = 0
        # v3.2 新增：分层统计
        self.compression_pre_call = 0
        self.compression_post_tool = 0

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

    def _maybe_compress(self, trigger_point: str = "pre_call") -> bool:
        """检查是否需要压缩 messages，需要则执行。

        Args:
            trigger_point: "pre_call"（LLM 调用前）或 "post_tool"（工具执行后）
                          仅用于日志和统计，逻辑相同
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
            f"⚠️  [{trigger_point}] Context near limit: {current_tokens}/{self.context_window} "
            f"tokens ({100 * current_tokens / self.context_window:.0f}%) → compressing..."
        )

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
            if trigger_point == "pre_call":
                self.compression_pre_call += 1
            else:
                self.compression_post_tool += 1
            self._log(
                f"✅ Compression done: {old_tokens} → {new_tokens} tokens "
                f"({100 * (1 - new_tokens / old_tokens):.0f}% reduction)"
            )
            return True

        # LLM 压缩失败，硬截断兜底
        self._log("⚠️  LLM compression failed, falling back to hard truncate")
        self.messages = hard_truncate_fallback(self.messages, keep_first=1, keep_last=3)
        self.compression_count += 1
        if trigger_point == "pre_call":
            self.compression_pre_call += 1
        else:
            self.compression_post_tool += 1
        return True

    def run(self, user_input: str) -> AgentResult:
        self.messages = [{"role": "user", "content": user_input}]
        self.total_input_tokens = 0
        self.total_output_tokens = 0
        self.compression_count = 0
        self.compression_pre_call = 0
        self.compression_post_tool = 0

        self._log(f"START: {user_input[:100]}...")

        for iteration in range(self.max_iterations):
            # ===== Layer 1: 事前检查 =====
            self._maybe_compress(trigger_point="pre_call")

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
                    compression_pre_call=self.compression_pre_call,
                    compression_post_tool=self.compression_post_tool,
                )

            self.messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "end_turn":
                final_text = "\n".join(
                    block.text for block in response.content if block.type == "text"
                )
                self._log(
                    f"DONE in {iteration + 1} iterations, "
                    f"tokens: {self.total_input_tokens}+{self.total_output_tokens}, "
                    f"compressions: {self.compression_count} "
                    f"(pre={self.compression_pre_call}, post={self.compression_post_tool})"
                )
                return AgentResult(
                    final_text=final_text,
                    messages=self.messages,
                    iterations=iteration + 1,
                    input_tokens=self.total_input_tokens,
                    output_tokens=self.total_output_tokens,
                    compression_count=self.compression_count,
                    compression_pre_call=self.compression_pre_call,
                    compression_post_tool=self.compression_post_tool,
                )

            if response.stop_reason == "tool_use":
                tool_results = []
                for block in response.content:
                    if block.type == "text" and block.text.strip():
                        self._log(f"  thinking: {block.text[:150]}")
                    if block.type == "tool_use":
                        self._log(f"  → {block.name}({json.dumps(block.input, ensure_ascii=False)[:100]})")
                        result = self._execute_tool(block.name, block.input)

                        # v3.2 新增：单条 tool_result 大小预警
                        if len(result) > 5000:
                            self._log(
                                f"  ℹ️  Large tool_result: {len(result)} chars "
                                f"(~{len(result) // 4} tokens)"
                            )

                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": result,
                        })
                self.messages.append({"role": "user", "content": tool_results})

                # ===== Layer 2: 事后检查（v3.2 关键修复）=====
                # tool_result 入 messages 后立即检查，防止单次大 fetch 撑爆
                self._maybe_compress(trigger_point="post_tool")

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
                compression_pre_call=self.compression_pre_call,
                compression_post_tool=self.compression_post_tool,
            )

        return AgentResult(
            final_text="",
            messages=self.messages,
            iterations=self.max_iterations,
            input_tokens=self.total_input_tokens,
            output_tokens=self.total_output_tokens,
            error=f"Max iterations ({self.max_iterations}) reached",
            compression_count=self.compression_count,
            compression_pre_call=self.compression_pre_call,
            compression_post_tool=self.compression_post_tool,
        )
