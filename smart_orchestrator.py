"""
SmartOrchestrator (v3) - 带智能路由的协调器
=========================================

工作流:
    Query → Router → 决策
                       ├─ simple_factual / unanswerable → v1 单 agent
                       └─ complex_research → v2 多 agent

设计决策:

1. v3 不是替代 v2，是"v2 + Router"的组合
   - v3.run() 内部根据路由结果调用 v1 单 agent 或 v2 ResearchOrchestrator
   - 这是组合，不是继承——更灵活、更易测试

2. Router 失败时保守降级到 v2
   - "宁可慢一点用 v2 都不要错误地走 v1 错过细节"
   - 这是 production-ready agent 的关键原则

3. 完整 metrics 追踪
   - 包含 router 阶段耗时和 token
   - 让评估时能看到"router 加上去后总成本变化"
"""

import time
from agent import BaseAgent, AgentResult
from tools import TOOL_REGISTRY
from agents.router import QueryRouterAgent
from orchestrator import ResearchOrchestrator


# v1 单 agent 的 system prompt
V1_SINGLE_AGENT_PROMPT = """You are a research assistant. Answer the user's question by searching the web and reading relevant pages.

Guidelines:
- Use web_search to find sources, web_fetch to read details
- Cross-check facts across multiple sources
- Cite sources by URL
- If info isn't available, say so explicitly (don't fabricate)
- Keep final answer under 600 words, well-structured"""


class SmartOrchestrator:
    """v3: Router 智能分流 + v1/v2 双路径。"""

    def __init__(
        self,
        parallel_v2: bool = True,
        verbose: bool = True,
        force_route: str = None,  # 调试用：强制走某条路径
    ):
        """
        Args:
            parallel_v2: v2 路径是否用并行 researcher（默认 True）
            verbose: 是否打印日志
            force_route: 跳过 router，强制走指定路径（"v1" / "v2"）
        """
        self.parallel_v2 = parallel_v2
        self.verbose = verbose
        self.force_route = force_route

    def run(self, user_question: str) -> dict:
        """
        Returns:
            dict 包含：
                - report: 最终报告
                - route: 走的路径
                - route_decision: Router 的完整决策
                - metrics: 性能指标
        """
        start_time = time.time()
        metrics = {"phases": {}}

        # ===== Phase 0: Routing =====
        if self.force_route:
            route = "complex_research" if self.force_route == "v2" else "simple_factual"
            route_decision = {
                "route": route,
                "confidence": "high",
                "reasoning": f"FORCED via force_route={self.force_route}",
                "_tokens": 0,
            }
            metrics["phases"]["routing"] = {"duration_s": 0, "tokens": 0, "skipped": True}
        else:
            if self.verbose:
                print(f"\n{'='*60}\nPHASE 0: ROUTING\n{'='*60}")
            phase_start = time.time()

            router = QueryRouterAgent(verbose=self.verbose)
            route_decision = router.route(user_question)
            route = route_decision["route"]

            metrics["phases"]["routing"] = {
                "duration_s": round(time.time() - phase_start, 2),
                "tokens": route_decision.get("_tokens", 0),
                "decision": route,
                "confidence": route_decision.get("confidence", "unknown"),
            }

            if self.verbose:
                print(f"\n→ Route: {route} (confidence={route_decision.get('confidence')})")
                print(f"  Reason: {route_decision.get('reasoning', 'N/A')}")

        # ===== Execute based on route =====
        if route in ("simple_factual", "unanswerable"):
            # 走 v1 单 agent
            if self.verbose:
                print(f"\n{'='*60}\nEXECUTING via v1 SINGLE AGENT\n{'='*60}")
            phase_start = time.time()

            agent = BaseAgent(
                name="V3-V1path",
                system_prompt=V1_SINGLE_AGENT_PROMPT,
                tools=TOOL_REGISTRY,
                max_iterations=10,
                verbose=self.verbose,
            )
            v1_result = agent.run(user_question)

            metrics["phases"]["execution"] = {
                "duration_s": round(time.time() - phase_start, 2),
                "tokens": v1_result.input_tokens + v1_result.output_tokens,
                "iterations": v1_result.iterations,
                "path": "v1_single_agent",
            }

            report = v1_result.final_text if v1_result.success else f"[ERROR: {v1_result.error}]"

        else:
            # 走 v2 多 agent
            if self.verbose:
                print(f"\n{'='*60}\nEXECUTING via v2 MULTI-AGENT\n{'='*60}")
            phase_start = time.time()

            orchestrator = ResearchOrchestrator(parallel=self.parallel_v2, verbose=self.verbose)
            v2_result = orchestrator.run(user_question)

            metrics["phases"]["execution"] = {
                "duration_s": round(time.time() - phase_start, 2),
                "tokens": v2_result["metrics"]["total_tokens"],
                "n_sub_questions": len(v2_result["plan"].get("sub_questions", [])),
                "path": "v2_multi_agent",
                "v2_phase_metrics": v2_result["metrics"]["phases"],
            }

            report = v2_result["report"]

        # ===== Total =====
        metrics["total_duration_s"] = round(time.time() - start_time, 2)
        metrics["total_tokens"] = (
            metrics["phases"]["routing"].get("tokens", 0)
            + metrics["phases"]["execution"]["tokens"]
        )
        metrics["route"] = route

        if self.verbose:
            print(f"\n{'='*60}\nDONE\n{'='*60}")
            print(f"Route: {route}")
            print(f"Total duration: {metrics['total_duration_s']}s")
            print(f"Total tokens: {metrics['total_tokens']}")

        return {
            "report": report,
            "route": route,
            "route_decision": route_decision,
            "metrics": metrics,
        }
