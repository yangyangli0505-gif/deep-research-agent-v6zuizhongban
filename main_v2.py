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
from pathlib import Path
from datetime import datetime
from orchestrator import ResearchOrchestrator


def build_run_dir() -> tuple[str, Path]:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_id = f"run_{timestamp}"
    run_dir = Path("runs") / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    return run_id, run_dir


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

    run_id, run_dir = build_run_dir()
    print(f"\n[Run] {run_id}")
    print(f"[Artifacts] {run_dir}")

    orchestrator = ResearchOrchestrator(
        parallel=parallel,
        verbose=True,
        run_id=run_id,
        artifact_dir=str(run_dir),
    )
    result = orchestrator.run(user_question)

    # 打印最终报告
    print(f"\n{'#'*60}\n# FINAL REPORT\n{'#'*60}\n")
    print(result["report"])

    # 打印指标
    print(f"\n{'#'*60}\n# METRICS\n{'#'*60}")
    print(json.dumps(result["metrics"], indent=2, ensure_ascii=False))

    # 兼容旧路径
    with open("last_run.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2, default=str)

    # 新路径：每次运行自己的结果目录
    with open(run_dir / "last_run.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2, default=str)

    print(f"\nFull result saved to last_run.json")
    print(f"Run artifacts saved to {run_dir}")


if __name__ == "__main__":
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
