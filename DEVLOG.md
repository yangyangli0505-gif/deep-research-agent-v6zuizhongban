# 开发日志

> 每天写一条，每条不超过 5 分钟。这是后面写博客、写简历、面试讲故事的金矿。

---

## Day 1 - YYYY-MM-DD

### 做了什么
- (示例) 搭建项目骨架，实现最小 ReAct loop
- (示例) 接入 Tavily web_search 和 web_fetch 两个工具
- (示例) 跑通 5 个测试 query，记录如下：
  - Q1 (Turing Award 2024): ✅ 1 次搜索，3秒，答案准确
  - Q2 (LightGBM vs XGBoost): ✅ 3 次搜索 + 1 次 fetch，12秒
  - Q3 (LLM 2026): ⚠️ 搜索结果偏旧，可能要换关键词
  - Q4 (Claude Code context): ✅ 完整引用了官方文档
  - Q5 (warehouse #237): ✅ Agent 诚实地说找不到信息，没编

### 踩到的坑
- (示例) Windows PowerShell 跑 .venv\Scripts\Activate.ps1 提示禁止运行脚本，
  需要先 Set-ExecutionPolicy
- (示例) tool_use_id 没对应导致 API 400，调了 N 分钟

### 设计决策
- (示例) 选择不用 LangChain，因为 ____
- (示例) 工具异常返回给 LLM 而不是抛出，因为 ____

### 明天要做
- (示例) 抽 BaseAgent 类
- (示例) 写 PlannerAgent，输入 query 输出 JSON 子任务列表

---

<!-- Day 2 在这里继续 -->


## Day 3 - 2026-04-29

### Benchmark 评估完成

#### 串行 vs 并行（Q3 单题）
- 并行：93.1s（research 58.05s）
- 串行：198.02s（research 157.83s）
- 研究阶段加速：63.2%
- 总耗时降低：53.0%

#### 5 题 v1 vs v2 对比（LLM-as-judge）
| Query | Type | v1 | v2 | Δ |
|-------|------|----|----|----|
| Q1 | 事实 | 38 | 31 | -18% |
| Q2 | 对比 | 29 | 34 | +17% |
| Q3 | 时效 | 23 | 33 | +43% |
| Q4 | 深度 | 34 | 35 | +3% |
| Q5 | 边界 | 39 | 33 | -15% |
| 平均 | - | 32.6 | 33.2 | +1.8% |

成本：v1 平均 6.1 万 token，v2 平均 14 万 token (+128%)
耗时：v1 平均 53.4s，v2 平均 80.5s (+50.8%)

### 关键洞察
1. v2 不是"全面更好"，而是"在中等-困难题上更好"
2. 简单题/边界题 v1 反而更优——多 agent 架构 over-engineering
3. Q2 v1 跑 9 次迭代+16 万 token 仍输给 v2 并行架构（citation 5 vs 9）
4. → 生产环境应做 query router，按类型选架构（Day 4 计划）