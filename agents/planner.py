"""
PlannerAgent - 任务规划 agent
=============================

职责:
    接收用户的复杂研究问题，输出一个 JSON 格式的子任务列表。

设计决策（面试可能问"为什么 Planner 不用工具？"）:
- Planner 不需要 web_search，它只需要"想"，不需要"查"
- 如果让 Planner 也调工具，它会陷入"我先搜一下再规划"的循环，
  打破职责分离原则

输出格式约束:
    用 tool_use 强制 JSON schema，比"请输出 JSON"+正则解析可靠 10 倍。
    这个技巧叫 "structured output via tool use"，是 Claude 上的最佳实践。
"""

from agent import BaseAgent, AgentResult
import json


PLANNER_SYSTEM_PROMPT = """You are a research planning expert. \
Your job is to break down a complex research question into 2-5 focused, \
independent sub-questions that can be researched in parallel.

Guidelines:
- Each sub-question should be SELF-CONTAINED (researchable without depending on other sub-questions)
- Each sub-question should cover a DIFFERENT angle (avoid overlap)
- Prefer 3 sub-questions for typical queries; only use 5 for very broad questions
- For simple factual questions (single fact lookup), output just 1 sub-question
- Sub-questions should be specific enough to guide a researcher (not "tell me about X")

You MUST output your plan by calling the `submit_plan` tool. \
Do not output the plan as plain text."""


# 用 tool_use 约束输出格式 —— 这是关键技巧
SUBMIT_PLAN_TOOL = {
    "submit_plan": {
        "description": (
            "Submit your research plan. You MUST call this tool exactly once "
            "to finalize the plan."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "main_question": {
                    "type": "string",
                    "description": "Restate the user's main research question in one sentence.",
                },
                "sub_questions": {
                    "type": "array",
                    "description": "List of 1-5 independent sub-questions.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {
                                "type": "string",
                                "description": "Short ID like 'q1', 'q2'",
                            },
                            "question": {
                                "type": "string",
                                "description": "The sub-question itself.",
                            },
                            "rationale": {
                                "type": "string",
                                "description": "Why this sub-question matters for answering the main one.",
                            },
                        },
                        "required": ["id", "question", "rationale"],
                    },
                    "minItems": 1,
                    "maxItems": 5,
                },
            },
            "required": ["main_question", "sub_questions"],
        },
        "handler": lambda **kwargs: kwargs,  # 直接返回输入，因为我们只是用 tool_use 约束格式
    }
}


class PlannerAgent(BaseAgent):
    """规划 agent。输入用户问题，输出结构化子任务列表。"""

    def __init__(self, **kwargs):
        super().__init__(
            name="Planner",
            system_prompt=PLANNER_SYSTEM_PROMPT,
            tools=SUBMIT_PLAN_TOOL,
            max_iterations=3,  # Planner 应该一次就出结果，3 是兜底
            **kwargs,
        )

    def plan(self, user_question: str) -> dict:
        """规划入口。返回 dict: {main_question, sub_questions: [...]}。

        如果失败，返回 {error: ...}。
        """
        result = self.run(user_question)

        if not result.success:
            return {"error": result.error}

        # 从 messages 历史里找 submit_plan 的 tool_use 输入
        for msg in result.messages:
            if msg["role"] != "assistant":
                continue
            content = msg["content"]
            if not isinstance(content, list):
                continue
            for block in content:
                # block 可能是 ContentBlock 对象，也可能是 dict
                block_type = getattr(block, "type", None) or (block.get("type") if isinstance(block, dict) else None)
                block_name = getattr(block, "name", None) or (block.get("name") if isinstance(block, dict) else None)
                if block_type == "tool_use" and block_name == "submit_plan":
                    block_input = getattr(block, "input", None) or block.get("input")
                    return block_input

        return {"error": "Planner did not call submit_plan tool"}
