[English](README.md) | [中文](README.zh.md)
# Deep Research Agent

> A composable multi-agent research system built from scratch in pure Python.
> Embeddable agent infrastructure, not a ChatGPT replacement.

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

## What this is

A research agent that takes a complex question, breaks it into focused sub-questions, researches each in parallel via web search, and synthesizes findings into a cited report.

**Why not just use ChatGPT?** This is **infrastructure**, not a consumer product:

- **Embeddable** in any Python system (knowledge bases, support bots, data pipelines)
- **Observable**: every sub-agent's token usage, iterations, and failures are logged
- **Customizable**: swap LLM, search engine, or routing logic with single-file changes
- **Privacy-friendly**: data flow stays on your infrastructure (works with self-hosted LLMs via base_url config)

Think of it as the "brick" you build with, not the "house" you live in.

## Architecture

```mermaid
flowchart TD
    Q[User Query] --> R[QueryRouterAgent<br/>~2s LLM call]
    R -->|simple_factual| V1[Single Agent<br/>v1 path]
    R -->|unanswerable| V1
    R -->|complex_research| P[PlannerAgent<br/>JSON sub-questions]
    P --> S1[ResearcherAgent #1]
    P --> S2[ResearcherAgent #2]
    P --> S3[ResearcherAgent #N]
    S1 --> Sy[SynthesizerAgent<br/>cited report]
    S2 --> Sy
    S3 --> Sy
    V1 --> O[Final Report]
    Sy --> O

    style R fill:#fff4e6
    style P fill:#e6f3ff
    style Sy fill:#e6ffe6
    style V1 fill:#ffe6e6
```

**Cross-cutting concerns** (in `BaseAgent` harness layer):

- **Context Compression**: two-layer defense (pre-call + post-tool) auto-summarizes when messages reach 70% of context window
- **Search Deduplication**: tool-layer cache prevents repeat queries with normalize-based matching

## Quick Start

```bash
# Clone & install
git clone https://github.com/<your_username>/deep-research-agent.git
cd deep-research-agent
python -m venv .venv
.venv/bin/activate  # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Configure
cp .env.example .env
# Edit .env: ANTHROPIC_API_KEY, TAVILY_API_KEY, ANTHROPIC_MODEL

# Run
python main_v3.py "Compare LightGBM and XGBoost for time-series anomaly detection"
```

## Design Decisions (the "why")

### 1. No LangChain

Built directly on the Anthropic SDK. Reasoning:

- LangChain's Agent abstraction adds friction once LLMs natively support tool_use
- Black-box behavior makes debugging hard
- Writing a ReAct loop from scratch (~150 lines) gives full control over every state transition

### 2. tool_use for structured output

Both `Planner` and `Researcher` use forced tool_use to constrain output schema (`submit_plan`, `submit_finding`). This is more reliable than asking the LLM to output JSON and parsing with regex — Claude's official best practice.

### 3. Two-layer compression defense

ReAct tutorials suggest checking token usage at the start of each loop iteration. **In practice this is too late**: a single `web_fetch` returning 8000 chars can spike messages by 25% within one iteration, and the next pre-call check happens after the spike. Solution: also check immediately after `tool_result` is appended (post-tool layer).

This bug was discovered through testing, not through reading docs. See [BUG_FIX_STORY.md](docs/BUG_FIX_STORY.md).

### 4. Tool description as behavior modifier

Search dedup is implemented at tool layer. Surprisingly, in our testing the dedup cache was **never hit** — yet behavior improved dramatically. Reason: the tool description tells the LLM "this tool has built-in dedup, repeated queries return cached results", and the LLM proactively avoids repetition.

**Tool descriptions are not just API docs — they shape behavior.** This realization came from running A/B style ablations, not from reading any tutorial.

## Benchmark Results

5-query benchmark covering 5 query types, evaluated by LLM-as-judge on 4 dimensions (completeness, citation, depth, clarity). Each scored 0-40.

### v1 (single agent) vs v2 (multi-agent)

| Query | Type | v1 | v2 | Winner |
|---|---|---|---|---|
| Q1 | factual | **38** | 31 | v1 |
| Q2 | comparative | 29 | **34** | v2 (+17%) |
| Q3 | temporal | 23 | **33** | v2 (+43%) |
| Q4 | deep technical | 34 | **35** | v2 |
| Q5 | edge (unanswerable) | **39** | 33 | v1 |
| **avg** | - | **32.6** | **33.2** | +1.8% |

