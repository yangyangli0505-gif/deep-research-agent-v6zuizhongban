# Deep Research Agent - 项目演化全记录

> 这份文档是项目的"内部档案"——不是给外人看的 README，是给你自己面试讲故事用的。
> 把这份文档读 3 遍，面试任何相关问题都不会卡。

---

## 项目定位（一句话）

**这是一个可嵌入的 agent infrastructure，不是 ChatGPT 网页的替代品。**

| | ChatGPT/Claude 网页 | 这个项目 |
|---|---|---|
| 形态 | 消费品 | 基础设施 |
| 受众 | 终端用户 | 工程师/系统集成者 |
| 控制 | 黑盒 | 白盒(每一步可观测) |
| 嵌入 | 不能 | 可以嵌入任何 Python 系统 |
| 数据隐私 | 数据出去了 | 数据可控(合规友好) |
| 成本 | 按用户订阅 | 按 token 计算(可优化) |

**面试一句话**:
> "ChatGPT 是产品，给终端用户用。我做的是 agent infrastructure，给工程师/企业嵌入到自己系统里。两者不冲突——OpenAI 自己也开放 Deep Research API，因为很多公司不能把数据传给 ChatGPT 网页。"

---

## Part 1: 项目演化全记录

### 阶段 0: 立项（Day 0）

**问题**：怎么转大模型应用算法岗（偏 agent 方向）？

**关键决策**：不 fork 任何开源项目，从零写。原因：
1. fork 了简历上 git log 全是别人的 commit，面试一查就穿帮
2. 真正理解 agent 必须自己写一遍 ReAct loop
3. 1500 行原创代码 > 5000 行 fork 改

### 阶段 1: v1 - 单 Agent + ReAct Loop（Day 1）

**目标**：跑通最小骨架。

**架构**：
```
用户问题 → BaseAgent (单一 LLM) → tool_use loop → 最终答案
                ↑                       ↓
                └── messages 数组 ←─── tool_result
```

**文件**：`agent.py`, `tools/web_search.py`, `tools/web_fetch.py`, `main.py`

**关键设计决策**：
- ✅ 不用 LangChain — 黑盒太多，调试困难
- ✅ 用 Anthropic 原生 tool_use — 比 ReAct 文本解析更可靠
- ✅ 工具异常不抛出，返回字符串给 LLM — 让 agent 自适应

**踩过的坑**：
- `tool_use_id` 不匹配导致 API 400 错误（调了 1 小时）
- `tool_result` 必须用 `role: "user"` + content list（直觉以为是 "tool" role）
- Windows PowerShell 脚本执行权限问题（`Set-ExecutionPolicy`）

**v1 的 limitation**：
- 简单 query 还行，复杂 query 一个 agent 又要规划又要执行，注意力分散
- 串行执行慢
- Messages 数组单一线程，token 累积快

### 阶段 2: v2 - 多 Agent 架构（Day 2）

**触发**：v1 在复杂 query 上明显拉胯，需要分工。

**架构**：
```
用户问题
    ↓
PlannerAgent          ← 拆题：1 → N 个子问题（结构化 JSON 输出）
    ↓
┌──────────┬──────────┬──────────┐
ResearcherAgent ×N    ← 并行执行，独立 messages
└──────────┴──────────┴──────────┘
    ↓
SynthesizerAgent      ← 汇总成结构化报告
    ↓
最终答案
```

**文件新增**：
- `agents/planner.py`
- `agents/researcher.py`
- `agents/synthesizer.py`
- `orchestrator.py`

**关键设计决策**：
- ✅ Researcher 之间 **messages 完全隔离** — 避免 context 污染
- ✅ Researcher 输出 **结构化 finding**（用 tool_use 强制 schema）— 比正则解析可靠
- ✅ ThreadPoolExecutor 并行 — 不用 asyncio（YAGNI 原则）
- ✅ Graceful degradation — 单 Researcher 失败不阻塞全局

**实测数据（你的真实数字）**:

```
Q3 (LLM 2025-2026 综述题，3 个 sub-questions):

端到端总耗时:
  串行模式: 198.02 秒
  并行模式:  93.10 秒
  降低: 53.0%

研究阶段（中间核心阶段）:
  串行: 157.83 秒
  并行:  58.05 秒
  降低: 63.2%
```

