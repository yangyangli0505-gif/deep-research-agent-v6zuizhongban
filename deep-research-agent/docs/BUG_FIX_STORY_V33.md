# v3.2 → v3.3: Search Dedup with Cache

> 这份文档继续追踪 production-grade bug 的修复过程。
> v3.2 修了 timing bug，v3.3 修暴露的更深问题：search loop dedup。

---

## 1. v3.2 暴露的新问题

v3.2 修复 timing bug 后，触发点从"100%+ 多次"降到"主要 70-90%"。
但跑同一个 8K window 测试，**结果还是 max_iterations 失败**：

```
Compressions triggered: 7
Iterations: 8
Error: Max iterations (8) reached
```

7 次压缩都没救回来。

仔细看日志：
```
Iteration 1: search "GPT-5 release date capabilities 2025"
Iteration 4: search "GPT-5 OpenAI August 2025 features"
Iteration 7: search "GPT-5 release date features 2025"     ← 又搜 GPT-5
Iteration 8: search "GPT-5 release date capabilities 2025" ← 再搜 GPT-5
```

**Agent 反复搜同样关键词 4-5 次。** 每次拿一样的结果，但又 push 一次 token 进 messages，触发更多压缩。

---

## 2. 根因分析

链条是这样：

```
Token spike (web_fetch 8000 字符)
   ↓ 触发
Compression (压缩中间历史)
   ↓ 副作用
Agent 看不到自己之前搜过什么
   ↓ 所以
Agent 用相同关键词重新搜
   ↓ 拿一样的结果，又 push token
Token spike (再次)
   ↓ ...死循环
Max iterations
```

**关键洞察**：压缩本身没错，但压缩的"副作用"（让 agent 失忆）需要补偿机制。

---

## 3. 修复策略：Search-level Dedup

不在 messages 层面记忆（那是压缩管的事），在 **tool layer** 维护"搜索历史"：

```python
# 普通的 search
result = web_search("GPT-5 release date")  # 真调 API

# 重复的 search（即使 agent 失忆了）
result = web_search("Release date of GPT-5")  # cache 命中，返回 cached + warning
# warning: "你已搜过此 query 2 次。请尝试不同角度..."
```

Cache 在 client 层（不在 messages 里），所以：
- 不受 compression 影响（compression 不会清 cache）
- 即使 agent "忘了"也能拦下

---

## 4. 三个非平凡的设计决策

### 决策 1：Normalize 算法

**为什么不用 embedding 相似度？**
- 多一次 API 调用，慢且贵
- 阈值难调（0.85? 0.90?）
- normalize 简单可解释

**Normalize 规则**：
```
小写 → 去标点 → 拆词 → 去停用词 → 排序
```

例：
- "GPT-5 release date" → "date gpt5 release" 
- "Release date of GPT-5" → "date gpt5 release" ✓ 算重复
- "GPT-5 release date 2025" → "2025 date gpt5 release" ✗ 不算重复

**面试讲点**：能说出"为什么不用 embedding"和"normalize 规则各步的目的"，这是 senior engineer 才会想的细节。

### 决策 2：Soft warning 不是 hard reject

```python
# Hard reject
return {"error": "Already searched"}  # ← agent 卡死

# Soft warning（v3.3 选这个）
return {
    "results": cached_results,         # 返回上次的结果
    "warning": "You searched this 3 times. Try different angle..."
}
```

**为什么 soft 更好**：
- agent 可能没有好的替代关键词，hard reject 会卡死
- 让 agent 自己看到"哦我搜过了"，根据上下文决定怎么办
- 这是"don't fight the LLM, give it info" 原则

### 决策 3：Cache 层级

**选项**：
- Module-level（全局共享）—— 多 agent 共享 cache
- Instance-level（每个 agent 独立）—— agent 间隔离

