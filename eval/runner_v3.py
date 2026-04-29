"""
3-Way Evaluation Runner (v1 vs v2 vs v3)
========================================

扩展 Day 3 的 runner，支持 v3（Router）评估。

用法:
    # 全套 v1 vs v2 vs v3
    python -m eval.runner_v3

    # 只跑 v3（最常见用法，因为 v1/v2 已经有 Day 3 数据）
    python -m eval.runner_v3 --only v3

    # 只跑某几题
    python -m eval.runner_v3 --queries Q1,Q5

    # 不评分
    python -m eval.runner_v3 --skip-judge

为什么单独写 runner_v3 而不是改 runner.py？
- 保留 Day 3 的 v1 vs v2 实验结果（不污染历史 baseline）
- v3 的指标维度多了 routing 阶段，单独处理更清晰
"""

import os
import sys
import json
import time
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent))

from agent import BaseAgent
from tools import TOOL_REGISTRY
from orchestrator import ResearchOrchestrator
from smart_orchestrator import SmartOrchestrator
from eval.benchmark import get_benchmark
from eval.judge import LLMJudge


V1_SYSTEM_PROMPT = """You are a research assistant. Answer the user's question by searching the web and reading relevant pages.

Guidelines:
- Use web_search to find sources, web_fetch to read details
- Cross-check facts across multiple sources
- Cite sources by URL
- If info isn't available, say so explicitly
- Keep final answer under 600 words, well-structured"""


def run_v1(query: str) -> dict:
    start = time.time()
    agent = BaseAgent(
        name="V1",
        system_prompt=V1_SYSTEM_PROMPT,
        tools=TOOL_REGISTRY,
        max_iterations=10,
        verbose=False,
    )
    r = agent.run(query)
    return {
        "version": "v1",
        "report": r.final_text if r.success else f"[ERROR: {r.error}]",
        "duration_s": round(time.time() - start, 2),
        "iterations": r.iterations,
        "total_tokens": r.input_tokens + r.output_tokens,
        "error": r.error,
    }


def run_v2(query: str) -> dict:
    start = time.time()
    o = ResearchOrchestrator(parallel=True, verbose=False)
    r = o.run(query)
    return {
        "version": "v2",
        "report": r["report"],
        "duration_s": round(time.time() - start, 2),
        "total_tokens": r["metrics"]["total_tokens"],
        "n_sub_questions": len(r["plan"].get("sub_questions", [])),
    }


def run_v3(query: str) -> dict:
    start = time.time()
    o = SmartOrchestrator(verbose=False)
    r = o.run(query)
    return {
        "version": "v3",
        "report": r["report"],
        "duration_s": round(time.time() - start, 2),
        "total_tokens": r["metrics"]["total_tokens"],
        "route": r["route"],
        "route_confidence": r["route_decision"].get("confidence", "unknown"),
        "route_reasoning": r["route_decision"].get("reasoning", ""),
    }


def evaluate_run(query_data: dict, run_result: dict, judge: LLMJudge) -> dict:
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

    versions_to_run = [only_version] if only_version else ["v1", "v2", "v3"]

    print(f"\n{'='*70}")
    print(f"3-WAY BENCHMARK EVALUATION")
    print(f"  Queries: {len(benchmark)}")
    print(f"  Versions: {', '.join(versions_to_run)}")
    print(f"  Judge: {'disabled' if skip_judge else 'enabled'}")
    print(f"{'='*70}\n")

    judge = LLMJudge() if not skip_judge else None
    results = []

    runners = {"v1": run_v1, "v2": run_v2, "v3": run_v3}

    for q in benchmark:
        print(f"\n{'#'*70}")
        print(f"# {q['id']}: {q['query'][:80]}")
        print(f"# Type: {q['type']}")
        print(f"{'#'*70}")

        entry = {"query_data": q, "runs": {}}

        for ver in versions_to_run:
            print(f"\n--- Running {ver} ---")
            run_result = runners[ver](q["query"])

            extra = ""
            if ver == "v3":
                extra = f" → route={run_result.get('route')} (conf={run_result.get('route_confidence')})"

            print(f"  done: {run_result['duration_s']}s, {run_result['total_tokens']} tokens{extra}")

            if not skip_judge and not run_result.get("error"):
                print(f"  judging {ver}...")
                score = evaluate_run(q, run_result, judge)
                run_result["score"] = score
                if "error" not in score:
                    print(f"  {ver} scores: completeness={score['completeness']}, "
                          f"citation={score['citation']}, depth={score['depth']}, "
                          f"clarity={score['clarity']}, total={score['total_score']}/40")

            entry["runs"][ver] = run_result

        results.append(entry)

    # 保存
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = Path(__file__).parent / "results"
    out_dir.mkdir(exist_ok=True)
    out_path = out_dir / f"eval_v3_{timestamp}.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2, default=str)
    print(f"\n\n✅ Full results saved to: {out_path}")

    # 对比表
    if not skip_judge and len(versions_to_run) > 1:
        print_3way_comparison(results, versions_to_run)


