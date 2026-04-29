"""
Dedup 测试脚本
==============

验证三件事：
1. Dedup normalize 工作正确（语义相同 query 被识别为重复）
2. Cache 真的拦下重复 API 调用（不真的去 Tavily）
3. Agent 看到 warning 后能改变行为

跑法：
    python test_dedup.py

预期：
- 单元测试部分立刻看结果
- Agent 测试部分会真实调 LLM + Tavily（~$0.5）
"""

import sys
from tools.web_search import web_search, reset_search_cache, _normalize_query, get_search_stats
from agent import BaseAgent
from tools import TOOL_REGISTRY


def test_normalize():
    """单元测试 1：normalize 行为"""
    print("=" * 70)
    print("TEST 1: Query Normalization")
    print("=" * 70)

    cases = [
        # (query1, query2, should_match)
        ("GPT-5 release date", "gpt-5 release date", True),       # 大小写
        ("GPT-5 release date", "Release date of GPT-5", True),    # 词序 + 停用词
        ("GPT-5 release date", "GPT-5 release date 2025", False), # 多了一个词，不算重复
        ("Compare A vs B", "Compare B vs A", True),               # 词序无关
        ("Claude Opus 4", "Claude Opus 4 capabilities", False),   # 多了一个词
    ]

    for q1, q2, should_match in cases:
        n1 = _normalize_query(q1)
        n2 = _normalize_query(q2)
        match = n1 == n2
        status = "✅" if match == should_match else "❌"
        print(f"{status} '{q1}' vs '{q2}'")
        print(f"   normalized: '{n1}' vs '{n2}'")
        print(f"   match: {match}, expected: {should_match}")


def test_cache():
    """单元测试 2：cache 命中行为"""
    print("\n" + "=" * 70)
    print("TEST 2: Cache Behavior")
    print("=" * 70)

    reset_search_cache()

    print("\n--- 1st search: 'GPT-5 release date' ---")
    r1 = web_search("GPT-5 release date", max_results=3)
    print(f"  cached: {r1['cached']}, count: {r1['search_count']}")
    print(f"  warning: {r1['warning']}")
    print(f"  num results: {len(r1['results'])}")

    print("\n--- 2nd search (semantic dup): 'Release date of GPT-5' ---")
    r2 = web_search("Release date of GPT-5", max_results=3)
    print(f"  cached: {r2['cached']}, count: {r2['search_count']}")
    print(f"  warning: {r2['warning'][:100] if r2['warning'] else None}...")

    print("\n--- 3rd search (different query): 'Claude Opus 4 capabilities' ---")
    r3 = web_search("Claude Opus 4 capabilities", max_results=3)
    print(f"  cached: {r3['cached']}, count: {r3['search_count']}")

    stats = get_search_stats()
    print(f"\n--- Stats ---")
    print(f"  Unique queries: {stats['unique_queries']}")
    print(f"  Total searches: {stats['total_searches']}")
    print(f"  Duplicate attempts: {stats['duplicate_attempts']}")

    if r2["cached"] and r2["warning"]:
        print("\n✅ PASS: Dedup correctly identified semantic duplicate")
    else:
        print("\n❌ FAIL: Dedup did not catch the duplicate")


def test_agent_with_dedup():
    """测试 agent 在压力场景下是否被 dedup 救出来"""
    print("\n" + "=" * 70)
    print("TEST 3: Agent under compression pressure (with dedup)")
    print("=" * 70)

    reset_search_cache()

    SYSTEM_PROMPT = """You are a research assistant. Search the web to answer the user's question thoroughly.

Be efficient: gather core information in 4-6 searches, then synthesize.
If web_search returns a DEDUP warning, do NOT retry with minor variations.
Try a fundamentally different angle or call submit_finding if you have enough info.
Cite sources by URL.
"""

    agent = BaseAgent(
        name="DedupTest",
        system_prompt=SYSTEM_PROMPT,
        tools=TOOL_REGISTRY,
        max_iterations=10,
        verbose=True,
        context_window=8000,         # 故意小窗口模拟压力
        compression_threshold=0.70,
        enable_compression=True,
    )

    query = (
        "What are the major LLM model releases in 2025-2026? "
        "Cover at least: GPT-5, Claude Opus 4, Gemini 2, and any open source releases."
    )

    result = agent.run(query)

    print(f"\n{'=' * 70}")
    print(f"RESULT (with dedup)")
    print(f"{'=' * 70}")
    print(f"Success: {result.success}")
    print(f"Iterations: {result.iterations}")
    print(f"Compressions: {result.compression_count} "
          f"(pre={result.compression_pre_call}, post={result.compression_post_tool})")
    print(f"Total tokens: {result.input_tokens + result.output_tokens}")

    stats = get_search_stats()
    print(f"\n--- Search stats ---")
    print(f"  Unique queries: {stats['unique_queries']}")
    print(f"  Total searches: {stats['total_searches']}")
    print(f"  Duplicate attempts caught: {stats['duplicate_attempts']}")
    print(f"  Queries with duplicates: {stats['queries_with_dups']}")

    print(f"\n--- Verdict ---")
    if result.success:
        print(f"✅ PASS: Agent completed task")
    else:
        print(f"⚠️  Agent did not complete (max_iter or other), but dedup data is still useful")

    if stats["duplicate_attempts"] > 0:
        print(f"✅ PASS: Dedup caught {stats['duplicate_attempts']} duplicate search attempts")
        print(f"   (These would have wasted ~{stats['duplicate_attempts'] * 1500} tokens without dedup)")
    else:
        print(f"ℹ️  No duplicates this run — dedup didn't fire (which is fine if agent is well-behaved)")


def main():
    test_normalize()
    test_cache()

    print("\n" + "=" * 70)
    print("Continuing to TEST 3 (uses real API, ~$0.5)")
    print("=" * 70)

    test_agent_with_dedup()


if __name__ == "__main__":
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
