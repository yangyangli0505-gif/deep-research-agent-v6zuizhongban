"""
批量评估脚本
============

跑 v1 (单 agent) 和 v2 (多 agent) 在 5 题 benchmark 上的对比，输出：
- 每题的报告文本
- 每题的 4 维度分数
- v1 vs v2 的指标对比表
- 完整结果保存为 JSON

用法:
    python -m eval.runner                  # 默认跑 v1 + v2
    python -m eval.runner --only v2        # 只跑 v2
    python -m eval.runner --skip-judge     # 不评分，只跑生成
    python -m eval.runner --queries Q1,Q2  # 只跑指定题目

注意:
    完整跑一次（v1 + v2 + judge）大概消耗 50-80 万 token
    按 opus 价格约 $5-15
    建议先用 --queries Q1 跑一道试水，确认无误再跑全套
"""

import os
import sys
import json
import time
from pathlib import Path
from datetime import datetime

# 让脚本能从项目根目录跑
sys.path.insert(0, str(Path(__file__).parent.parent))

from agent import BaseAgent
from tools import TOOL_REGISTRY
from orchestrator import ResearchOrchestrator
from eval.benchmark import get_benchmark
from eval.judge import LLMJudge


# ===== v1 wrapper =====
# v1 是单 agent，我们用 BaseAgent + 默认 system prompt 模拟
V1_SYSTEM_PROMPT = """You are a research assistant. Answer the user's question by searching the web and reading relevant pages.

Guidelines:
- Use web_search to find sources, web_fetch to read details
- Cross-check facts across multiple sources
- Cite sources by URL
- If info isn't available, say so explicitly
- Keep final answer under 600 words, well-structured"""


def run_v1(query: str, verbose: bool = False) -> dict:
    """跑 v1（单 agent）。"""
    start = time.time()
    agent = BaseAgent(
        name="V1-SingleAgent",
        system_prompt=V1_SYSTEM_PROMPT,
        tools=TOOL_REGISTRY,
        max_iterations=10,
        verbose=verbose,
    )
    result = agent.run(query)
    duration = round(time.time() - start, 2)

    return {
        "version": "v1",
        "report": result.final_text if result.success else f"[ERROR: {result.error}]",
        "duration_s": duration,
        "iterations": result.iterations,
        "input_tokens": result.input_tokens,
        "output_tokens": result.output_tokens,
        "total_tokens": result.input_tokens + result.output_tokens,
        "error": result.error,
    }


def run_v2(query: str, verbose: bool = False) -> dict:
    """跑 v2（多 agent 并行）。"""
    start = time.time()
    orchestrator = ResearchOrchestrator(parallel=True, verbose=verbose)
    result = orchestrator.run(query)
    duration = round(time.time() - start, 2)

    return {
        "version": "v2",
        "report": result["report"],
        "duration_s": duration,
        "total_tokens": result["metrics"]["total_tokens"],
        "n_sub_questions": len(result["plan"].get("sub_questions", [])),
        "phase_metrics": result["metrics"]["phases"],
        "plan": result["plan"],
        "findings": result["findings"],
    }


def evaluate_run(query_data: dict, run_result: dict, judge: LLMJudge) -> dict:
    """对单次运行结果评分。"""
    if run_result.get("error"):
        return {"error": f"Skipping eval, run failed: {run_result['error']}"}

    return judge.evaluate(
        query=query_data["query"],
        expected_aspects=query_data["expected_aspects"],
        report=run_result["report"],
        query_type=query_data["type"],
    )


def main():
    args = sys.argv[1:]
    only_version = None
    skip_judge = False
    only_queries = None

    i = 0
    while i < len(args):
        if args[i] == "--only":
            only_version = args[i + 1]
            i += 2
        elif args[i] == "--skip-judge":
            skip_judge = True
            i += 1
        elif args[i] == "--queries":
            only_queries = args[i + 1].split(",")
            i += 2
        else:
            i += 1

    benchmark = get_benchmark()
    if only_queries:
        benchmark = [q for q in benchmark if q["id"] in only_queries or q["id"].split("_")[0] in only_queries]
    if not benchmark:
        print(f"No queries match {only_queries}")
        return

    print(f"\n{'='*70}")
    print(f"BENCHMARK EVALUATION")
    print(f"  Queries: {len(benchmark)}")
    print(f"  Versions: {only_version or 'v1 + v2'}")
    print(f"  Judge: {'disabled' if skip_judge else 'enabled'}")
    print(f"{'='*70}\n")

    judge = LLMJudge() if not skip_judge else None
    results = []

    for q in benchmark:
        print(f"\n{'#'*70}")
        print(f"# {q['id']}: {q['query'][:80]}")
        print(f"# Type: {q['type']}, Difficulty: {q['difficulty']}")
        print(f"{'#'*70}")

        entry = {"query_data": q, "runs": {}}

        # v1
        if only_version != "v2":
            print(f"\n--- Running v1 (single agent) ---")
            v1_result = run_v1(q["query"], verbose=False)
            print(f"  done: {v1_result['duration_s']}s, {v1_result['total_tokens']} tokens, "
                  f"{v1_result['iterations']} iterations")
            if not skip_judge and not v1_result.get("error"):
                print(f"  judging v1...")
                v1_score = evaluate_run(q, v1_result, judge)
                v1_result["score"] = v1_score
                if "error" not in v1_score:
                    print(f"  v1 scores: completeness={v1_score['completeness']}, "
                          f"citation={v1_score['citation']}, depth={v1_score['depth']}, "
                          f"clarity={v1_score['clarity']}, total={v1_score['total_score']}/40")
            entry["runs"]["v1"] = v1_result

        # v2
        if only_version != "v1":
            print(f"\n--- Running v2 (multi agent) ---")
            v2_result = run_v2(q["query"], verbose=False)
            print(f"  done: {v2_result['duration_s']}s, {v2_result['total_tokens']} tokens, "
                  f"{v2_result['n_sub_questions']} sub-questions")
            if not skip_judge:
                print(f"  judging v2...")
                v2_score = evaluate_run(q, v2_result, judge)
                v2_result["score"] = v2_score
                if "error" not in v2_score:
                    print(f"  v2 scores: completeness={v2_score['completeness']}, "
                          f"citation={v2_score['citation']}, depth={v2_score['depth']}, "
                          f"clarity={v2_score['clarity']}, total={v2_score['total_score']}/40")
            entry["runs"]["v2"] = v2_result

        results.append(entry)

    # 保存完整结果
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = Path(__file__).parent / "results"
    out_dir.mkdir(exist_ok=True)
    out_path = out_dir / f"eval_{timestamp}.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2, default=str)
    print(f"\n\n✅ Full results saved to: {out_path}")

    # 打印对比表
    if not skip_judge and only_version is None:
        print_comparison(results)


