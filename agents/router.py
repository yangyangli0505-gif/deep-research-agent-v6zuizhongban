"""
QueryRouterAgent - 智能路由决策
================================

设计动机（来自 Day 3 真实 benchmark 数据）:

| Query | Type | v1 score | v2 score | Winner |
|-------|------|----------|----------|--------|
| Q1    | 简单事实 | 38       | 31       | v1     |
| Q2    | 对比题   | 29       | 34       | v2     |
| Q3    | 时效题   | 23       | 33       | v2     |
| Q4    | 深度题   | 34       | 35       | v2     |
| Q5    | 边界题   | 39       | 33       | v1     |

发现：v2 在简单题/边界题上 over-engineering，反而扣分。
解决：加 Router 判断 query 类型，按类型选架构。

预期效果（待 Day 4 评估验证）:
- 简单题/边界题用 v1 → 节省 60%+ token，质量持平或更好
- 复杂题继续用 v2 → 保持质量优势
- 平均 score 从 33.2 → 35+，cost 降低 30%+

为什么不用规则匹配？
- "What is X?" 可能是简单事实题，也可能是复杂概念题
- 关键词匹配（如 "compare", "vs"）容易漏判
- LLM 看一遍 query 就能理解，~2 秒一次决策值得

为什么用 tool_use 强制结构化？
- 普通 prompt 输出"complex_research"还是"simple"经常带噪声文本
- tool_use 强制 JSON schema，下游 router 能稳定判断
"""

from agent import BaseAgent


ROUTER_SYSTEM_PROMPT = """You are a query routing classifier. \
Given a user research query, decide which architecture should handle it.

Three routes:

1. **simple_factual**: Single fact or short answer can be found in 1-2 searches.
   Examples:
   - "Who won the 2024 Turing Award?"
   - "What's the boiling point of water?"
   - "When was Python 3.10 released?"

2. **unanswerable**: Question requires private/proprietary/non-public data \
that cannot be found via web search.
   Examples:
   - "What is Acme Corp's internal Q3 revenue?"
   - "What's the password for John's email?"
   - "How many employees does my company have on the 5th floor?"

3. **complex_research**: Multi-faceted question requiring multiple sources, \
comparisons, or in-depth analysis.
   Examples:
   - "Compare LightGBM and XGBoost for time-series anomaly detection"
   - "What are the major LLM releases in 2026 and how do they compare?"
   - "Explain how Claude Code handles context window management"

Decision principles:
- Default to "complex_research" if uncertain (better safe than under-engineered)
- "simple_factual" only when answer is a single fact or definition
- "unanswerable" only when info is genuinely private/proprietary

You MUST submit your decision via the route_query tool. \
Be concise — this is a fast classification step."""


ROUTE_TOOL = {
    "route_query": {
        "description": "Submit your routing decision. Call this exactly once.",
        "input_schema": {
            "type": "object",
            "properties": {
                "route": {
                    "type": "string",
                    "enum": ["simple_factual", "unanswerable", "complex_research"],
                    "description": "Which route to take.",
                },
                "confidence": {
                    "type": "string",
                    "enum": ["high", "medium", "low"],
                    "description": "How confident in this routing decision.",
                },
                "reasoning": {
                    "type": "string",
                    "description": "1-sentence explanation of why this route.",
                },
            },
            "required": ["route", "confidence", "reasoning"],
        },
        "handler": lambda **kwargs: kwargs,
    }
}


class QueryRouterAgent(BaseAgent):
    """轻量分类 agent，判断 query 走哪个架构。"""

    def __init__(self, **kwargs):
        super().__init__(
            name="Router",
            system_prompt=ROUTER_SYSTEM_PROMPT,
            tools=ROUTE_TOOL,
            max_iterations=2,  # 一次调用就够了
            max_tokens=512,    # 决策不需要长输出
            **kwargs,
        )

    def route(self, user_question: str) -> dict:
        """路由决策。

        Returns:
            dict: {route, confidence, reasoning, _tokens}
                  失败时返回 {"route": "complex_research", "error": ...}
                  默认走 v2（保守策略）
        """
        result = self.run(user_question)

        if not result.success:
            # 失败时默认走 v2，保证不漏 case
            return {
                "route": "complex_research",
                "confidence": "low",
                "reasoning": f"Router failed, defaulting to complex_research. Error: {result.error}",
                "_tokens": result.input_tokens + result.output_tokens,
                "error": result.error,
            }

        # 提取 tool_use 决策
        for msg in result.messages:
            if msg["role"] != "assistant":
                continue
            content = msg["content"]
            if not isinstance(content, list):
                continue
            for block in content:
                block_type = getattr(block, "type", None) or (block.get("type") if isinstance(block, dict) else None)
                block_name = getattr(block, "name", None) or (block.get("name") if isinstance(block, dict) else None)
                if block_type == "tool_use" and block_name == "route_query":
                    decision = getattr(block, "input", None) or block.get("input")
                    decision["_tokens"] = result.input_tokens + result.output_tokens
                    return decision

        # 没找到 tool_use 决策，保守兜底
        return {
            "route": "complex_research",
            "confidence": "low",
            "reasoning": "Router did not output route decision, defaulting to complex_research",
            "_tokens": result.input_tokens + result.output_tokens,
            "error": "No route_query tool_use found",
        }
