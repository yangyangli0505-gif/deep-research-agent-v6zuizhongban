# Day 4 代码导读 - Query Router

## 0. Day 4 解决了什么问题

Day 3 的 benchmark 发现 v2 在简单题/边界题上反而被 v1 打败：

| Query | v1 | v2 | 谁赢 |
|---|---|---|---|
| Q1 简单 | **38** | 31 | v1 |
| Q5 边界 | **39** | 33 | v1 |
| Q2/Q3 复杂 | 23-29 | **33-34** | v2 |

**Day 4 的目的**：让系统**自己判断** query 复杂度，简单题走 v1（省 token + 质量更高），复杂题走 v2（保持优势）。

---

## 1. 这是 Day 4 在简历上能写的核心 bullet

```
v3 智能路由架构：基于 Day 3 benchmark 发现的 over-engineering 问题，
设计 LLM-based Query Router 自动分流简单/复杂 query：

· 路由逻辑：~1500 token 轻量 LLM 调用判断 query 类型，
  分流到 simple_factual / unanswerable / complex_research 三种路径
· 评估结果（待你跑出真实数据后填）：
  - 平均质量 v2 33.2 → v3 X.X
  - 平均成本 v2 14万 token → v3 X万 token (降低 X%)
  - Q1 简单题 31 → 38（路由到 v1）
  - Q5 边界题 33 → 39（路由到 v1）
· 失败兜底：Router 失败时保守降级到 v2，避免漏 case
```

**这个 bullet 的杀手锏**：体现了**数据驱动的工程优化思维** —— "我看 benchmark 数据 → 发现问题 → 设计针对性方案 → 验证效果"。这是大厂核心岗最看重的能力之一。

---

## 2. 三个面试问点（每个都准备好答案）

### Q1: 为什么 Router 用 LLM 而不是规则匹配？

**答案模板**：
> "我考虑过两种方案。规则匹配（关键词、长度、问号数量）开发快但脆弱——比如 'What's 2+2' 和 'What's the gradient of softmax' 都是问号开头但复杂度天差地别。LLM 能理解语义复杂度，~2 秒一次决策，按 opus 算 0.01 美金，相对节省的下游成本（简单题省 60%+ token）完全值得。
> 
> 真要做产品，我会做混合策略：先用规则筛掉明显简单的（"who is X" 这种），剩下用 LLM 判断。但 demo 项目用 LLM 一刀切已经够了。"

### Q2: Router 误判怎么办？

**答案模板**：
> "Router 有两种误判方向：
> 
> (a) **复杂题判成简单题**：质量翻车，这是必须避免的。我的兜底是默认走 v2 —— 凡是不能 high confidence 判定为 simple/unanswerable 的，都走复杂路径。宁可贵 60%，不要质量翻车。
> 
> (b) **简单题判成复杂题**：浪费 token，但不影响质量。这种误判可接受。
> 
> 这就是 'fail safe' 设计原则：失败时偏向保守而不是激进。生产环境我还会加 Router 决策的日志记录，定期人工 review，发现误判模式再优化 prompt。"

### Q3: 你这个 Router 的决策准确率怎么样？

**答案模板**（跑完评估后用真实数据填）：
> "在 5 题 benchmark 上：
> - Q1 (factual) → simple_factual ✓
> - Q5 (unanswerable) → unanswerable ✓
> - Q2/Q3/Q4 → complex_research ✓
> 5/5 正确路由，但样本太小没有统计意义。
> 
> 真要严谨评估，需要 100+ 题、覆盖更多边界 case（比如 '今天天气怎么样'、'1+1 等于几'、'帮我推荐餐厅' 等），还要看 Router 的 confidence 分布——low confidence 的占多少、它们的实际正确率多少。这是产品化时必做的工作。"

---

## 3. Day 4 的 limitations（主动说，加分）

