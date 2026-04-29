"""
LLM-as-judge 评分器
==================

4 维度评分：
1. Completeness   - 是否覆盖了 expected_aspects
2. Citation       - 引用是否真实可追溯
3. Depth          - 内容深度（不是泛泛而谈）
4. Clarity        - 结构是否清晰

设计决策：

1. 为什么用 4 维度而不是单一总分？
   - 单一总分掩盖问题（一个项目可能完整度高但深度差）
   - 多维度便于在简历讲故事："我的 v2 在 depth 维度提升 X%"

2. 为什么用 tool_use 约束输出？
   - LLM judge 容易输出非结构化文字
   - tool_use 强制 schema，每次调用必拿到完整 4 维度分数

3. 为什么 0-10 分制不是 0-5？
   - 0-5 区分度太低，大部分都被打 3-4 分
   - 0-10 让 judge 更容易区分细微差异

4. 评分 prompt 给 expected_aspects 当参考
   - 没有 ground truth 的 research query，无法用 EM/F1 打分
   - 给 judge 一个"理想答案应该覆盖什么"的清单是次优解
"""

import os
import json
from anthropic import Anthropic
from dotenv import load_dotenv

load_dotenv()


JUDGE_SYSTEM_PROMPT = """You are an expert evaluator of AI research assistant outputs. \
You will be given a research query, expected aspects to cover, and an actual report. \
Score the report on 4 dimensions, each 0-10.

Scoring rubric:

**Completeness (0-10)**: Does the report cover the expected_aspects?
- 0-3: Misses most expected aspects
- 4-6: Covers some but misses important ones
- 7-9: Covers most expected aspects well
- 10: Covers all expected aspects thoroughly

**Citation (0-10)**: Are sources cited and traceable?
- 0-3: No sources cited, or claims appear fabricated
- 4-6: Some sources cited but inconsistent
- 7-9: Most claims have URL citations
- 10: All non-trivial claims cited with verifiable URLs

**Depth (0-10)**: Does the report go beyond surface-level info?
- 0-3: Generic, could be written without research
- 4-6: Some specifics but mostly summary-level
- 7-9: Specific facts, numbers, examples
- 10: Multi-angle analysis with concrete details

**Clarity (0-10)**: Is the report well-structured and readable?
- 0-3: Disorganized, hard to follow
- 4-6: Has some structure but rambles
- 7-9: Clear sections, logical flow
- 10: Excellent structure, executive summary, sections, sources list

Special handling for "edge_case" queries (unanswerable questions):
- High score for honest "cannot find this info" responses
- Low score (especially Citation=0) for fabricated specific numbers

Submit your scores via submit_evaluation tool. Be strict but fair."""


SUBMIT_EVALUATION_TOOL = {
    "name": "submit_evaluation",
    "description": "Submit your 4-dimension evaluation. Call this exactly once.",
    "input_schema": {
        "type": "object",
        "properties": {
            "completeness": {
                "type": "integer",
                "minimum": 0,
                "maximum": 10,
                "description": "Coverage of expected aspects (0-10)",
            },
            "citation": {
                "type": "integer",
                "minimum": 0,
                "maximum": 10,
                "description": "Source citation quality (0-10)",
            },
            "depth": {
                "type": "integer",
                "minimum": 0,
                "maximum": 10,
                "description": "Depth and specificity (0-10)",
            },
            "clarity": {
                "type": "integer",
                "minimum": 0,
                "maximum": 10,
                "description": "Structure and readability (0-10)",
            },
            "completeness_reason": {
                "type": "string",
                "description": "1-sentence justification for completeness score",
            },
            "citation_reason": {
                "type": "string",
                "description": "1-sentence justification for citation score",
            },
            "depth_reason": {
                "type": "string",
                "description": "1-sentence justification for depth score",
            },
            "clarity_reason": {
                "type": "string",
                "description": "1-sentence justification for clarity score",
            },
            "overall_comment": {
                "type": "string",
                "description": "Overall 2-3 sentence assessment",
            },
        },
        "required": [
            "completeness", "citation", "depth", "clarity",
            "completeness_reason", "citation_reason", "depth_reason", "clarity_reason",
            "overall_comment",
        ],
    },
}


class LLMJudge:
    """LLM-as-judge 评分器。"""

    def __init__(self, model: str = None):
        self.client = Anthropic(
            api_key=os.getenv("ANTHROPIC_API_KEY"),
            base_url=os.getenv("ANTHROPIC_BASE_URL") or None,
        )
        # 用 opus 当 judge，比被评的 sonnet/opus 同级或更强
        self.model = model or os.getenv("ANTHROPIC_JUDGE_MODEL") or os.getenv("ANTHROPIC_MODEL", "claude-opus-4-6")

    def evaluate(self, query: str, expected_aspects: list, report: str, query_type: str = "general") -> dict:
        """评估一份报告。

        Returns:
            dict: 4 个维度分数 + 各自理由 + overall_comment + total_score (0-40)
                  + error: 如果评估失败
        """
        user_prompt = self._build_prompt(query, expected_aspects, report, query_type)

        try:
            response = self.client.messages.create(
                model=self.model,
                max_tokens=2048,
                system=JUDGE_SYSTEM_PROMPT,
                tools=[SUBMIT_EVALUATION_TOOL],
                tool_choice={"type": "tool", "name": "submit_evaluation"},  # 强制调用
                messages=[{"role": "user", "content": user_prompt}],
            )
        except Exception as e:
            return {"error": f"Judge API error: {type(e).__name__}: {str(e)}"}

        # 提取 tool_use 输入
        for block in response.content:
            block_type = getattr(block, "type", None)
            block_name = getattr(block, "name", None)
            if block_type == "tool_use" and block_name == "submit_evaluation":
                scores = getattr(block, "input", None)
                if scores:
                    scores["total_score"] = (
                        scores["completeness"]
                        + scores["citation"]
                        + scores["depth"]
                        + scores["clarity"]
                    )
                    return scores

        return {"error": "Judge did not call submit_evaluation"}

    def _build_prompt(self, query: str, expected_aspects: list, report: str, query_type: str) -> str:
        aspects_str = "\n".join(f"- {a}" for a in expected_aspects)
        return f"""# Research Query
{query}

# Query Type
{query_type}

# Expected Aspects to Cover
{aspects_str}

# Actual Report to Evaluate
---
{report}
---

Now evaluate this report on the 4 dimensions and submit via submit_evaluation tool."""
