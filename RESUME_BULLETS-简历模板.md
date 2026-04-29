# 简历 Bullet 模板

> 7 个核心 bullet，按"技术深度"和"可量化"两个标准筛选。
> **使用规则**：填空处用你**真实跑出来**的数据，不要编。
> 投不同岗位时挑 4-5 条用，不要全堆上去。

---

## 项目标题行（简历项目名行）

```
Deep Research Agent — 多智能体研究系统（独立开源项目）
GitHub: github.com/<your_username>/deep-research-agent | 演化时间: 2026.04
技术栈: Python 3.10+ / Anthropic SDK / Tavily / pytest
```

> ⚠️ 不要写"独立开发"——容易被理解成"没合作过"。写"独立开源项目"或"个人开源项目"。

---

## Bullet 1：架构 + 数据驱动演化（必选）

```
· 设计并实现三层多智能体研究系统（Planner-Researcher-Synthesizer），
  纯 Python 实现 ~1500 行，不依赖 LangChain/LlamaIndex。
  基于自建 5 题 benchmark 数据驱动 5 次架构迭代（v1→v3.3），
  每次改动均有 A/B 对照数据支撑。
```

**面试问点 + 答案**：
> Q: "为什么不用 LangChain？"
> A: "LangChain 的 Agent 抽象在 LLM 原生支持 tool_use 后已经显得冗余，加了不必要的中间层。我从零写让每个状态转移都可控可调试。如果项目复杂到需要复杂 graph 编排会考虑 LangGraph，但这个量级用不上。"

---

## Bullet 2：并行架构与性能数据（必选）

```
· ThreadPoolExecutor 并行 sub-agent 调度，研究阶段耗时降低 63%
  (158s → 58s)，端到端降低 53% (198s → 93s)。
  Sub-agent 间 messages 完全隔离避免 context 污染，
  graceful degradation 确保单 agent 失败不阻塞整体。
```

**填空指南**：你的真实数据已经验证：
- 端到端：198s → 93s = -53%
- 研究阶段：158s → 58s = -63%

**面试问点**：
> Q: "为什么不用 asyncio？"  
> A: "线程池在这个并发量下完全够用——3-5 个 sub-agent 并行，IO bound，没有性能瓶颈。改成 asyncio 要把整个 BaseAgent 重写成 async/await，工作量大但收益小。这是 YAGNI 原则的应用。"

---

## Bullet 3：评估体系（必选）

```
· 构建 LLM-as-judge 4 维度评估体系（completeness/citation/depth/clarity），
  自建 5 题 benchmark 覆盖 factual/comparative/temporal/deep/edge 5 类 query。
  发现关键反直觉结论：多 agent 架构在简单题（Q1: 31 vs v1 38）
  和无解题（Q5: 33 vs v1 39）上反而扣分，驱动 v3 router 设计。
```

**填空指南**：用你 Day 3 跑出来的真实数据：
- v1 平均 32.6, v2 平均 33.2 (+1.8%)
- Q1/Q5 v1 赢，Q2/Q3/Q4 v2 赢

**面试问点（金题）**：
> Q: "你的多 agent 架构有什么 limitation？"  
> A: "我做完跑 benchmark 发现 v2 平均只比 v1 高 1.8%，但成本增加 128%。深入分析发现简单题和边界题反而被多 agent over-engineer 了。这驱动了 v3——加 LLM router 按 query 类型选架构。多 agent 不是银弹，关键在合适场景用。"

**这条 bullet 的杀手锏**：体现你**懂 trade-off 不只是堆架构**——大厂核心岗最看重。

---

## Bullet 4：智能路由（核心亮点）

```
· LLM-based Query Router 实现架构智能选择，~2 秒决策开销下分流
  3 类 query（simple_factual / unanswerable / complex_research）。
  基于 Day 3 benchmark 发现的 over-engineering 问题设计，
  用 tool_use 强制结构化输出（route + confidence + reasoning），
  fail-safe 默认降级到复杂路径避免质量翻车。
```

**面试问点**：
> Q: "为什么 router 用 LLM 不用规则？"  
> A: "规则匹配脆弱——'2+2 等于几'和'softmax 梯度'都是问号开头但复杂度天差地别。LLM 能理解语义复杂度，~2 秒决策成本相对节省的下游 token 完全值得。Production-ready 系统会做 hybrid——规则筛掉明显简单的，剩下用 LLM。但 demo 项目用 LLM 一刀切够了。"

---

## Bullet 5：Context Compression + Bug 修复（高亮）

```
· 实现 harness 层 Context Compression（recency+saliency 策略，
  70% 阈值触发，~300 token 摘要）。实测发现 timing bug——
  tool_result 入 messages 后 token 突变但要等下一轮才检查。
  设计 two-layer defense（pre-call + post-tool）修复，
  压缩触发点从 100%+ 回归 70-90% 设计区间。
```

**填空指南**：你的实测数据：
- v3.1: 4 次压缩，3 次发生在 100%+
- v3.2: 7 次压缩，触发点 84-99%（仅 1 次到 111%）

