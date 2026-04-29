# V2 代码导读 - 多 Agent 协作架构

> 这份文档是给你自己理解 v2 用的。**面试官问 v2 任何问题，你应该都能从这里找到答案。**

## 0. v2 vs v1：这次到底改了什么？

| 维度 | v1 | v2 |
|---|---|---|
| 架构 | 单 agent + ReAct loop | 三层 agent（Planner / Researcher×N / Synthesizer） |
| 执行 | 串行 | Researcher 并行 |
| 上下文 | 单个 messages 数组 | 每个 sub-agent 独立上下文 |
| 输出 | 自由文本 | 结构化 finding（用 tool_use 约束） |
| 评估 | 无 | 自动收集耗时、token、阶段指标 |

**面试一句话总结**：
> "v1 是把所有事情塞进一个 ReAct loop，v2 把它拆成 plan-research-synthesize 三个阶段，研究阶段并行执行多个独立 agent。这种架构借鉴了 OpenAI Deep Research 和 Anthropic 在 Claude Code 里的 sub-agent 设计思路。"

## 1. 三个核心设计点（面试必考）

### 设计点 1：为什么要 sub-agent？主 agent 多调几次工具不行吗？

**答案模板**：
> "可以做，但有 3 个问题。
> 第一是 context 污染：所有搜索结果堆在一个 messages 数组里，到第 5 轮模型已经在几十 K tokens 历史里找重点，注意力分散；
> 第二是无法并行：单 agent 只能串行调用工具，本来可以同时搜的东西被强制排队；
> 第三是职责混乱：同一个 LLM 既要规划又要研究又要总结，每个角色都做不到最好。
> Sub-agent 架构通过上下文隔离 + 任务分工 + 并行执行解决这三个问题。"

**代码证据**：
- 上下文隔离：`orchestrator.py` 的 `_run_single_researcher` 每次都 new 一个 ResearcherAgent，messages 各自独立
- 并行：`_run_researchers` 用 ThreadPoolExecutor
- 任务分工：三个 agent 三个不同的 system prompt（`planner.py` / `researcher.py` / `synthesizer.py`）

### 设计点 2：怎么强制 LLM 输出 JSON？为什么不用正则或 prompt 里写"请输出 JSON"？

**答案模板**：
> "用 tool_use 约束输出。我在 Planner 里定义了一个 submit_plan 工具，schema 写死了 main_question + sub_questions 字段，并在 system prompt 里强调 'You MUST output your plan by calling the submit_plan tool'。模型必须按 schema 调用这个工具，等于强制结构化输出。
> 比 'prompt 里求 LLM 输出 JSON 然后正则解析' 可靠 10 倍，因为后者经常会有多余的 markdown 围栏、解释文本、JSON 不闭合等问题。
> 这个技巧 Anthropic 文档里叫 'structured output via tool use'，是 Claude 上的最佳实践。"

**代码证据**：
- `planner.py` 的 `SUBMIT_PLAN_TOOL` 字典
- `researcher.py` 的 `SUBMIT_FINDING_TOOL` 字典
- 它们的 handler 都是 `lambda **kwargs: kwargs`——因为我们不真的"执行"工具，只是借用 schema 约束

### 设计点 3：为什么用线程池而不是 asyncio？

**答案模板**：
> "这是工程权衡。Anthropic 的同步 SDK 配合线程池足够用，因为 web_search 和 LLM 调用都是 IO bound 的，线程切换没有性能问题。
> 用 asyncio 的话要换 AsyncAnthropic 客户端，整个 BaseAgent 要改成 async/await，包括所有工具函数。改造工作量大，但收益小（线程池在这个并发量下没瓶颈）。
> 如果未来要扩展到几十上百个 researcher 同时跑，再考虑 asyncio。这是 YAGNI 原则——You Aren't Gonna Need It。"

**面试加分**：能讲出 YAGNI、能讲出"工程权衡"四个字，比纯讲技术加分。

## 2. 你必须自己跑通的几件事

### 跑通基础流程
```powershell
python main_v2.py
```
默认问题是 LightGBM vs XGBoost。预期看到三阶段日志：
```
PHASE 1: PLANNING
[Planner] START: ...
[Planner] DONE in N iterations

PHASE 2: RESEARCHING (parallel=True)
[Researcher-q1] START: ...
[Researcher-q2] START: ...
[Researcher-q3] START: ...
（多个 researcher 日志会交错出现，这就是并行的证据！）

PHASE 3: SYNTHESIZING
[Synthesizer] DONE
```

### 对比串行 vs 并行
```powershell
python main_v2.py --serial "Compare LightGBM and XGBoost for time-series anomaly detection"
python main_v2.py "Compare LightGBM and XGBoost for time-series anomaly detection"
```
比较 `last_run.json` 里的 `metrics.phases.researching.duration_s`。
**预期：并行版本耗时大约是串行的 1/N（N 是 researcher 数量）。**

这个数字就是你简历上那行"并行架构相比串行耗时降低 X%"的来源。

