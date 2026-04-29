"""
Orchestrator - 多 agent 协调器
==============================

职责:
    1. 调用 Planner 获取子任务列表
    2. 为每个子任务起一个 ResearcherAgent，并行执行
    3. 收集所有 finding，调用 Synthesizer 输出最终报告

关键设计:

1. 并行 vs 串行
   提供两种执行模式：
   - parallel=True: 用 ThreadPoolExecutor 并行（IO bound，线程足够）
   - parallel=False: 串行（调试时用，日志更清晰）

   为什么用线程池而不是 asyncio？
   - Anthropic SDK 的同步客户端用线程更直接
   - 如果想用 asyncio 要换 AsyncAnthropic 客户端，整个 BaseAgent 要重写
   - 工程权衡：线程池足够用，简单可靠

2. 失败容忍
   单个 Researcher 失败不影响其他 researcher。
   所有 finding 不管成功失败都会传给 Synthesizer，
   Synthesizer 会处理"某个 finding 失败"的情况。

3. 评估指标收集
   总耗时、总 token、各阶段 token 分布——这些数据是后续做评估对比用的。
"""

import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from agents import PlannerAgent, ResearcherAgent, SynthesizerAgent


class ResearchOrchestrator:
    def __init__(
        self,
        parallel: bool = True,
        max_workers: int = 5,
        verbose: bool = True,
    ):
        """
        Args:
            parallel: 是否并行执行 researchers
            max_workers: 并行时的最大线程数
            verbose: 是否打印日志
        """
        self.parallel = parallel
        self.max_workers = max_workers
        self.verbose = verbose

    def run(self, user_question: str) -> dict:
        """完整执行一次研究。

        Returns:
            dict 包含:
                - report: 最终报告文本
                - plan: Planner 输出的计划
                - findings: 所有 Researcher 的 finding
                - metrics: 性能指标
        """
        start_time = time.time()
        metrics = {"phases": {}}

        # ===== Phase 1: Planning =====
        if self.verbose:
            print(f"\n{'='*60}\nPHASE 1: PLANNING\n{'='*60}")
        phase_start = time.time()

        planner = PlannerAgent(verbose=self.verbose)
        plan = planner.plan(user_question)

        metrics["phases"]["planning"] = {
            "duration_s": round(time.time() - phase_start, 2),
            "input_tokens": planner.total_input_tokens,
            "output_tokens": planner.total_output_tokens,
        }

        if "error" in plan:
            return {
                "report": f"[Planning failed: {plan['error']}]",
                "plan": plan,
                "findings": [],
                "metrics": metrics,
            }

        if self.verbose:
            print(f"\nPlan: {len(plan.get('sub_questions', []))} sub-questions")
            for sq in plan.get("sub_questions", []):
                print(f"  [{sq['id']}] {sq['question']}")

        # ===== Phase 2: Researching =====
        if self.verbose:
            print(f"\n{'='*60}\nPHASE 2: RESEARCHING (parallel={self.parallel})\n{'='*60}")
        phase_start = time.time()

        sub_questions = plan.get("sub_questions", [])
        findings = self._run_researchers(sub_questions)

        researcher_tokens = sum(f.get("_tokens", 0) for f in findings)
        metrics["phases"]["researching"] = {
            "duration_s": round(time.time() - phase_start, 2),
            "total_tokens": researcher_tokens,
            "n_researchers": len(sub_questions),
        }

        # ===== Phase 3: Synthesizing =====
        if self.verbose:
            print(f"\n{'='*60}\nPHASE 3: SYNTHESIZING\n{'='*60}")
        phase_start = time.time()

        synthesizer = SynthesizerAgent(verbose=self.verbose)
        report = synthesizer.synthesize(
            main_question=plan.get("main_question", user_question),
            findings=findings,
        )

        metrics["phases"]["synthesizing"] = {
            "duration_s": round(time.time() - phase_start, 2),
            "input_tokens": synthesizer.total_input_tokens,
            "output_tokens": synthesizer.total_output_tokens,
        }

        # ===== 总指标 =====
        metrics["total_duration_s"] = round(time.time() - start_time, 2)
        metrics["total_tokens"] = (
            metrics["phases"]["planning"]["input_tokens"]
            + metrics["phases"]["planning"]["output_tokens"]
            + researcher_tokens
            + metrics["phases"]["synthesizing"]["input_tokens"]
            + metrics["phases"]["synthesizing"]["output_tokens"]
        )

        if self.verbose:
            print(f"\n{'='*60}\nDONE\n{'='*60}")
            print(f"Total duration: {metrics['total_duration_s']}s")
            print(f"Total tokens: {metrics['total_tokens']}")

        return {
            "report": report,
            "plan": plan,
            "findings": findings,
            "metrics": metrics,
        }

    def _run_researchers(self, sub_questions: list[dict]) -> list[dict]:
        """并行或串行执行所有 researchers。"""
        if not sub_questions:
            return []

        if not self.parallel or len(sub_questions) == 1:
            # 串行
            findings = []
            for sq in sub_questions:
                finding = self._run_single_researcher(sq)
                findings.append(finding)
            return findings

        # 并行
        findings = [None] * len(sub_questions)  # 保持顺序
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            future_to_idx = {
                executor.submit(self._run_single_researcher, sq): i
                for i, sq in enumerate(sub_questions)
            }
            for future in as_completed(future_to_idx):
                idx = future_to_idx[future]
                try:
                    findings[idx] = future.result()
                except Exception as e:
                    findings[idx] = {
                        "error": f"Researcher crashed: {e}",
                        "sub_question": sub_questions[idx]["question"],
                        "summary": "Research crashed",
                        "key_facts": [],
                        "sources": [],
                        "confidence": "low",
                    }
        return findings

    def _run_single_researcher(self, sub_question: dict) -> dict:
        """跑单个 researcher。"""
        researcher = ResearcherAgent(
            researcher_id=f"Researcher-{sub_question['id']}",
            verbose=self.verbose,
        )
        finding = researcher.research(
            sub_question=sub_question["question"],
            rationale=sub_question.get("rationale", ""),
        )
        finding["sub_question"] = sub_question["question"]
        finding["sub_id"] = sub_question["id"]
        return finding
