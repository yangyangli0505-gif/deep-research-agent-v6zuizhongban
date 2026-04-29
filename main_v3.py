"""
v3 入口
=======

跑 v3 (Smart Router + v1/v2 双路径)。

用法:
    python main_v3.py
    python main_v3.py "Compare LightGBM and XGBoost"
    python main_v3.py --force-v1 "Who is the CEO of OpenAI?"  # 调试用
    python main_v3.py --force-v2 "Hello world"               # 调试用
"""

import sys
import json
from smart_orchestrator import SmartOrchestrator


def main():
    args = sys.argv[1:]
    force_route = None

    if args and args[0] == "--force-v1":
        force_route = "v1"
        args = args[1:]
    elif args and args[0] == "--force-v2":
        force_route = "v2"
        args = args[1:]

    if args:
        user_question = " ".join(args)
    else:
        user_question = (
            "Compare LightGBM and XGBoost for time-series anomaly detection: "
            "which one performs better and why?"
        )

    orchestrator = SmartOrchestrator(verbose=True, force_route=force_route)
    result = orchestrator.run(user_question)

    print(f"\n{'#'*60}\n# FINAL REPORT\n{'#'*60}\n")
    print(result["report"])

    print(f"\n{'#'*60}\n# METRICS\n{'#'*60}")
    print(json.dumps(result["metrics"], indent=2))
    print(f"\nRoute taken: {result['route']}")
    print(f"Reasoning: {result['route_decision'].get('reasoning', 'N/A')}")

    with open("last_run_v3.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2, default=str)
    print(f"\nFull result saved to last_run_v3.json")


if __name__ == "__main__":
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