def print_comparison(results: list):
    """打印 v1 vs v2 对比表。"""
    print(f"\n\n{'='*90}")
    print(f"V1 vs V2 COMPARISON SUMMARY")
    print(f"{'='*90}\n")

    print(f"{'Query':<20} {'v1 score':<12} {'v2 score':<12} {'v1 time':<10} {'v2 time':<10} {'v1 tokens':<12} {'v2 tokens':<12}")
    print(f"{'-'*90}")

    v1_scores, v2_scores = [], []
    v1_times, v2_times = [], []
    v1_tokens, v2_tokens = [], []

    for entry in results:
        qid = entry["query_data"]["id"].split("_")[0]
        v1 = entry["runs"].get("v1", {})
        v2 = entry["runs"].get("v2", {})
        v1s = v1.get("score", {}).get("total_score", "-")
        v2s = v2.get("score", {}).get("total_score", "-")
        v1t = v1.get("duration_s", "-")
        v2t = v2.get("duration_s", "-")
        v1tk = v1.get("total_tokens", "-")
        v2tk = v2.get("total_tokens", "-")

        print(f"{qid:<20} {str(v1s)+'/40':<12} {str(v2s)+'/40':<12} {str(v1t)+'s':<10} {str(v2t)+'s':<10} {v1tk!s:<12} {v2tk!s:<12}")

        if isinstance(v1s, int): v1_scores.append(v1s)
        if isinstance(v2s, int): v2_scores.append(v2s)
        if isinstance(v1t, (int, float)): v1_times.append(v1t)
        if isinstance(v2t, (int, float)): v2_times.append(v2t)
        if isinstance(v1tk, int): v1_tokens.append(v1tk)
        if isinstance(v2tk, int): v2_tokens.append(v2tk)

    print(f"{'-'*90}")
    if v1_scores and v2_scores:
        avg_v1 = sum(v1_scores) / len(v1_scores)
        avg_v2 = sum(v2_scores) / len(v2_scores)
        delta = ((avg_v2 - avg_v1) / avg_v1 * 100) if avg_v1 > 0 else 0
        print(f"\nQuality (avg total score / 40):")
        print(f"  v1: {avg_v1:.2f} | v2: {avg_v2:.2f} | Δ: {delta:+.1f}%")

    if v1_times and v2_times:
        avg_v1t = sum(v1_times) / len(v1_times)
        avg_v2t = sum(v2_times) / len(v2_times)
        delta = ((avg_v2t - avg_v1t) / avg_v1t * 100) if avg_v1t > 0 else 0
        print(f"\nLatency (avg seconds):")
        print(f"  v1: {avg_v1t:.1f}s | v2: {avg_v2t:.1f}s | Δ: {delta:+.1f}%")

    if v1_tokens and v2_tokens:
        avg_v1tk = sum(v1_tokens) / len(v1_tokens)
        avg_v2tk = sum(v2_tokens) / len(v2_tokens)
        delta = ((avg_v2tk - avg_v1tk) / avg_v1tk * 100) if avg_v1tk > 0 else 0
        print(f"\nCost (avg tokens):")
        print(f"  v1: {avg_v1tk:.0f} | v2: {avg_v2tk:.0f} | Δ: {delta:+.1f}%")

    # 各维度细分
    if v1_scores and v2_scores:
        dims = ["completeness", "citation", "depth", "clarity"]
        print(f"\nPer-dimension comparison (avg, 0-10):")
        print(f"{'Dimension':<15} {'v1':<8} {'v2':<8} {'Δ%':<8}")
        for dim in dims:
            v1_dim = [e["runs"]["v1"]["score"][dim] for e in results
                     if "v1" in e["runs"] and isinstance(e["runs"]["v1"].get("score", {}).get(dim), int)]
            v2_dim = [e["runs"]["v2"]["score"][dim] for e in results
                     if "v2" in e["runs"] and isinstance(e["runs"]["v2"].get("score", {}).get(dim), int)]
            if v1_dim and v2_dim:
                avg1 = sum(v1_dim) / len(v1_dim)
                avg2 = sum(v2_dim) / len(v2_dim)
                d = ((avg2 - avg1) / avg1 * 100) if avg1 > 0 else 0
                print(f"  {dim:<13} {avg1:<8.2f} {avg2:<8.2f} {d:+.1f}%")


if __name__ == "__main__":
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
