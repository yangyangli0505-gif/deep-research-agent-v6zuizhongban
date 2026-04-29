"""
Context Compression 测试脚本
============================

目的：构造一个会触发压缩的场景，验证压缩机制工作正常。

测试方法：
1. 用很低的 context_window（比如 8000）模拟 "差不多撞墙" 状态
2. 让 agent 跑一个需要多轮搜索的复杂 query
3. 观察是否触发压缩 + 压缩后能否继续完成任务

预期看到:
- "⚠️  Context near limit: X/8000 tokens (75%) → compressing..."
- "✅ Compression done: X → Y tokens (Z% reduction)"
- 任务最终完成（不崩溃）

为什么用小 window 测试，不用真实的 200K?
- 真实跑到 200K 要消耗 30 万 token，~$10
- 小 window 模拟同样的"接近撞墙"状态，~$0.5 就能验证
"""

import sys
from agent import BaseAgent
from tools import TOOL_REGISTRY


SYSTEM_PROMPT = """You are a research assistant. Search the web to answer the user's question thoroughly.

Be exhaustive - try multiple search queries from different angles to gather comprehensive information.
Use web_fetch on important sources to read full content.
Cite sources by URL in your final answer.
"""


def test_with_small_window():
    """模拟小 context window，触发压缩。"""
    print("=" * 70)
    print("TEST: Compression triggered by small context window")
    print("=" * 70)

    agent = BaseAgent(
        name="CompressionTest",
        system_prompt=SYSTEM_PROMPT,
        tools=TOOL_REGISTRY,
        max_iterations=8,
        verbose=True,
        context_window=8000,    # 故意设小，模拟接近撞墙
        compression_threshold=0.70,  # 70% = 5600 tokens
        enable_compression=True,
    )

    query = (
        "What are the major LLM model releases in 2025-2026? "
        "Cover at least: GPT-5, Claude Opus 4, Gemini 2, and any open source releases. "
        "For each, list capabilities and release date."
    )

    result = agent.run(query)

    print(f"\n{'=' * 70}")
    print(f"RESULT")
    print(f"{'=' * 70}")
    print(f"Success: {result.success}")
    print(f"Iterations: {result.iterations}")
    print(f"Compressions triggered: {result.compression_count}")
    print(f"Total tokens: {result.input_tokens + result.output_tokens}")
    print(f"\nFinal answer (first 500 chars):")
    print(result.final_text[:500])

    # 验证
    if result.compression_count > 0:
        print(f"\n✅ PASS: Compression triggered {result.compression_count} time(s)")
    else:
        print(f"\n⚠️  Compression did not trigger. Try with even smaller context_window.")

    if result.success:
        print(f"✅ PASS: Task completed despite compression")
    else:
        print(f"❌ FAIL: Task crashed: {result.error}")


def test_without_compression():
    """对照组：相同设置但 disable compression，应该崩溃。"""
    print("\n" + "=" * 70)
    print("TEST: Same query WITHOUT compression (should fail or truncate)")
    print("=" * 70)

    agent = BaseAgent(
        name="NoCompressionTest",
        system_prompt=SYSTEM_PROMPT,
        tools=TOOL_REGISTRY,
        max_iterations=8,
        verbose=True,
        context_window=8000,
        compression_threshold=0.70,
        enable_compression=False,  # ← 关闭
    )

    query = (
        "What are the major LLM model releases in 2025-2026? "
        "Cover at least: GPT-5, Claude Opus 4, Gemini 2, and any open source releases. "
        "For each, list capabilities and release date."
    )

    result = agent.run(query)

    print(f"\n{'=' * 70}")
    print(f"RESULT (no compression)")
    print(f"{'=' * 70}")
    print(f"Success: {result.success}")
    print(f"Compressions: {result.compression_count} (expected 0)")
    print(f"Error: {result.error}")
    if result.error:
        print(f"\n💡 Expected behavior: errors out due to context window")


def main():
    """跑两组对比测试。"""
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")

    test_with_small_window()

    print("\n" + "=" * 70)
    print("Now running same task WITHOUT compression for comparison...")
    print("=" * 70 + "\n")

    test_without_compression()

    print("\n" + "=" * 70)
    print("DONE - both tests complete")
    print("=" * 70)


if __name__ == "__main__":
    main()
