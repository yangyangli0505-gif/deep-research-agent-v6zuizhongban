[English](README.md) | [中文](README.zh.md)
# Deep Research Agent

> 从零实现的多 agent 研究系统，纯 Python，可嵌入。
> Embeddable agent infrastructure，不是 ChatGPT 替代品。

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

## 这是什么

一个研究型 agent：接收复杂问题，拆成若干子问题并行研究，最后综合输出带引用的报告。

**为什么不直接用 ChatGPT？** 这是 **infrastructure，不是消费品**：

- **可嵌入**：可以集成到任何 Python 系统（企业知识库、客服后台、数据流水线）
- **可观测**：每个 sub-agent 的 token 消耗、迭代次数、失败 case 都有 metrics
- **可定制**：换 LLM、换搜索引擎、换路由策略，改单文件即可
- **数据可控**：数据流在你自己的基础设施上（支持 base_url 切到自托管 LLM）

把它理解成"造砖的工具"，不是"已经盖好的房子"。

## 架构图

```mermaid
flowchart TD
    Q[用户问题] --> R[QueryRouterAgent<br/>~2s LLM 决策]
    R -->|simple_factual| V1[单 agent 路径<br/>v1]
    R -->|unanswerable| V1
    R -->|complex_research| P[PlannerAgent<br/>JSON 子问题]
    P --> S1[ResearcherAgent #1]
    P --> S2[ResearcherAgent #2]
    P --> S3[ResearcherAgent #N]
    S1 --> Sy[SynthesizerAgent<br/>带引用报告]
    S2 --> Sy
    S3 --> Sy
    V1 --> O[最终报告]
    Sy --> O

    style R fill:#fff4e6
    style P fill:#e6f3ff
    style Sy fill:#e6ffe6
    style V1 fill:#ffe6e6
```

**横切关注点**（在 `BaseAgent` harness 层实现）：

- **Context Compression**：two-layer defense（pre-call + post-tool）。messages 接近 70% context window 时自动摘要压缩
- **Search Deduplication**：tool 层 cache 防止重复搜索，基于 normalize 匹配

## 快速开始

```bash
# 克隆 + 安装
git clone https://github.com/<你的用户名>/deep-research-agent.git
cd deep-research-agent
python -m venv .venv
.venv\Scripts\activate  # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt

# 配置
copy .env.example .env
# 编辑 .env: 填入 ANTHROPIC_API_KEY、TAVILY_API_KEY、ANTHROPIC_MODEL

# 运行
python main_v3.py "对比 LightGBM 和 XGBoost 在时序异常检测上的差异"
```

## 设计决策（为什么这么写）

### 1. 不用 LangChain

直接基于 Anthropic SDK。原因：

- LLM 原生支持 tool_use 后，LangChain 的 Agent 抽象已经显得冗余
- 黑盒太多，调试困难
- 从零实现 ReAct loop（~150 行）让每个状态转移都可控

### 2. 用 tool_use 强制结构化输出

`Planner` 和 `Researcher` 都用 forced tool_use 约束输出 schema（`submit_plan`、`submit_finding`）。比"让 LLM 输出 JSON 然后正则解析"可靠 10 倍——这是 Claude 官方文档的最佳实践。

### 3. Two-layer compression defense

ReAct 教程教你在每轮 loop 开头检查 token 用量。**实战这是不够的**：单次 `web_fetch` 拿 8000 字符可以一下子把 messages 推高 25%，但下一次 pre-call 检查发生在 token 暴涨之后。解决方案：在 `tool_result` 入 messages 之后**立刻**再检查一次（post-tool 层）。

这个 bug 是测出来的，不是看文档看出来的。详见 [BUG_FIX_STORY.md](docs/BUG_FIX_STORY.md)。

### 4. Tool description as behavior modifier

Search dedup 在 tool 层实现。意外发现：实测 dedup 缓存**从未命中**——但 agent 行为显著改善。原因：tool description 里写了"this tool has built-in dedup, repeated queries return cached results"，**LLM 看到就主动避免重复了**。

**Tool description 不只是 API 文档，还是 behavior modifier**。这个发现来自做对照实验，教程里没有。

## Benchmark 结果

5 题 benchmark 覆盖 5 类 query 类型，LLM-as-judge 4 维度评分（completeness / citation / depth / clarity），每题 0-40 分。

### v1（单 agent）vs v2（多 agent）

| Query | 类型 | v1 | v2 | 谁赢 |
|---|---|---|---|---|
| Q1 | factual | **38** | 31 | v1 |
| Q2 | comparative | 29 | **34** | v2（+17%）|
| Q3 | temporal | 23 | **33** | v2（+43%）|
| Q4 | deep technical | 34 | **35** | v2 |
| Q5 | edge（无解题） | **39** | 33 | v1 |
| **平均** | - | **32.6** | **33.2** | +1.8% |

