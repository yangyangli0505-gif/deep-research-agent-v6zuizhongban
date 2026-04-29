# 技术博客大纲

> 一篇 3500-5000 字的深度技术博客，可发知乎/掘金/CSDN/Medium。
> **价值**：阅读量上千 → 简历加 1 行"技术博客阅读 X+"，面试印象深。
> **耗时**：起草 3-4 小时，发布前打磨 1-2 小时。

---

## 标题（三个候选，从有杀伤力到稳妥排序）

### 候选 1（最有杀伤力，适合知乎/掘金）

**《我用 5 次架构迭代和 3 个 production bug，做明白了什么是真正的 multi-agent system》**

副标题：从 ReAct loop 到 Tool description as behavior modifier

### 候选 2（中等杀伤力，适合 Medium）

**《Building a Deep Research Agent from scratch: 3 production-grade bugs you won't find in tutorials》**

### 候选 3（稳妥，适合公众号）

**《从零实现一个 Deep Research Agent：踩坑记录与设计思考》**

**推荐用候选 1**——杀伤力强，标题党但讲真东西。中文圈最受欢迎。

---

## 全文结构（五幕戏剧式）

### 第一幕：我为什么不用 LangChain（500 字）

**开头钩子**（前 3 段必须抓住读者）：

> "如果你最近也在做 agent 项目，大概率会遇到这种情况：
> 找了几个开源框架，跑了一下 demo，能用——但出问题完全不知道为什么。
> 改一行代码，整个 chain 就崩了。
> 改 prompt，模型行为变得诡异。
> 加新工具，需要 wrap 三层抽象。
> 
> 我做 Deep Research Agent 时刻意没用 LangChain。这不是 hate，是因为我想搞清楚一件事：
> **agent 内部到底是什么？**
> 
> 这篇文章讲的是我的答案。5 次架构迭代，3 个 production bug，1 个意外发现。"

**核心论点**：
- ChatGPT 是产品，agent 是 infrastructure
- 你做 agent 应该写 harness 不是堆 chain
- "harness vs intelligence"是看清 agent 的关键

**承接**：那既然要从零写，第一步是什么？

### 第二幕：v1 → v2 — 多 agent 不是银弹（800 字）

**讲什么**：
1. v1 单 agent + ReAct loop（~150 行代码可秀片段）
2. v1 在简单题上还行，复杂题翻车的真实例子
3. v2 三层架构（Planner-Researcher-Synthesizer）
4. **关键反直觉数据展示**：

```
| Query | Type | v1 | v2 | Winner |
|---|---|---|---|---|
| Q1 | factual | **38** | 31 | v1 |
| Q2 | comparative | 29 | **34** | v2 |
| ...
| 平均 | | 32.6 | 33.2 | +1.8% |
```

**核心论点**：多 agent 不是单调改进。简单题/边界题反而被 over-engineer。

**承接**：所以怎么办？

### 第三幕：v3 Smart Router — 让 LLM 自己决定走哪条路（600 字）

**讲什么**：
- Router 设计：LLM-based 不用规则的理由
- tool_use 强制结构化输出
- Fail-safe 默认走复杂路径

**核心论点**：架构的"对错"取决于 query 类型。设计 agent 是设计 system，不是设计单点。

**承接**：但有一个更深的问题——长 query 怎么不撞 context window？

### 第四幕（高潮）：Compression Timing Bug（1500 字）

**这是全文最值钱的部分，详细展开**。

#### 4.1 Naive 实现（v3.1）

放代码片段：每轮 LLM 调用前检查 token，超 70% 触发压缩。

```python
def run(self, user_input):
    self.messages = [...]
    for iteration in range(self.max_iterations):
        self._maybe_compress()  # ← 检查在这里
        response = self.client.messages.create(...)
        # ...
```

讲设计意图、threshold 选择、recency+saliency 策略。

#### 4.2 Bug 现象

放真实日志截图（你之前那张）：

```
[Iteration ?] ⚠️  Context near limit: 9550/8000 tokens (119%) → compressing...
[Iteration ?] ⚠️  Context near limit: 8206/8000 tokens (103%) → compressing...
```

**钩子**："设计是 70% 触发，实测 119% 才触发——这是怎么回事？"

#### 4.3 根因分析（最细节的部分）

画一张图：
```
Iteration N:
    1. _maybe_compress()      ← 检查时 60%（OK）
    2. LLM → tool_use
    3. 执行 web_fetch (8000字符)
    4. tool_result 入 messages ← 一下子 +25%，**已经过线**
    5. (回到下一轮)

Iteration N+1:
    1. _maybe_compress()      ← 这时才发现：已经 110% 了！
```

**核心洞察**：检查 timing 跟不上 token 增长 timing。

#### 4.4 修复：Two-layer Defense

```python
def run(self, user_input):
    for iteration in range(self.max_iterations):
        self._maybe_compress(trigger="pre_call")    # 维持
        response = self.client.messages.create(...)
        # ...
        if response.stop_reason == "tool_use":
            tool_results = [...]
            self.messages.append({"role": "user", "content": tool_results})
            self._maybe_compress(trigger="post_tool")  # ← 新增
```