def print_3way_comparison(results: list, versions: list):
    print(f"\n\n{'='*100}")
    print(f"3-WAY COMPARISON SUMMARY")
    print(f"{'='*100}\n")

    # 每题分版本对比
    headers = ["Query", "Type"]
    for v in versions:
        headers.extend([f"{v} score", f"{v} time", f"{v} tokens"])
    if "v3" in versions:
        headers.append("v3 route")

    print(" | ".join(f"{h:<13}" for h in headers))
    print("-" * (15 * len(headers)))

    metric_buckets = {v: {"scores": [], "times": [], "tokens": []} for v in versions}
    route_distribution = {}

    for entry in results:
        qid = entry["query_data"]["id"].split("_")[0]
        qtype = entry["query_data"]["type"][:10]
        row = [qid, qtype]

        for v in versions:
            r = entry["runs"].get(v, {})
            score = r.get("score", {}).get("total_score", "-")
            t = r.get("duration_s", "-")
            tk = r.get("total_tokens", "-")
            row.extend([f"{score}/40", f"{t}s", str(tk)])

            if isinstance(score, int): metric_buckets[v]["scores"].append(score)
            if isinstance(t, (int, float)): metric_buckets[v]["times"].append(t)
            if isinstance(tk, int): metric_buckets[v]["tokens"].append(tk)

        if "v3" in versions:
            v3_route = entry["runs"].get("v3", {}).get("route", "-")
            row.append(v3_route[:13])
            route_distribution[v3_route] = route_distribution.get(v3_route, 0) + 1

        print(" | ".join(f"{c:<13}" for c in row))

    print("-" * (15 * len(headers)))

    # 平均指标
    print(f"\n{'='*60}")
    print(f"AGGREGATE METRICS")
    print(f"{'='*60}\n")

    for v in versions:
        b = metric_buckets[v]
        if b["scores"]:
            avg_score = sum(b["scores"]) / len(b["scores"])
            avg_time = sum(b["times"]) / len(b["times"])
            avg_tokens = sum(b["tokens"]) / len(b["tokens"])
            print(f"{v}: avg score={avg_score:.2f}/40, avg time={avg_time:.1f}s, avg tokens={avg_tokens:.0f}")

    # v3 vs v2 提升对比（如果都跑了）
    if "v2" in versions and "v3" in versions:
        v2_avg = sum(metric_buckets["v2"]["scores"]) / max(1, len(metric_buckets["v2"]["scores"]))
        v3_avg = sum(metric_buckets["v3"]["scores"]) / max(1, len(metric_buckets["v3"]["scores"]))
        v2_tokens = sum(metric_buckets["v2"]["tokens"]) / max(1, len(metric_buckets["v2"]["tokens"]))
        v3_tokens = sum(metric_buckets["v3"]["tokens"]) / max(1, len(metric_buckets["v3"]["tokens"]))

        score_delta = ((v3_avg - v2_avg) / v2_avg * 100) if v2_avg > 0 else 0
        token_delta = ((v3_tokens - v2_tokens) / v2_tokens * 100) if v2_tokens > 0 else 0

        print(f"\n--- v3 vs v2 ---")
        print(f"  Score:  {v2_avg:.2f} → {v3_avg:.2f} (Δ {score_delta:+.1f}%)")
        print(f"  Tokens: {v2_tokens:.0f} → {v3_tokens:.0f} (Δ {token_delta:+.1f}%)")

    # 路由分布
    if route_distribution:
        print(f"\n--- v3 Routing Distribution ---")
        for r, c in route_distribution.items():
            print(f"  {r}: {c}/{len(results)}")

    # 各维度
    if "v3" in versions and "v2" in versions:
        dims = ["completeness", "citation", "depth", "clarity"]
        print(f"\n--- Per-dimension (v2 vs v3) ---")
        for dim in dims:
            v2_d = [e["runs"]["v2"]["score"][dim] for e in results
                    if "v2" in e["runs"] and isinstance(e["runs"]["v2"].get("score", {}).get(dim), int)]
            v3_d = [e["runs"]["v3"]["score"][dim] for e in results
                    if "v3" in e["runs"] and isinstance(e["runs"]["v3"].get("score", {}).get(dim), int)]
            if v2_d and v3_d:
                a2 = sum(v2_d) / len(v2_d)
                a3 = sum(v3_d) / len(v3_d)
                d = ((a3 - a2) / a2 * 100) if a2 > 0 else 0
                print(f"  {dim:<13} v2={a2:.2f}, v3={a3:.2f} (Δ {d:+.1f}%)")


if __name__ == "__main__":
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