**面试问点（最值钱的故事）**：
> Q: "你做 context compression 时遇到过什么问题？"  
> A: "我按 ReAct 教程标准做法在每轮 LLM 调用前检查 token，70% threshold 触发压缩。实测发现实际触发点经常在 100%+。根因是 tool_result（web_fetch 的网页内容）在 LLM 调用之后才入 messages，下一轮才被检查——中间错过整整一个迭代。修复方案是 two-layer defense：维持事前检查，新增 tool_result 入 messages 后立即检查。改 8 行代码，修复后触发点稳定在设计区间。这是 ReAct 教程不会教的 production-grade bug，必须实测才能发现。"

---

## Bullet 6：Search Dedup + 威慑效应（思考深度的体现）

```
· Tool layer 实现 query normalize-based dedup with cache，
  解决 compression 副作用导致的 search 死循环（agent 失忆 → 反复搜
  相同关键词）。意外发现：dedup 拦截次数为 0，但任务从 max_iter 失败
  变成 7 轮成功，压缩次数从 7 降到 1。
  分析得出"威慑效应"——tool description 中的 dedup 说明本身改变了
  LLM 行为，"prevention via prompt" 先于"interception via code"。
```

**填空指南**：实测数据：
- v3.2 → v3.3：iter 8 (fail) → 7 (success)
- 压缩 7 → 1 (-86%)
- 拦截 0 次但任务成功

**面试问点（独特性最强的故事）**：
> Q: "你做 dedup 后发现什么有意思的现象？"  
> A: "实测 dedup 拦截次数是 0，但任务从失败变成成功。一开始我以为 dedup 没起作用，仔细分析发现：tool description 里写了 'this tool has built-in dedup, repeated queries return cached results'，**LLM 看到这句描述就主动避免重复搜索**。这是个意外发现：tool description 不只是 API 文档，还是 behavior modifier。'威慑'先于'拦截'发挥作用。这种现象 ReAct 教程里看不到，必须做对照实验才能观察到。"

---

## Bullet 7：评估对比 + 完整工程实践（可选，根据简历空间）

```
· 完整工程实践：5 类 query benchmark + LLM-as-judge 4 维度评分 +
  3-way 对比实验（v1/v2/v3）+ 8K 极限压力测试。
  全部基于真实数据驱动决策，文档化 BUG_FIX_STORY 记录每个 production
  bug 的发现-分析-修复全过程。
```

---

## 要不要写"工业算法岗位经历"作为该项目的延伸？

**强烈建议写**——这是你的差异化护城河。Bullet 8（如果空间允许）：

```
· 项目背景：基于在岗工业算法工程师经验（管道泄漏检测系统达 12/12
  检出 + 0 误报）转型 LLM/Agent 方向，下一步将基于此 agent
  infrastructure 构建工业垂直场景的 PipelineOps Agent。
```

**这一条让你和"纯应届/纯转岗"候选人拉开差距**。

---

## 一份完整简历项目段示例（拼装版）

```
Deep Research Agent — 多智能体研究系统（独立开源项目）
GitHub: github.com/<your_username>/deep-research-agent | 2026.04
技术栈: Python 3.10+ / Anthropic SDK / Tavily / pytest

· 设计并实现三层多智能体研究系统（Planner-Researcher-Synthesizer），
  纯 Python ~1500 行，不依赖 LangChain。基于自建 5 题 benchmark
  数据驱动 5 次架构迭代（v1→v3.3），每次改动有 A/B 对照支撑。

· ThreadPoolExecutor 并行 sub-agent 调度，研究阶段耗时降低 63%
  (158s→58s)，端到端降低 53% (198s→93s)。Sub-agent messages
  完全隔离，graceful degradation 确保单 agent 失败不阻塞整体。

· LLM-as-judge 4 维度评估 + 5 题 benchmark 发现反直觉结论：
  多 agent 在简单题（31 vs 38）和边界题（33 vs 39）上 over-engineer，
  驱动 v3 LLM router 设计——按 query 复杂度智能分流 3 类路径。

· 实现 harness 层 Context Compression（recency+saliency, 70% 阈值）。
  实测发现 timing bug——tool_result 入 messages 后 token 突变但
  延迟一轮才检查，导致触发点漂移到 100%+。设计 two-layer defense
  （pre-call + post-tool）修复，触发点回归设计区间。

· Tool layer Search Dedup with cache 解决 compression 副作用引发的
  search 死循环。意外发现"威慑效应"：dedup 拦截次数 0 次但任务
  从 max_iter 失败变成 7 轮成功——tool description 中的 dedup
  说明本身改变了 LLM 行为，prevention via prompt 先于 interception。

· 项目延伸：基于在岗工业算法工程师经验（管道泄漏检测 12/12 检出 +
  0 误报）转型 LLM/Agent 方向，下一步构建工业垂直场景 Agent。
```

**字数**：约 380 字。在简历上占 1/2 页（标准三栏简历模板）。其他岗位经验留 1/2 页。

---

## 自查：投简历前打勾

- [ ] 所有数字都是真实跑出来的，不是编的
- [ ] GitHub 仓库可访问，最后 commit 不超过 1 周
- [ ] README.md 的链接有效
- [ ] 7 个 bullet 我都能讲 30 秒（不能 = 删掉这一条）
- [ ] 没写"我学习了..."这种被动语气，全用"实现/设计/发现"主动语气
- [ ] 没写虚词形容词（"高质量""卓越""强大"），只有可量化数据
