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
