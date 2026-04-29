"""
v2 入口
=======

跑一个完整的多 agent 研究流程。

用法:
    python main_v2.py
    python main_v2.py "对比 LightGBM 和 XGBoost 在时序异常检测上的差异"
    python main_v2.py --serial "你的问题"     # 强制串行执行（调试用）
"""

import sys
import json
from orchestrator import ResearchOrchestrator


def main():
    args = sys.argv[1:]
    parallel = True

    if args and args[0] == "--serial":
        parallel = False
        args = args[1:]

    if args:
        user_question = " ".join(args)
    else:
        user_question = (
            "Compare LightGBM and XGBoost for time-series anomaly detection: "
            "which one performs better and why?"
        )

    orchestrator = ResearchOrchestrator(parallel=parallel, verbose=True)
    result = orchestrator.run(user_question)

    # 打印最终报告
    print(f"\n{'#'*60}\n# FINAL REPORT\n{'#'*60}\n")
    print(result["report"])

    # 打印指标
    print(f"\n{'#'*60}\n# METRICS\n{'#'*60}")
    print(json.dumps(result["metrics"], indent=2))

    # 把完整结果写到 JSON 文件，方便后续评估
    with open("last_run.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2, default=str)
    print(f"\nFull result saved to last_run.json")


if __name__ == "__main__":
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