**关键洞察**：多 agent 不是全面更好。在 comparative / temporal / deep 题型上胜出，但简单事实题和边界题反而被 over-engineer。这驱动了 v3 的 router 设计。

### 延迟：并行 vs 串行

同一个复杂 query（Q3 "LLM 2025-2026 综述"）：

| 模式 | 端到端 | 研究阶段 |
|---|---|---|
| 串行 | 198.0s | 157.8s |
| 并行（3 sub-agent）| 93.1s | 58.1s |
| **降低** | **-53%** | **-63%** |

研究阶段加速约 2.7x（3 个 sub-agent 并行，理论上限 3x，损失在 API rate limit + 序列化开销）。

### 压缩鲁棒性（8K 窗口压力测试）

故意用小 context（8K window）跑复杂多源 query 触发压缩：

| 版本 | 迭代数 | 压缩次数 | 结果 |
|---|---|---|---|
| v3.1 | 8 | 4（3 次在 >100% 触发）| max_iter 失败（timing bug）|
| v3.2 | 8 | 7（主要在 84-99%）| max_iter 失败（search 死循环）|
| **v3.3** | **7** | **1** | **成功** ✅ |

v3.3 的压缩次数比 v3.2 减少 86%，**且 dedup 缓存命中次数为 0** —— 见上文设计决策 #4。

## 演化时间线

```mermaid
gantt
    title 项目演化（5 次架构迭代，3 个 production bug 修复）
    dateFormat  YYYY-MM-DD
    section 架构层
    v1 单 agent + ReAct loop          :v1, 2026-04-25, 1d
    v2 多 agent (Planner-Researcher-Synthesizer) :v2, after v1, 1d
    v3 Smart Router                   :v3, after v2, 1d
    section Harness 层
    v3.1 Context Compression          :v31, after v3, 1d
    v3.2 Two-Layer Defense (timing 修复):v32, after v31, 1d
    v3.3 Search Dedup (死循环修复)    :v33, after v32, 1d
```

每个版本都有 benchmark 数据和 debug 故事。详见 [PROJECT_HISTORY.md](docs/PROJECT_HISTORY.md)。

## 项目结构

```
deep-research-agent/
├── agent.py                    # BaseAgent（含 compression 的 harness）
├── token_counter.py            # Token 估算
├── compression.py              # Recency+Saliency 压缩
├── orchestrator.py             # v2 多 agent 协调器
├── smart_orchestrator.py       # v3 router + 双路径
├── main_v3.py                  # 入口
├── agents/
│   ├── planner.py              # 子问题拆解
│   ├── researcher.py           # 单子问题研究 + 结构化输出
│   ├── synthesizer.py          # 带引用报告生成
│   └── router.py               # 3-way 路由（simple/unanswerable/complex）
├── tools/
│   ├── web_search.py           # Tavily + dedup cache
│   └── web_fetch.py            # URL 抓取 + 智能截断
├── eval/
│   ├── benchmark.py            # 5 题 benchmark
│   ├── judge.py                # LLM-as-judge（4 维度）
│   ├── runner.py               # v1 vs v2 评估
│   └── runner_v3.py            # 3-way 评估
└── docs/
    ├── PROJECT_HISTORY.md      # 完整演化 + 设计决策
    └── BUG_FIX_STORY.md        # Compression timing bug 深度复盘
```

## 已知 limitation 和 roadmap

诚实记录这个项目**没做**的部分：

### 已实现

- [x] 多 agent 架构（v2）
- [x] Smart routing（v3）
- [x] Context compression with two-layer defense（v3.1-v3.2）
- [x] Search deduplication（v3.3）
- [x] LLM-as-judge 评估框架
- [x] 5 题 benchmark 覆盖 5 类 query
- [x] 并行 sub-agent 执行（ThreadPoolExecutor）

### Roadmap（认了但还没做）

- [ ] **权限系统 / 工具白名单** — 当前所有 tool 都开放
- [ ] **任务持久化 / checkpointing** — 长任务崩溃后无法恢复
- [ ] **Citation grounding（post-hoc URL 验证）** — 当前依赖 LLM 自觉
- [ ] **多源检索**（arxiv、GitHub）— 当前只走 web search
- [ ] **Reflection / Critic 循环** — Day 4 基于 benchmark 数据选了 Router 而不是 Reflection
- [ ] **失败恢复**（指数退避、fallback chain）— 当前只有简单 retry
- [ ] **流式输出** — 用户要等到全部完成才看到结果
- [ ] **成本效益分析** — v2 质量 +2% 但成本 +128%；router 缓解了但还没系统量化

## 贡献

这是个学习项目。欢迎 PR，但不是主要目标——核心价值在 `docs/` 里记录的踩坑过程。

## License

MIT
