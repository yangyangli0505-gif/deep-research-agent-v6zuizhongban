"""
SynthesizerAgent - 汇总 agent
=============================

职责:
    接收 N 个 finding，综合输出一份结构化的研究报告。

关键设计:

1. 不使用工具
   Synthesizer 的输入已经是结构化的 finding（来自 Researcher 们），
   它只需要"思考 + 写作"，不需要再去搜索。
   这就是为什么 BaseAgent 支持 tools=None。

2. 输入格式
   把所有 finding 序列化成一个清晰的文本喂给 Synthesizer，
   让它自己识别冲突、去重、组织结构。

3. 引用保留
   要求 Synthesizer 在最终报告里保留 source URL 引用，
   这是研究类输出的可信度来源。
"""

from agent import BaseAgent
import json


SYNTHESIZER_SYSTEM_PROMPT = """You are a research synthesis expert. \
You will receive findings from multiple research sub-agents who each \
investigated one aspect of a larger question.

Your job:
1. Combine the findings into a coherent, well-structured report
2. Identify and explicitly note any CONFLICTS between findings
3. Identify GAPS where findings are weak or missing
4. Cite sources inline using [URL] notation
5. Keep total length under 600 words

Format:
- Start with a 2-3 sentence executive summary
- Use H2 headings (##) for major sections
- End with a "Sources" section listing all URLs used

Do NOT make up facts beyond what the findings support. \
If findings are insufficient, say so explicitly."""


class SynthesizerAgent(BaseAgent):
    """汇总 agent。无工具，纯生成。"""

    def __init__(self, **kwargs):
        super().__init__(
            name="Synthesizer",
            system_prompt=SYNTHESIZER_SYSTEM_PROMPT,
            tools=None,  # 不需要工具
            max_iterations=2,  # 一次性输出
            max_tokens=4096,
            **kwargs,
        )

    def synthesize(self, main_question: str, findings: list[dict]) -> str:
        """汇总入口。返回最终报告字符串。"""
        # 序列化 findings 给 Synthesizer
        formatted = self._format_findings(main_question, findings)
        result = self.run(formatted)

        if not result.success:
            return f"[Synthesis failed: {result.error}]"

        return result.final_text

    def _format_findings(self, main_question: str, findings: list[dict]) -> str:
        """把 findings 列表格式化成 Synthesizer 能读的文本。"""
        parts = [f"# Main Question\n{main_question}\n"]
        parts.append(f"# Research Findings ({len(findings)} sub-investigations)\n")

        for i, f in enumerate(findings, 1):
            parts.append(f"## Finding {i}")
            parts.append(f"**Sub-question:** {f.get('sub_question', 'N/A')}")
            parts.append(f"**Confidence:** {f.get('confidence', 'unknown')}")
            parts.append(f"**Summary:** {f.get('summary', '')}")

            key_facts = f.get("key_facts", [])
            if key_facts:
                parts.append("**Key facts:**")
                for kf in key_facts:
                    parts.append(f"- {kf.get('fact', '')} [Source: {kf.get('source_url', '')}]")

            sources = f.get("sources", [])
            if sources:
                parts.append(f"**Sources used:** {', '.join(sources)}")

            if f.get("error"):
                parts.append(f"**[Note: This finding had errors: {f['error']}]**")

            parts.append("")  # 空行分隔

        parts.append("\n# Your task")
        parts.append("Synthesize the above findings into a coherent report following your guidelines.")

        return "\n".join(parts)