### 测试 5 个 query
和 v1 一样的 5 个 query 都跑一遍，记录到 DEVLOG：
```python
TEST_QUERIES = [
    "Who won the 2024 Turing Award?",  # 简单题：Planner 应该只产出 1 个子问题
    "Compare LightGBM and XGBoost for time-series anomaly detection",  # 对比题
    "What are the major LLM releases in 2026 so far?",  # 时效题
    "Explain how Anthropic's Claude Code handles context window compression",  # 深度题
    "What is the inventory count of warehouse #237 of Acme Corp?",  # 边界题
]
```

**特别观察**：
- 简单题（Q1）Planner 是否真的只产出 1 个子问题？如果产出多个 → 你的 Planner system prompt 需要优化
- 边界题（Q5）每个 Researcher 是否都返回 confidence=low + summary="Insufficient information"？

## 3. v2 的已知 limitations（面试主动说，体现你有认知）

1. **没有 Reflection/Critic**：Synthesizer 输出后没有质量校验，可能漏检测到 finding 之间的冲突。Day 3 的"亮点能力"会加上。
2. **没有缓存**：同一个 query 跑两次重新搜两次，浪费 token。生产环境应该加 LRU cache。
3. **Planner 单点失败**：如果 Planner 出错，整个流程崩溃。可以加 fallback：失败时把原始问题当作单个 sub-question 直接给 Researcher。
4. **Researcher 之间无法协作**：如果 Q1 的研究发现需要重新分解，没法回到 Planner。这是单向流的代价。要做循环需要更复杂的架构（比如 LangGraph）。

**面试加分**：能列出 limitations 并说出"如果我做下一版会怎么改"，分数比"我的项目完美"高一档。

## 4. 5 个面试可能问的"为什么"（v2 版）

### Q1: 你的 Planner 为什么不能调用 web_search？

> "职责分离原则。如果 Planner 也能搜，它会陷入'我先搜一下再规划'的循环，导致：(1) 计划出来时已经消耗了大量 token；(2) 搜索结果会污染 Planner 的上下文，让它倾向于按搜索结果而不是问题本质来分解任务。
> 所以我刻意限制 Planner 的工具集只有 submit_plan，强制它只能基于问题本身做分解。"

### Q2: 你的 Researcher 之间真的"完全隔离"吗？

> "Messages 数组层面是完全隔离的——每个 Researcher 是独立的 BaseAgent 实例，有自己的 messages list。但它们通过共享同一个 web_search API 间接共享了'外部世界'。
> 这种隔离是有意的：我们不想 Researcher A 发现的内容污染 Researcher B 的判断。但实际上有个例外——如果两个 Researcher 用了同一个搜索关键词，会拿到一样的结果，浪费 token。这是后续可以优化的点（加跨 researcher 的 cache）。"

### Q3: 如果 Planner 输出了 10 个子问题怎么办？

> "我在 schema 里设了 maxItems=5。但如果模型不听话，绕过了 schema，我会在 orchestrator 里再加一层兜底——比如截断到前 5 个，或者抛 ValidationError 让用户重新提问。
> 这是 Defensive Programming，因为 LLM 输出永远有可能违反约束。"

### Q4: 单个 Researcher 失败了，整个研究是不是就废了？

> "不会。看 orchestrator.py 的 `_run_single_researcher`——任何异常都会被 catch，转成 confidence=low 的 finding 传给 Synthesizer。Synthesizer 在 prompt 里也被告知'如果某个 finding 缺失或质量低，要在报告里明确说明'。
> 这种 'graceful degradation' 是生产级 agent 必须的。"

### Q5: 你怎么验证 v2 比 v1 真的更好？

> "我跑了 5 个测试 query 的对比实验，记录在 DEVLOG 里。指标包括：
> - 答案完整度：人工打分 / LLM-as-judge
> - 引用准确率：随机抽 finding 里的 source URL 验证
> - 平均耗时：v2 并行后比 v1 串行快了大约 X%
> - Token 成本：v2 因为有 3 个 agent 总 token 比 v1 高 Y%，但答案质量提升 Z%
> 这是 Day 3 评估阶段会做的核心工作。"

## 5. 完成 v2 的标准

- [ ] 跑通 main_v2.py，看到 PHASE 1/2/3 三阶段日志
- [ ] 串行 vs 并行各跑一次，对比耗时
- [ ] 5 个测试 query 都跑过，记录到 DEVLOG
- [ ] 能用自己的话回答上面 5 个"为什么"
- [ ] 代码 push，commit message 类似 "v2: multi-agent architecture (planner-researcher-synthesizer)"
- [ ] DEVLOG Day 2 写一条总结

## 6. 下一批预告（Day 3）

- 评估体系：搭建一个 mini benchmark，量化对比 v1 vs v2
- 亮点能力：从 Reflection / Dynamic Tool Selection / HITL 三选一加上
- 准备最终报告（README + 架构图 + 演示视频脚本）

**先把 v2 跑稳。** 跑通且能讲，再说 Day 3。
