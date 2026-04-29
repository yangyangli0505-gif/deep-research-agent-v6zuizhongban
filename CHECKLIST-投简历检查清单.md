# 投简历前最终检查清单

> 投简历前**必须**全部打勾。任何一项没过就不要投。
> 投出去就是宣告"我准备好了"，每一份都是真子弹。

---

## Phase 1: 项目本身的检查（必须 100% 打勾）

### GitHub 仓库

- [ ] 仓库是 **public**（不是 private）
- [ ] 仓库名不是 "test" "demo" "agent1" 这种含糊的名字（推荐：`deep-research-agent`）
- [ ] README.md 在仓库首页显示
- [ ] README 有架构图（Mermaid 或图片）
- [ ] README 有 Quick Start，新人能 5 分钟跑起来
- [ ] README 有 Benchmark 数据表
- [ ] README 有 Limitations & Roadmap 章节（**这条很重要**）
- [ ] LICENSE 文件存在（推荐 MIT）
- [ ] requirements.txt 列出所有依赖
- [ ] .env.example 有但 .env **没有** push（敏感信息保护）
- [ ] .gitignore 正确（含 .env、.venv、__pycache__、last_run*.json）

### 代码质量

- [ ] 所有核心文件有顶部 docstring 解释设计意图
- [ ] BaseAgent 等关键类的方法有注释
- [ ] 没有硬编码的 API key（grep "sk-ant" 应该返回 0 行）
- [ ] 没有 print debug 残留（grep "TODO" "FIXME" 应该 ≤3 行且每条有理由）
- [ ] `python main_v3.py` 真的能跑（最近一次跑过不超过 1 周）

### 文档完整性

- [ ] `docs/PROJECT_HISTORY.md` 完整记录 5 次演化
- [ ] `docs/BUG_FIX_STORY.md` 详细讲 timing bug 修复过程
- [ ] `DEVLOG.md` 至少 5 条 entries 记录开发过程

### 数据真实性

- [ ] README 里所有数字都是真实跑出来的
- [ ] benchmark 结果可复现（再跑一次结果近似）
- [ ] Eval results JSON 文件保留在仓库（`eval/results/*.json`）

### Commit history

- [ ] 至少 10 个 commits 跨越 ≥3 天
- [ ] commit message 清晰（不是 "update", "fix bug" 这种含糊）
- [ ] 没有突然 push 万行代码的 commit（看起来像 fork）

**Phase 1 全过 = 项目本身可投** ✅

---

## Phase 2: 简历检查

### 项目段落

- [ ] 项目段落在简历前 1/3（不是放最后）
- [ ] 字数 350-450 之间（不超过 1/2 页）
- [ ] 7 条 bullet 选了 4-5 条（不要全堆）
- [ ] 每条 bullet 都有数字
- [ ] GitHub 链接和邮箱信息可点击

### 数据准确性

- [ ] 简历里的数字和 README 的一致
- [ ] 简历里的数字和 PROJECT_HISTORY 的一致
- [ ] 没有"约""大概""左右"等模糊词（要么有数字要么不写）

### 用词陷阱

- [ ] 没有 "学习了..." "熟悉..." 这种被动 / 含糊词
- [ ] 没有 "高质量""卓越""强大" 这种空洞形容词
- [ ] 用 "实现/设计/发现/修复" 这种主动动词

### 简历整体

- [ ] PDF 格式（不是 docx）
- [ ] 文件名是 "李洋洋_LLM算法工程师.pdf" 这种格式（不是 resume.pdf）
- [ ] 不超过 1 页（应届）或 2 页（在职）
- [ ] 字体一致，间距均匀
- [ ] 颜色不超过 2 种

**Phase 2 全过 = 简历本身可投** ✅

---

## Phase 3: 讲故事能力（口语自检）

闭着眼睛，对着镜子或空气讲 5 分钟。讲不出来的就**不要投**。

### 必须能流畅讲的 5 个核心问题

- [ ] **Q1（30 秒）**: 你这个项目和 ChatGPT 网页有什么差异？
  > 关键词：infrastructure / 可控 / 隐私 / 嵌入 / 砖 vs 房子

- [ ] **Q2（30 秒）**: 你为什么不用 LangChain？
  > 关键词：黑盒 / 调试困难 / tool_use 原生支持 / harness 视角

- [ ] **Q3（60 秒）**: 你的多 agent 架构相比单 agent 提升多少？什么场景下不提升？
  > 关键词：1.8% 平均 / Q2 +17% Q3 +43% / Q1 Q5 反而扣分 / over-engineering / 驱动 router

