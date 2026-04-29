# 代码导读 - Day 1

> 这份文档**不是给别人看的 README**，是给你自己用来理解和复述项目用的。
> 面试官如果问起任何一个设计点，你应该能从这里找到答案。

## 0. 项目目录

```
deep-research-agent/
├── agent.py                # 核心 ReAct loop（~150 行）
├── main.py                 # 入口，跑示例
├── tools/
│   ├── __init__.py         # 工具注册表
│   ├── web_search.py       # Tavily 搜索
│   └── web_fetch.py        # URL 正文抓取
├── docs/
│   └── CODE_WALKTHROUGH.md # 你正在读的这个文件
├── requirements.txt
├── .env.example
└── .gitignore
```

## 1. Day 1 安装与运行（Windows）

```powershell
# PowerShell 里跑
cd deep-research-agent

# 创建虚拟环境
python -m venv .venv
.venv\Scripts\Activate.ps1
# 如果 PowerShell 不让运行脚本，先跑这个：
# Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser

# 装依赖
pip install -r requirements.txt

# 配置 API key
copy .env.example .env
# 用记事本打开 .env，填入你的 ANTHROPIC_API_KEY 和 TAVILY_API_KEY

# 跑默认示例
python main.py

# 或者自己提问
python main.py "对比 LightGBM 和 XGBoost 在时序数据上的表现"
```

## 2. 代码核心：5 个面试可能问的"为什么"

### Q1: 为什么不用 LangChain？

**答案模板**：
> "我刻意选择不用 LangChain。原因有三个：第一，LangChain 的 Agent 抽象在 LLM 原生支持 tool_use 之后已经显得冗余；第二，黑盒太多，出问题难以 debug，比如它的 memory 模块 bug 很多；第三，自己实现一遍 ReAct loop 让我对每个状态转移都有控制感，面试时也讲得透。如果以后项目复杂到需要复杂的 graph 编排，我会考虑 LangGraph，但这个项目还到不了那个量级。"

### Q2: 你的 Agent loop 在什么条件下结束？

看 `agent.py` 的 `run()` 方法。三种结束情况：

1. **正常结束**：`response.stop_reason == "end_turn"`，模型决定不再调工具，输出最终答案
2. **达到 max_iterations**：安全护栏，防止无限循环（默认 10 次）
3. **异常 stop_reason**：比如 `max_tokens`，说明输出被截断了，需要更大的 token budget

**面试加分回答**：
> "我特别加了 max_iterations 是因为开发时遇到过模型陷入'搜索 → 觉得不够 → 再搜索 → 还是不够'的循环。max_iterations 是兜底，更好的办法是优化 system prompt 让模型学会'够了就停'。"

### Q3: 工具异常怎么处理？

看 `agent.py` 的 `_execute_tool()` 方法。**关键设计：异常不抛出来打断 loop，而是把错误信息当作 tool_result 返回给 LLM。**

**为什么这么做？**
> "如果工具失败就抛异常打断 loop，整个 Agent 就崩了。但如果把错误返回给 LLM，LLM 可以自己决定：是换个搜索词重试？还是换个工具？还是直接告诉用户'这个信息找不到'。这就是 Agent 的自适应能力 —— 它不依赖工具永远成功，而是依赖工具能告诉它发生了什么。"

### Q4: tool_use_id 是干什么的？

每次模型发起 tool_use 调用，会带一个 id（比如 `toolu_01ABC...`）。我们执行完工具后返回 tool_result 时，必须带上**同样的** id。

**为什么需要？**
- 如果模型在一轮里调了 3 个工具（并行 tool_use），我们要返回 3 个 tool_result，每个对应哪个调用必须用 id 匹配
- 如果 id 错了，API 会报 400 错误

这是新手最常踩的坑（包括我自己写第一遍的时候），面试官如果问这个，能答出来直接证明你真的写过。

### Q5: 为什么 tool_results 是 user role？

```python
self.messages.append({"role": "user", "content": tool_results})
```

直觉上 tool_result 应该是 "tool" 或 "function" role 对吧？但 Anthropic API 的设计是用 `user` role + content 里包 `tool_result` block。

**这反映了一个底层观点**：从 LLM 的视角，工具结果是"环境给我的反馈"，本质上和"用户给我的输入"是一类东西——都是外部信息。这种统一让 API 设计更简洁。

## 3. 你必须自己跑通的"5 个测试 query"

跑通骨架后，用这 5 个 query 测试 Agent 是否正常工作。**每个 query 后记下：耗时 / 调用工具次数 / 输出质量主观打分**。

```python
# 复制到 main.py 或新建 test.py
TEST_QUERIES = [
    # 1. 简单事实题：单次搜索就够
    "Who won the 2024 Turing Award?",

    # 2. 对比题：可能多次搜索 + fetch
    "Compare LightGBM and XGBoost: which is better for time-series anomaly detection?",

    # 3. 时效题：测搜索 API 是否返回新鲜结果
    "What are the major LLM releases in 2026 so far?",

    # 4. 深度题：需要 fetch 才能拿到细节
    "Explain how Anthropic's Claude Code handles context window compression. Cite the official docs.",

    # 5. 边界题：故意问一个搜不到的东西，看 Agent 是否会诚实地说不知道
    "What is the inventory count of warehouse #237 of Acme Corp on April 27, 2026?",
]
```

**第 5 个特别重要**：测试 Agent 会不会在搜不到时硬编。如果它编了一个数字，说明 system prompt 不够强 —— 这就是你要在 Day 2 优化的地方。

## 4. 完成 Day 1 的标准

- [ ] 能跑通 `python main.py`，输出最终答案带引用
- [ ] 5 个测试 query 都跑过，每个都记录在 DEVLOG 里
- [ ] 能用自己的话回答上面 5 个"为什么"
- [ ] 代码 push 到 GitHub（public repo），第一个 commit

## 5. 已知 limitations（诚实面对，面试时主动说）

1. **没有 streaming**：用户要等到全部完成才看到结果。生产环境应该用 `messages.stream()` 让用户看到实时输出。
2. **没有 token 监控**：如果搜的内容太多，messages 可能超出 context window 然后 API 报错。Day 2/3 会加。
3. **工具调用是串行的**：即使 LLM 同时发起多个 tool_use，我们也是一个个执行。可以用 `asyncio.gather` 并行，但 Day 1 不上这个复杂度。
4. **没有 caching**：同一个 query 跑两次会重新搜两次，浪费钱。生产环境应该加 LRU cache。

**面试加分姿势**：
> "我知道这个版本的 limitations 是 ABCD，但我刻意先做最小骨架再迭代。当前版本主要验证 ReAct loop 是否正确工作，后续版本（Day 2/3）会加 streaming、token 监控、并行工具调用。这是我从 learn-claude-code 仓库里学到的：先把 harness 的最小核心做对，再往上加能力。"

## 6. 下一步（Day 2-3 预告）

Day 1 把"单 Agent 能跑"做完。
Day 2-3 要做：
- 把 `Agent` 抽成 `BaseAgent`
- 派生出 `PlannerAgent`（接受问题，输出 JSON 子任务列表）
- 派生出 `ResearcherAgent`（每个子任务一个）
- 派生出 `SynthesizerAgent`（汇总所有 finding）
- 实现 sub-agent 间的 context 隔离

**先把 Day 1 走稳**。能跑、能讲、能 commit，再说 Day 2。