**简历建议**：两个粒度都写（端到端 -53%、研究阶段 -63%），避免被追问"哪个数字怎么测的"翻车。
- 串行执行：研究阶段 158s
- 并行执行：研究阶段 58s
- 耗时降低 63.2%
+ 端到端：串行 198s，并行 93s（降低 53%）
+ 研究阶段：串行 158s，并行 58s（降低 63%）
+ 简历建议两个数字都写，注明粒度

**v2 的 limitation**：
- 简单 query 也走多 agent → over-engineering
- 边界 query（无答案）多 agent 依然瞎拆题 → 反而扣分

### 阶段 3: v3 - Smart Router（Day 4）

**触发**：Day 3 跑 5 题 benchmark 暴露问题：

| Query | v1 score | v2 score | 谁赢 |
|---|---|---|---|
| Q1 simple factual (Turing Award) | **38** | 31 | v1 |
| Q5 unanswerable (warehouse #237) | **39** | 33 | v1 |
| Q2 comparative (LightGBM vs XGBoost) | 29 | **34** | v2 |
| Q3 temporal (LLM 2025-2026) | 23 | **33** | v2 |
| Q4 deep technical | 34 | **35** | v2 |
| **平均** | **32.6** | **33.2** | v2 +1.8% |

**核心洞察**：v2 不是"全面更好"，而是"在合适场景下更好"。

**架构改动**：在 Planner 之前加 Router：
```
用户问题
    ↓
QueryRouterAgent       ← 轻量 LLM 调用，~2 秒决策
    ├─ simple_factual    → 走 v1 单 agent
    ├─ unanswerable      → 走 v1 单 agent
    └─ complex_research  → 走 v2 多 agent
```

**文件新增**：`agents/router.py`, `smart_orchestrator.py`

**关键设计决策**：
- ✅ Router 用 LLM 不用规则 — 关键词匹配脆弱，"What's 2+2" 和 "What's softmax gradient" 都是问号开头但复杂度天差地别
- ✅ 失败保守降级到 v2 — 宁可贵 60%，不要质量翻车
- ✅ tool_use 强制结构化 — 输出 `{route, confidence, reasoning}`

### 阶段 4: v3.1 - Context Compression（Day 4.5）

**触发**：响应"缺 harness 完整性"的批评。Researcher 跑长 query 时单条 messages 已经 25 万 token，逼近 200K 上限。

**架构改动**：BaseAgent 加 token monitor + 自动压缩：
```
loop:
    1. _maybe_compress()  ← 每轮 LLM 调用前检查
    2. LLM 调用
    3. 执行工具
    4. tool_result 入 messages
```

**文件新增**：`token_counter.py`, `compression.py`

**关键设计决策**：
- ✅ 70% threshold — 留 30% buffer 给压缩调用本身
- ✅ Recency + Saliency 策略：保留首条 user + 最近 2 轮，中间压缩成 ~300 token 摘要
- ✅ Fail-safe：LLM 压缩失败时硬截断兜底

**第一次实测**（8K window 极限测试）发现 **bug**：
```
[Iteration ?] ⚠️  Context near limit: 7205/8000 tokens (90%)  → compressing...
[Iteration ?] ⚠️  Context near limit: 9550/8000 tokens (119%) → compressing... ← 119%！
[Iteration ?] ⚠️  Context near limit: 8206/8000 tokens (103%) → compressing...
[Iteration ?] ⚠️  Context near limit: 8169/8000 tokens (102%) → compressing...
```

预期 70% 触发，实测 100%+ 才触发。**4 次压缩 3 次过线**。

### 阶段 5: v3.2 - Two-Layer Defense（修复 timing bug）

**根因分析**：
```
loop iteration N:
    1. _maybe_compress()      ← 检查时 60%（OK）
    2. LLM 调用 → tool_use
    3. 执行 web_fetch          ← 拿 8000 字符
    4. tool_result 入 messages ← 一下子 +25%，**已经过线**
    5. (回到下一轮)

loop iteration N+1:
    1. _maybe_compress()      ← 这时才发现：已经 110% 了！
```

**核心问题**：检查 timing 跟不上 token 增长 timing。Tool result 在 LLM 调用**之后**才入 messages，而我的检查在下一轮**开头**才发生——中间错过整整一个迭代。

**修复**：在步骤 4 之后立即加一次检查（事后检查）：
```
loop:
    1. _maybe_compress(pre_call)   ← 维持
    2. LLM 调用
    3. 执行工具
    4. tool_result 入 messages
    4.5. _maybe_compress(post_tool)  ← v3.2 关键修复
    5. 回到步骤 1
```

**实测结果**（同样 8K 测试）：
- 7 次触发，6 次都是 post_tool 触发
- 触发点从 100%+ 降回 84%-99%
- ✅ 证明 v3.1 的 bug 真实存在
- ✅ 证明 two-layer 修复有效

**但暴露新问题**：8 轮跑了 7 次压缩**还是没完成任务**（max_iter）。看日志发现 agent 反复搜同样关键词。

### 阶段 6: v3.3 - Search Dedup（修复死循环）

**根因分析**：
```
Token spike (web_fetch)
   ↓
Compression (压缩中间历史)
   ↓
Agent 失忆（看不到自己搜过什么）
   ↓
重复用同一关键词搜索
   ↓
拿到一样的结果，再 push token
   ↓
Token spike 再次发生 → 死循环
```

**修复**：tool layer 加 search dedup with cache：
- normalize query（小写 + 去标点 + 排序词 + 去停用词）
- 重复 query 返回 cached 结果 + 强警告
- soft warning 不是 hard reject — 让 agent 看到"哦我搜过了"自己决定怎么办

**意外发现：威慑效应（最大亮点）**

实测 v3.3：
- iterations: 8 max → 7 ✅
- compressions: 7 → 1 (-86%)
- **dedup 拦截次数: 0**

为什么 dedup 没拦截但效果显著？

**因为 tool description 里写了 "this tool has built-in dedup, repeated queries return cached results with warning"，LLM 看到这句话就主动避免重复了**。

12 个 search query 全部不重复（即使是关于 GPT-5 的 #1 和 #11，都加了 "confirmed" 让语义不同）。

**这是个意外发现：tool description 不只是 API doc，还是 behavior modifier。Dedup 的"威慑效应"先于"拦截效应"发挥作用**。

---

## Part 2: 开源项目对比表（详细版）

### 总览：吸收了什么、缺什么

| 开源项目 | 核心亮点 | 吸收 | 未吸收 | 原因 |
|---|---|---|---|---|
| **learn-claude-code** | harness 思维 | ✅ BaseAgent 是 harness | - | 已到位 |
| | sub-agent 隔离 | ✅ 每个 Researcher 独立 messages | - | 已到位 |
| | context compression | ✅ v3.1 实现 + v3.2 修复 + v3.3 配套 | - | 已到位 |
| | worktree 任务隔离 | ❌ | 只针对编程 agent，research agent 用不上 |
| | 权限系统/工具白名单 | ⚠️ 简化版 | 没做 dangerous tool 二次确认 | research 类工具风险低 |
| | 任务持久化 | ❌ | 没做 checkpoint | research 任务一次性，不需要 |
| **Hello-Agents** | ReAct loop | ✅ 完整实现 | - | 已到位 |
| | Plan-and-Execute | ✅ Planner agent 就是 | - | 已到位 |
| | Reflection 模式 | ❌ | 没做 Critic 校验 | Day 4 用 Router 替代了 Reflection 路径 |
| | 评估框架 | ✅ Day 3 评估体系 + 5 题 benchmark + LLM-as-judge | - | 已到位 |
| | Multi-agent 协作 | ✅ Planner-Researcher-Synthesizer | - | 已到位 |
| **All-in-RAG** | 混合检索 | ❌ | research agent 用 web_search 已够 |
| | GraphRAG | ❌ | 没有结构化知识图谱场景 |
| | Agentic RAG | ✅ Researcher 就是 agentic 检索 | - | 已到位 |
| | Query rewrite | ⚠️ 通过 Planner 实现了部分（拆子题） | 没做单 query 的 paraphrase 扩展 | YAGNI |
| | Citation grounding | ⚠️ 简化版（finding 里有 source_url） | 没做 post-hoc 可达性验证 | 时间预算不够 |
| | Chunking | ❌ | web_fetch 截断算简版，没做语义切分 | 单源研究 chunking 价值低 |
| **nanobot** | 轻量哲学 | ✅ 不依赖 LangChain，纯 Python | - | 已到位 |
| | 工具注册 dict 模式 | ✅ 用 dict 不用装饰器 | - | 已到位 |
| | 心跳/cron 任务 | ❌ | research 是任务型不是长跑型 |
| | 多平台聊天接入 | ❌ | 偏离方向 — research agent 不需要 chat UI |
| | session persistence | ❌ | 不需要（每个 query 独立） |

### 关键洞察：不是亮点都要"拿来"

外部锐评说"开源项目的亮点都没吸收"——这个判断**部分对、部分错**。

**对的地方**：harness 完整性（context compression）、评估框架——这两个我都补上了。

**错的地方**：把"任意亮点都要吸收"当作目标。
- nanobot 的 cron/heartbeat 是 chatbot 需要的，research agent 用不上
- All-in-RAG 的 GraphRAG 是知识图谱场景的，web search 用不上
- learn-claude-code 的 worktree 是编程 agent 的，research agent 用不上

**我吸收了对 deep research agent 真正有价值的特性**，跳过了不相关的。这才是工程师的判断力——**不是"特性多就好"，是"匹配场景就好"**。

### 我"超越"四个开源项目的地方

这是吹牛吗？不。是真实做了它们没做的：

| 我做了，它们没做 | 体现的能力 |
|---|---|
| **基于真实 benchmark 数据驱动的 5 次架构迭代** | 数据驱动决策（不是 vibe coding） |
| **发现并修复 context compression timing bug** | 真实工程 debug 能力 |
| **发现 search dedup 的"威慑效应"** | 现象观察 + 理论提炼 |
| **完整 LLM-as-judge 4 维度评估** | 评估科学 |
| **3-way 对比实验（v1/v2/v3）** | 对照实验设计 |
| **跨 5 类 query 类型的 benchmark** | 测试覆盖广度 |

这 6 项任何一个开源项目都没全做。**它们是"产品"，我做的是"研究 + 产品"**。

---

## Part 3: 项目自我定位（投简历前必须想清楚）

### 一句话讲清"价值"

> "Deep Research Agent 不是 ChatGPT 的替代品，它是可嵌入到企业系统的 agent infrastructure。
> 我用 5 次架构迭代证明了：从 single-agent 到 multi-agent 不是单调改进，
> 关键在于根据 query 类型选择架构（v3 router）+ 处理生产级 bug（v3.1-v3.3）。
> 整个项目是数据驱动的工程演化记录，不是堆功能的 demo。"

### 三个最值钱的"故事点"

#### 故事 1：v1 → v2 → v3 的 over-engineering 发现

> "我做完多 agent 架构后，benchmark 数据显示它在简单题/边界题上反而被单 agent 打败。
> 这说明多 agent 不是银弹。我加了 LLM-based router 做架构选择，
> 让简单题走简单路径、复杂题走复杂路径。这是数据驱动的 over-engineering 修复。"

#### 故事 2：Compression timing bug 的 two-layer 修复

> "我做 context compression 时按教程在每轮 LLM 调用前检查 token，
> 但实测发现压缩触发点经常在 100%+。根因是 tool_result（web_fetch 网页内容）
> 在 LLM 调用之后才入 messages，下一轮才被检查。
> 我加了事后检查形成 two-layer defense。这是 ReAct 教程不会教的 production-grade bug。"

#### 故事 3：Dedup 的威慑效应（最有思考深度的）

> "v3.2 修了 timing bug 后发现 agent 反复搜同样关键词造成死循环。
> 我加了 search dedup with cache。意外的是实测 dedup 拦截次数是 0，
> 但任务从 max_iter 失败变成 7 轮成功。
> 分析发现 tool description 里的 dedup 说明本身改变了 LLM 行为——
> 威慑效应先于拦截效应发挥作用。这种现象只能通过对照实验观察到。"

### 投简历前自检 5 个问题

读完上面所有内容，闭着眼睛回答：

1. 为什么不直接用 ChatGPT 网页？（差异 1-3）
2. 多 agent 架构相比单 agent 提升多少？什么场景下不提升？
3. Context compression 的 timing bug 是什么？怎么修的？
4. Dedup 拦截次数是 0 但任务成功率提升 — 怎么解释？
5. 你这个项目和 OpenAI Deep Research / GPT Researcher 比有什么差异？

5 个都能流畅回答 = 可以投简历了。