**我选 module-level**，理由：
- 简化 demo 代码（不用传 cache 实例进每个 agent）
- 多 ResearcherAgent 并行时，如果两个研究员查同一个公共信息源（比如"什么是 LLM"），共享 cache 能节省 token
- 缺点：有跨 run 污染风险，所以提供 `reset_search_cache()` 让调用方手动清

---

## 5. 这是与 Compression 的"互补"不是"重叠"

很多人会问"既然有压缩了为啥还要 dedup"——这是误解。

```
┌─────────────────────────────────────┐
│ Compression: 管 messages 大小       │
│ - 视野：messages 数组               │
│ - 副作用：agent 失忆                │
│ - 目标：不撞 context window         │
└─────────────────────────────────────┘
              ⬇ 副作用
┌─────────────────────────────────────┐
│ Dedup: 管搜索历史                   │
│ - 视野：tool layer 的 cache         │
│ - 不被 compression 影响             │
│ - 目标：补偿 agent 失忆，防重复劳动 │
└─────────────────────────────────────┘
```

**两者结合后**：
- agent 可以放心被压缩（不丢任务方向）
- agent 失忆后想重搜也搜不动（dedup 拦下）
- 两层防御，互补

---

## 6. v3.3 的 limitations（README 主动说）

1. **Module-level cache 跨 run 污染**：必须手动 `reset_search_cache()`，容易忘
2. **Normalize 不是完美 dedup**：
   - "GPT-5 release" vs "Release of GPT-5 model" 算不同（有"model"这词）
   - 真要严谨需 embedding 或语义模型
3. **没有时间窗口**：长任务里"几小时前搜过"和"刚刚搜过"被同等对待
4. **不防 web_fetch 重复**：理论上同一 URL 也应该 dedup，但单次 fetch 通常意义不同时间点（动态内容），暂不做

---

## 7. 面试讲故事模板

### 30 秒版

> "v3.2 修了压缩 timing bug 后还是 max_iter 失败，看日志发现 agent 反复搜同样关键词。
> 根因：压缩让 agent 失忆，重复搜索造成死循环。
> 修复：在 tool layer 加 search dedup with cache，重复 query 直接返回缓存 + 警告，
> agent 看到 warning 就知道要换角度。这与 compression 互补：compression 管 messages 大小，
> dedup 管搜索历史，dedup 在 client 层不受 compression 影响。"

### 2 分钟版

> "我做 context compression 后跑长 query 测试，遇到一个意外现象：压缩做得好好的，
> 但 agent 还是 max iterations 失败。看日志发现 agent 反复搜 'GPT-5 release date' 4-5 次。
> 
> 起初我以为是 LLM 笨，但仔细想：这就是 compression 的副作用——压缩中间历史时，
> agent 看不到自己之前搜过什么了，于是又搜一遍。这是教程里 ReAct loop 不会涉及的问题，
> 因为教程里的 query 都很简单不需要压缩。
> 
> 修复方案：在 tool layer 加 search dedup with cache。
> - normalize query（小写 + 去标点 + 排序词），不用 embedding 因为 demo 项目够用
> - 重复 query 返回 cached results + 强警告，soft warning 而不是 hard reject
> - cache 在 module level，不受 compression 影响
> 
> 这是 dedup 与 compression 的互补设计：compression 管 messages 大小（视野是数组），
> dedup 管搜索历史（视野是 client cache）。两层防御让 agent 即使被压缩失忆也不会陷入死循环。
> 
> 这个 bug 让我意识到：production-grade agent 不是单一机制能搞定的，是多层防御的组合。
> 这是 demo 教程不会教，必须实测才能学到的工程经验。"

---

## 8. 这次修复的简历价值

```
· 多层防御架构（v3.3）：
  - 实测发现 compression 副作用导致 agent 失忆 → 重复搜索死循环
  - 在 tool layer 加 search dedup with normalize-based cache
  - 两层防御互补：compression 管 messages 大小，dedup 管搜索历史
  - 单元测试 5 case 全过，集成测试在 8K 窗口下 dedup 拦下 N 次重复搜索
```
