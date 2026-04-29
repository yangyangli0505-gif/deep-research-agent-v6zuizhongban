"""
ResearcherAgent - 研究 agent
============================

职责:
    接收一个子问题，使用 web_search + web_fetch 工具调研，
    输出一个结构化的 finding（含引用）。

关键设计（面试核心问点）:

1. 上下文隔离
   每个 ResearcherAgent 有自己的 messages 数组，互相不可见。
   这是 sub-agent 架构的核心价值——避免 context 污染。

2. 结构化 finding
   不直接返回最后的对话文本，而是用 submit_finding 工具
   强制输出 {summary, key_facts, sources} 三段结构。

3. 为什么不让 Planner 直接调用 web_search？
   职责分离。Planner 关心"研究什么"，Researcher 关心"怎么研究"。
   两件事混在一起，prompt 会变得很长，模型表现下降。
"""

from agent import BaseAgent, AgentResult
from tools import TOOL_REGISTRY


RESEARCHER_SYSTEM_PROMPT = """You are a focused research assistant. \
You have ONE specific sub-question to answer. Stay laser-focused on it.

Process:
1. Use web_search to find 2-4 relevant sources (keep queries short, 3-6 keywords)
2. Use web_fetch to read 1-2 most promising sources in detail
3. Cross-check facts across sources before stating them
4. Submit your finding via the submit_finding tool

Guidelines:
- DO NOT explore tangential topics outside your sub-question
- DO NOT do more than 5 tool calls total (be efficient)
- If sources conflict, note the conflict explicitly in key_facts
- If you can't find good sources, set summary="Insufficient information found" \
  and explain in key_facts

You MUST end by calling submit_finding. Do not output a plain-text answer."""


SUBMIT_FINDING_TOOL = {
    "submit_finding": {
        "description": (
            "Submit your research finding. Call this exactly once at the end."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "summary": {
                    "type": "string",
                    "description": "A 2-3 sentence summary directly answering the sub-question.",
                },
                "key_facts": {
                    "type": "array",
                    "description": "List of 3-7 key facts you discovered, each with citation.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "fact": {"type": "string"},
                            "source_url": {"type": "string"},
                        },
                        "required": ["fact", "source_url"],
                    },
                },
                "sources": {
                    "type": "array",
                    "description": "List of all source URLs you actually used.",
                    "items": {"type": "string"},
                },
                "confidence": {
                    "type": "string",
                    "enum": ["high", "medium", "low"],
                    "description": "Your confidence in this finding based on source quality and consistency.",
                },
            },
            "required": ["summary", "key_facts", "sources", "confidence"],
        },
        "handler": lambda **kwargs: kwargs,
    }
}


class ResearcherAgent(BaseAgent):
    """研究单个子问题的 agent。"""

    def __init__(self, researcher_id: str = "Researcher", **kwargs):
        # 把搜索工具和 submit_finding 工具合并
        combined_tools = {**TOOL_REGISTRY, **SUBMIT_FINDING_TOOL}

        super().__init__(
            name=researcher_id,
            system_prompt=RESEARCHER_SYSTEM_PROMPT,
            tools=combined_tools,
            max_iterations=8,
            **kwargs,
        )

    def research(self, sub_question: str, rationale: str = "") -> dict:
        """研究入口。返回结构化 finding。"""
        # 把 rationale 也喂给 researcher，让它知道为什么要研究这个
        prompt = f"Sub-question: {sub_question}"
        if rationale:
            prompt += f"\n\nWhy this matters: {rationale}"

        result = self.run(prompt)

        if not result.success:
            return {
                "error": result.error,
                "summary": "Research failed",
                "key_facts": [],
                "sources": [],
                "confidence": "low",
                "_tokens": result.input_tokens + result.output_tokens,
            }

        # 提取 submit_finding 的输入
        for msg in result.messages:
            if msg["role"] != "assistant":
                continue
            content = msg["content"]
            if not isinstance(content, list):
                continue
            for block in content:
                block_type = getattr(block, "type", None) or (block.get("type") if isinstance(block, dict) else None)
                block_name = getattr(block, "name", None) or (block.get("name") if isinstance(block, dict) else None)
                if block_type == "tool_use" and block_name == "submit_finding":
                    finding = getattr(block, "input", None) or block.get("input")
                    finding["_tokens"] = result.input_tokens + result.output_tokens
                    finding["_iterations"] = result.iterations
                    return finding

        return {
            "error": "Researcher did not call submit_finding",
            "summary": "Research incomplete",
            "key_facts": [],
            "sources": [],
            "confidence": "low",
            "_tokens": result.input_tokens + result.output_tokens,
        }
