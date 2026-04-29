"""
Context Compression - 上下文自动压缩
====================================

When: messages 总 token 超过 context window 的 70% threshold
What: 把中间历史压缩成短摘要，保留首条 user 和最近 2 轮
Why: 避免撞 context window 上限崩溃；保留任务连续性

设计哲学（learn-claude-code 同款）:

"Recency + Saliency 原则"
- Recency: 最近的细节最重要（保留最近 2 轮）
- Saliency: 远期只需要"我之前做过什么"的主旨（压缩成 summary）
- Continuity: 第一条 user message 永远保留（不丢失原始任务）

为什么不一上来就用很小 max_iterations 来回避？
- max_iter 限制是 "事前防御"，但有些 query 就是需要多轮
- 压缩是 "事中应对"，让 agent 在长任务里继续推进
- 两者并存：先 max_iter 防御，超阈值时压缩续命
"""

from typing import Optional


COMPRESSION_PROMPT = """You are a conversation summarizer. \
Your job is to compress a multi-turn conversation history into a brief summary \
that preserves the essential information for the next turn to continue.

The conversation is between a user and an AI assistant that uses tools \
(web_search, web_fetch, etc.) to research questions.

Rules:
1. Output a SHORT summary (under 300 tokens)
2. Preserve key facts the assistant has discovered
3. Preserve URLs of important sources (don't lose citations)
4. Note what tools have been called and key results
5. Note what the assistant was about to do next (if visible)
6. Format: prose paragraphs, NOT bullet points or markdown

Output ONLY the summary text. No preamble, no headers."""


def compress_messages(
    messages: list[dict],
    client,
    model: str,
    keep_first: int = 1,
    keep_last: int = 2,
) -> Optional[list[dict]]:
    """压缩 messages 历史。

    Args:
        messages: 原 messages 数组
        client: Anthropic client
        model: 用哪个模型做压缩（建议用 sonnet 或更轻的，省成本）
        keep_first: 保留前 N 条不压缩（默认 1，即原始 user query）
        keep_last: 保留后 N 条不压缩（默认 2，保留连续性）

    Returns:
        新的 messages 数组（已压缩），失败时返回 None（让调用方决定怎么办）

    设计要点:
        - 保留首尾，压缩中间
        - 压缩失败不抛异常，返回 None 让调用方降级
    """
    # 如果总条数太少，不需要压缩
    if len(messages) <= keep_first + keep_last:
        return messages

    # 切分
    head = messages[:keep_first]
    middle = messages[keep_first : len(messages) - keep_last]
    tail = messages[len(messages) - keep_last :]

    if not middle:
        return messages

    # 把中间部分序列化成可读文本
    middle_text = _serialize_middle(middle)

    # 调用 LLM 压缩
    try:
        response = client.messages.create(
            model=model,
            max_tokens=512,  # 摘要不需要长
            system=COMPRESSION_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": f"Compress this conversation history:\n\n{middle_text}",
                }
            ],
        )
        summary = "".join(
            block.text for block in response.content if getattr(block, "type", None) == "text"
        ).strip()
    except Exception:
        return None  # 压缩失败，调用方降级

    if not summary:
        return None

    # 构造压缩后的 messages
    # 把 summary 作为一条 assistant message 插入（伪装成"我之前的工作总结"）
    summary_message = {
        "role": "assistant",
        "content": f"[Previous conversation summary] {summary}",
    }

    return head + [summary_message] + tail


def _serialize_middle(middle_messages: list[dict]) -> str:
    """把中间 messages 序列化成可读文本，喂给压缩 LLM。"""
    lines = []
    for i, msg in enumerate(middle_messages, 1):
        role = msg.get("role", "?")
        content = msg.get("content", "")

        if isinstance(content, str):
            lines.append(f"[{i}] {role}: {content[:1000]}")
        elif isinstance(content, list):
            for block in content:
                # 处理 dict 和 ContentBlock 对象
                if isinstance(block, dict):
                    block_type = block.get("type")
                    if block_type == "text":
                        lines.append(f"[{i}] {role} (text): {block.get('text', '')[:500]}")
                    elif block_type == "tool_use":
                        import json as _json
                        lines.append(
                            f"[{i}] {role} (tool_use): {block.get('name')}({_json.dumps(block.get('input', {}))[:300]})"
                        )
                    elif block_type == "tool_result":
                        result_content = block.get("content", "")
                        if isinstance(result_content, str):
                            lines.append(f"[{i}] {role} (tool_result): {result_content[:500]}")
                else:
                    block_type = getattr(block, "type", None)
                    if block_type == "text":
                        lines.append(f"[{i}] {role} (text): {getattr(block, 'text', '')[:500]}")
                    elif block_type == "tool_use":
                        import json as _json
                        lines.append(
                            f"[{i}] {role} (tool_use): {getattr(block, 'name', '?')}({_json.dumps(getattr(block, 'input', {}))[:300]})"
                        )
                    elif block_type == "tool_result":
                        result_content = getattr(block, "content", "")
                        if isinstance(result_content, str):
                            lines.append(f"[{i}] {role} (tool_result): {result_content[:500]}")

    return "\n".join(lines)


def hard_truncate_fallback(
    messages: list[dict],
    keep_first: int = 1,
    keep_last: int = 3,
) -> list[dict]:
    """硬截断兜底方案：压缩失败时直接砍中间。

    保留首条 user + 最后 N 条。质量会降但保证不崩溃。
    """
    if len(messages) <= keep_first + keep_last:
        return messages

    return messages[:keep_first] + messages[-keep_last:]