**给数据**：修复后触发点从 100%+ 回归 84-99%。

#### 4.5 启示

> "教程教你 'check token before each LLM call'。
> 但教程不会告诉你：messages 可以在 iteration 内突变。
> 这种 bug 只能通过实测——而且要测有 web_fetch 的长 query 才能复现。"

### 第五幕（最高潮）：Dedup 的威慑效应（800 字）

#### 5.1 又一个新 bug

**钩子**："修了 timing bug，还是 max_iterations 失败。这次又是为什么？"

放日志：agent 反复搜同样关键词。

#### 5.2 根因：Compression 的副作用

```
Compression（压缩中间历史）
    ↓ 副作用
Agent 失忆
    ↓ 所以
重复搜索 → 死循环
```

#### 5.3 修复：Tool Layer Search Dedup

讲两件事：
- normalize 算法（小写、去标点、排序词、去停用词）
- soft warning 不是 hard reject

#### 5.4 意外发现：威慑效应

**这是全文最闪光的洞察**。

放数据对比：
```
v3.2 → v3.3:
- Iterations: 8 (max_iter fail) → 7 (success)
- Compressions: 7 → 1
- Dedup interceptions: 0 (?!)
```

**钩子**："Dedup 拦截 0 次但任务成功率提升——为什么？"

讲 tool description 是 behavior modifier 这个观察：

> "我在 tool description 里写了：'this tool has built-in dedup, repeated queries return cached results with warning'。
> 
> LLM 看到这句话就主动避免重复了。
> 
> 拦截装置没启动，但威慑效果已经发挥。
> 
> 这就像警察站岗后犯罪率下降——不是因为抓人多，是因为不敢犯。"

**核心洞察**：

> "**Tool description 不只是 API 文档，还是 behavior modifier。**
> 
> Prevention via prompt 先于 interception via code 发挥作用。
> 
> 这是 ReAct 教程里没有的——必须做对照实验才能观察到。"

### 收尾：5 次迭代后我学到的 3 件事（300 字）

1. **Multi-agent 不是单调改进**——按 query 类型选架构
2. **Production-grade bug 必须实测才能发现**——教程到此为止
3. **Tool design 既是 API design 也是 behavior design**——LLM 会读

最后一句：
> "做 agent 不是堆 chain，是设计 harness。
> 这是 ChatGPT 用户和 agent 工程师的根本差别。"

---

## 配图清单

博客需要 4-5 张图才有视觉冲击：

1. **三层架构图**（Mermaid，README 那张）
2. **Bug 时间线**（Mermaid gantt，README 那张）
3. **Compression timing bug 示意图**（手画或 Mermaid）
4. **Benchmark 数据表**（用 Markdown 表格即可）
5. **真实日志截图**（你已有的）

---

## 发布平台优先级

| 平台 | 优先级 | 原因 |
|---|---|---|
| **掘金** | ⭐⭐⭐⭐⭐ | 技术深度受欢迎，工程师多，简历可写"掘金 X 阅读" |
| **知乎** | ⭐⭐⭐⭐ | 流量大但容易被算法埋，需要 SEO 友好标题 |
| **公众号** | ⭐⭐⭐ | 需要订阅基础，新人发了没人看 |
| **CSDN** | ⭐⭐ | SEO 好但读者素质参差 |
| **Medium** | ⭐⭐⭐ | 海外岗位加分，但要英文版 |

**推荐策略**：先发掘金，3 天后同步发知乎（标题略改避免 SEO 重复）。

---

## SEO 关键词（标题/首段必须出现）

- multi-agent / 多智能体
- ReAct / agent 工程
- LLM / 大模型应用
- production bug / 生产级问题
- LangChain（虽然你不用，但 SEO 必出现）
- Claude Code / Anthropic（追热点）

---

## 投简历用法

简历加这一行：

```
· 配套技术博客《我用 5 次架构迭代和 3 个 production bug...》
  发布于掘金（X 阅读 / Y 点赞），从 harness 视角讲透 agent 系统设计。
```

**X、Y 等真实数据出来再填**。

---

## 起草时间分配建议

- 第一二幕（导入 + v1→v2）: 30 分钟
- 第三幕（v3 router）: 30 分钟
- **第四幕（compression bug）: 90 分钟**（全文最关键）
- **第五幕（dedup 威慑效应）: 60 分钟**（最闪光）
- 收尾 + 配图调整: 30 分钟

总耗时：4 小时起草 + 1-2 小时打磨 + 1 小时发布。

---

## 心理提示

写博客最大的心理障碍：**觉得"我写的没价值，别人都懂"**。

事实：你做出来的 5 次迭代 + 3 个 bug 修复，**90% 跟你年纪/经验类似的人都没做过**。你的技术博客在掘金上，会让一批正在踩同样坑的工程师感到："终于有人讲清楚了！"。

**写就对了。糙没关系，先发出来比完美但不发好 100 倍**。