**Key insight**: multi-agent isn't universally better. It wins on comparative/temporal/deep but loses on simple factual and edge cases due to over-engineering. This drove v3's router design.

### Latency: parallel vs sequential

Same complex query (Q3, "LLM releases 2025-2026"):

| Mode | Total | Research phase |
|---|---|---|
| Sequential | 198.0s | 157.8s |
| Parallel (3 sub-agents) | 93.1s | 58.1s |
| **Improvement** | **-53%** | **-63%** |

Speedup of ~2.7x on research phase (3 sub-agents, theoretical max 3x — loss is API rate limits + serialization).

### Compression robustness (8K window stress test)

Compression triggers under intentional small context (8K window) on a complex multi-source query:

| Version | Iterations | Compressions | Outcome |
|---|---|---|---|
| v3.1 | 8 | 4 (3 fired at >100%) | max_iter fail (timing bug) |
| v3.2 | 8 | 7 (mostly 84-99%) | max_iter fail (search loop) |
| **v3.3** | **7** | **1** | **success** ✅ |

v3.3 reduces compression count by 86% over v3.2, despite dedup cache being hit 0 times — see Design Decision #4.

## Evolution Timeline

```mermaid
gantt
    title Project Evolution (5 Iterations, 3 Production-Grade Bug Fixes)
    dateFormat  YYYY-MM-DD
    section Architecture
    v1 Single Agent + ReAct loop      :v1, 2026-04-25, 1d
    v2 Multi-Agent (Planner-Researcher-Synthesizer) :v2, after v1, 1d
    v3 Smart Router                   :v3, after v2, 1d
    section Harness
    v3.1 Context Compression          :v31, after v3, 1d
    v3.2 Two-Layer Defense (timing fix):v32, after v31, 1d
    v3.3 Search Dedup (loop fix)      :v33, after v32, 1d
```

Each version has bench data and a debugging story behind it. See [PROJECT_HISTORY.md](docs/PROJECT_HISTORY.md).

## Project Structure

```
deep-research-agent/
├── agent.py                    # BaseAgent (harness with compression)
├── token_counter.py            # Token estimation
├── compression.py              # Recency+saliency compression
├── orchestrator.py             # v2 multi-agent coordinator
├── smart_orchestrator.py       # v3 router + dual-path
├── main_v3.py                  # Entry point
├── agents/
│   ├── planner.py              # Sub-question decomposition
│   ├── researcher.py           # Per-question research with structured output
│   ├── synthesizer.py          # Cited report generation
│   └── router.py               # 3-way routing (simple/unanswerable/complex)
├── tools/
│   ├── web_search.py           # Tavily + dedup cache
│   └── web_fetch.py            # URL fetcher with smart truncation
├── eval/
│   ├── benchmark.py            # 5-query benchmark
│   ├── judge.py                # LLM-as-judge (4 dimensions)
│   ├── runner.py               # v1 vs v2 evaluation
│   └── runner_v3.py            # 3-way evaluation
└── docs/
    ├── PROJECT_HISTORY.md      # Full evolution + design decisions
    └── BUG_FIX_STORY.md        # Compression timing bug deep-dive
```

## Known Limitations & Roadmap

Honest accounting of what this project does NOT do:

### Implemented

- [x] Multi-agent architecture (v2)
- [x] Smart routing (v3)
- [x] Context compression with two-layer defense (v3.1-v3.2)
- [x] Search deduplication (v3.3)
- [x] LLM-as-judge evaluation framework
- [x] 5-query benchmark covering 5 query types
- [x] Parallel sub-agent execution (ThreadPoolExecutor)

### Roadmap (acknowledged but not done)

- [ ] **Permission system / tool whitelisting** — currently all tools are open
- [ ] **Task persistence / checkpointing** — long tasks can't resume after crash
- [ ] **Citation grounding (post-hoc URL verification)** — currently relies on LLM honesty
- [ ] **Multi-source retrieval** (arxiv, GitHub) — currently web only
- [ ] **Reflection / Critic loop** — Day 4 chose Router over Reflection based on benchmark data
- [ ] **Failure recovery beyond simple retry** — no exponential backoff, no fallback chains
- [ ] **Streaming output** — users wait for full completion
- [ ] **Cost-effectiveness analysis** — v2 quality +2% but cost +128%; routing helps but unanalyzed

## Contributing

This is a learning project. PRs welcome but not the main goal — the goal is the journey documented in `docs/`.

## License

MIT