1. **Router 是 prompt-based**，不是 fine-tuned model。如果业务场景非常垂直（如医疗），prompt 可能不够，需要训一个专门的分类 model。
2. **3 类路由是写死的**。实际产品可能需要更细分（比如"数学计算题"、"代码生成题"），需要扩展。
3. **没有路由 cache**。同一个 query 跑两次会调用两次 Router，浪费 token。可以加 LRU。
4. **Router 自己也可能 hallucinate**。`confidence=high` 不代表真的对。

---

## 4. 怎么把 Day 4 文件放到项目里

```powershell
cd C:\Users\YangyangLi\Desktop\myagents

# 1. 复制 router.py 到 agents/
# Day 4 zip 解压后里面有 agents/router.py

# 2. 覆盖 agents/__init__.py（追加了 QueryRouterAgent 导出）

# 3. 复制 smart_orchestrator.py 到根目录

# 4. 复制 main_v3.py 到根目录

# 5. 复制 eval/runner_v3.py 到 eval/

# 验证目录结构：
dir
# 应该看到：smart_orchestrator.py、main_v3.py、agents/、eval/

dir agents
# 应该看到：router.py 多了一个

dir eval
# 应该看到：runner_v3.py 多了一个
```

---

## 5. 怎么跑

### Step 1：先单跑 v3 验证（5 分钟，~$0.5）

```powershell
# 默认问题 (复杂题，预期路由到 v2)
python main_v3.py

# 简单题测试 (预期路由到 v1)
python main_v3.py "Who won the 2024 Turing Award?"

# 边界题测试 (预期路由到 unanswerable -> v1)
python main_v3.py "What is the inventory count of warehouse #237 of Acme Corp?"

# 强制路由测试 (调试用)
python main_v3.py --force-v1 "Compare LightGBM and XGBoost"
python main_v3.py --force-v2 "Hello world"
```

**预期看到**：
```
PHASE 0: ROUTING
[Router] START: ...
[Router]   → route_query(...)
[Router] DONE in N iterations

→ Route: simple_factual (confidence=high)
  Reason: Single fact lookup about award winner

EXECUTING via v1 SINGLE AGENT
[V3-V1path] ...
```

### Step 2：跑 v3 在 5 题 benchmark 上的评估（~$5-10）

```powershell
# 只跑 v3 + 评分（最常见用法，用 Day 3 的 v1/v2 数据做对比）
python -m eval.runner_v3 --only v3
```

或者更彻底地三方对比：

```powershell
# 三方对比：v1 vs v2 vs v3 全跑（约 $15-20）
python -m eval.runner_v3
```

### Step 3：分析输出，记到 DEVLOG

跑完后看 `eval/results/eval_v3_*.json`。重点看：

1. **5 题路由是否符合预期**：Q1/Q5 → 走 v1，Q2/Q3/Q4 → 走 v2
2. **v3 平均 score 是否高于 v2**：预期 33.2 → 35+
3. **v3 平均 token 是否低于 v2**：预期 14万 → 9万左右
4. **每个维度的提升**：completeness、citation、depth、clarity

**面试故事就是这些数字组成的**。

---

## 6. 完成 Day 4 的标准

- [ ] `python main_v3.py` 跑通，三种路由都能正确触发
- [ ] `python -m eval.runner_v3 --only v3` 跑通，5 题 score 出来
- [ ] 5 题路由分布符合预期：至少 4/5 正确
- [ ] DEVLOG 记真实数据 + 路由分布
- [ ] git commit + push（commit message: "Day 4: Smart Router + 3-way evaluation"）

---

## 7. Day 5 预告

最后一天：
- 写 README + 架构图（Mermaid 三层架构图 + 决策流程图）
- 简历改写（基于 Day 3+4 真实数据）
- 一篇技术博客起草（《从 v1 到 v3：用 benchmark 数据驱动的 Agent 架构演进》）

**Day 5 主要是包装，不写代码。** 跑完 Day 4 数据后，简历就有真东西可写了。
