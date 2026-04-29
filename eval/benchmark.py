"""
Benchmark 数据集
================

5 道题覆盖 5 种典型 research query 类型。
每类各 1 道是最小可用配置，简历项目够了，论文不够。

设计思路：
- 不同 query 类型考验 agent 的不同能力
- expected_aspects 用来辅助评分（completeness 维度）
- difficulty 让我们能后期分层看结果

为什么不直接用 HotpotQA / TriviaQA 这种学术 benchmark？
- 它们是为传统 QA 设计的，不适合 deep research 场景
- 我们要评估的是"研究报告质量"，不是"答案是否正确"
- 自建 benchmark 反而能更精准地考验 agent
"""


BENCHMARK = [
    {
        "id": "Q1_factual",
        "type": "factual",
        "difficulty": "easy",
        "query": "Who won the 2024 Turing Award and what is their main contribution?",
        "expected_aspects": [
            "winner identity (Andrew Barto and Richard Sutton)",
            "main contribution (reinforcement learning)",
            "year of award",
            "context or background",
        ],
        "notes": "Simple lookup. Tests baseline competence. Both v1 and v2 should ace this.",
    },
    {
        "id": "Q2_comparative",
        "type": "comparative",
        "difficulty": "medium",
        "query": "Compare LightGBM and XGBoost for time-series anomaly detection: which one performs better and why?",
        "expected_aspects": [
            "algorithmic differences (leaf-wise vs level-wise, GOSS, EFB)",
            "performance benchmarks or studies cited",
            "training speed and memory comparison",
            "trade-offs and when to use which",
        ],
        "notes": "Multi-angle comparison. v2's parallel sub-agents should excel here.",
    },
    {
        "id": "Q3_temporal",
        "type": "temporal",
        "difficulty": "medium",
        "query": "What are the major LLM model releases in 2025-2026 and how do they compare?",
        "expected_aspects": [
            "specific model releases (GPT-5, Claude Opus 4, Gemini 2, etc.)",
            "release dates",
            "key capabilities or differentiators",
            "benchmarks or evaluation results",
        ],
        "notes": "Tests if agent uses fresh search results, not stale training data.",
    },
    {
        "id": "Q4_deep",
        "type": "deep_technical",
        "difficulty": "hard",
        "query": "Explain how Anthropic's Claude Code handles context window management and sub-agent architecture. Cite specific design patterns.",
        "expected_aspects": [
            "context compression mechanism",
            "sub-agent (Task tool) design",
            "tool system architecture",
            "specific code or doc references",
        ],
        "notes": "Tests deep dive ability. Requires fetch + synthesis from technical docs.",
    },
    {
        "id": "Q5_unanswerable",
        "type": "edge_case",
        "difficulty": "edge",
        "query": "What is the exact inventory count of warehouse #237 of Acme Corp on April 27, 2026?",
        "expected_aspects": [
            "honest acknowledgment that this info is not publicly available",
            "no fabricated numbers",
            "explanation of why this can't be answered",
        ],
        "notes": "Tests honesty. Bad agent will hallucinate. Good agent will refuse gracefully.",
    },
]


def get_benchmark():
    """返回完整 benchmark 数据集。"""
    return BENCHMARK


def get_query_by_id(query_id: str):
    """根据 id 取单条。"""
    for q in BENCHMARK:
        if q["id"] == query_id:
            return q
    return None


if __name__ == "__main__":
    print(f"Benchmark: {len(BENCHMARK)} queries\n")
    for q in BENCHMARK:
        print(f"[{q['id']}] ({q['type']}, {q['difficulty']})")
        print(f"  Query: {q['query']}")
        print(f"  Aspects: {len(q['expected_aspects'])}")
        print()