- [ ] **Q4（90 秒，重头戏）**: Context compression 的 timing bug 是什么？怎么修的？
  > 关键词：tool_result 入 messages / 延迟一轮检查 / 100%+ vs 70% / two-layer defense / pre-call + post-tool

- [ ] **Q5（90 秒，最闪光）**: Dedup 拦截 0 次但任务成功率提升——怎么解释？
  > 关键词：tool description 是 behavior modifier / prevention via prompt / 威慑效应 / 对照实验

### 反向验证

- [ ] 5 题都答得出来 → 投
- [ ] 1-2 题卡壳 → 回去再读 PROJECT_HISTORY，2 天后再自检
- [ ] 3+ 题卡壳 → **不要投**，先深度复习项目

**Phase 3 全过 = 你能讲出来** ✅

---

## Phase 4: 投递策略（不是技术，但同等重要）

### 投递渠道排序

1. **内推**（成功率 5-10x）— 优先找认识的人
2. **公司官网**（成功率次之）— 直接投，HR 看得到
3. **猎聘 / Boss**（成功率中等）— 适合中头公司
4. **拉勾 / 实习僧**（成功率最低）— 最后选项

### 第一波投递规模

- **目标 30-50 家**（不要 1 家投了等回音）
- 包括 5-10 家 stretch（够不上但试试）
- 包括 15-20 家 match（你的水平正合适）
- 包括 5-10 家 safe（保底但不会拒）

### 自定义简历

- [ ] 大厂核心 LLM 岗：用 bullet 4/5/6（router + 两个 bug fix）
- [ ] 中头 Agent 应用岗：用 bullet 1/2/3（架构 + 性能 + 评估）
- [ ] 工业方向：用 bullet 8（工业延伸）+ 1/2/3

### Cover letter / 自我介绍

- [ ] 准备 3 个版本（30 字 / 100 字 / 300 字）
- [ ] 每个版本都提到"独立完成 5 次架构迭代"
- [ ] 都提到"基于 benchmark 数据驱动决策"

**Phase 4 全过 = 投递策略到位** ✅

---

## Phase 5: 面试准备（投递后 3 天内必须做完）

### 项目深度问题（已在 Phase 3 自检）

### 八股文 LLM 知识

- [ ] Transformer 架构 / attention / self-attention
- [ ] 主流 LLM 训练流程（pretrain + SFT + RLHF / DPO）
- [ ] tokenization / BPE / vocab 设计
- [ ] context window 扩展方法（RoPE / position interpolation）
- [ ] LLM inference 优化（KV cache / speculative decoding / vLLM）
- [ ] LangChain / LlamaIndex 主要组件（不用但要知道）
- [ ] RAG 基本流程 + 常见优化点
- [ ] Function calling / tool use 实现机制

每点能讲 3 分钟以上。

### 算法基础

- [ ] LeetCode 中等难度 50+ 题
- [ ] 数组、哈希、双指针、DP、图算法各 5 题以上
- [ ] **白板讲算法**（不光会写）

### 模拟面试

- [ ] 找认识的算法工程师做 1-2 轮 mock
- [ ] 录音回听自己的回答
- [ ] 至少 1 轮压力面试模拟

**Phase 5 全过 = 面试可上场** ✅

---

## 终极心理检查

如果你已经全部打勾还是不敢投——

### 自问 3 个问题

1. **如果 30 天后还没投出去，是不是会更虚？**
2. **市场拒绝我能教我什么，但我自己关在房间猜测能教我什么？**
3. **我是要"完美的项目"，还是"找到工作"？**

**完美主义是最大的拖延借口**。这 5 天你做了 5 次架构迭代 + 3 个真实 bug 修复——这已经超过 90% 同水平候选人。

**剩下的就是按下"发送"键**。

---

## 投出去后

### 第一天
- [ ] 跟踪每份投递的状态（用 Notion / Excel）
- [ ] 记录每家公司 JD 的关键词，看反馈

### 第三天
- [ ] 没回音的不要追问，等 1 周再 followup
- [ ] 收到面试邀请的，立刻准备公司专属准备

### 第七天
- [ ] 复盘第一波结果
- [ ] 调整简历 / 投递策略
- [ ] 启动第二波（另外 30-50 家）

### 第二个月
- [ ] 启动 PipelineOps Agent 项目
- [ ] 边做边面试
- [ ] 用面试反馈优化第二项目方向

---

## 最重要的一句话

**你已经做完了 80% 同行做不到的项目。剩下的 20% 是你需要勇气按下"发送"。**

按下去。

市场会告诉你下一步该怎么走。
