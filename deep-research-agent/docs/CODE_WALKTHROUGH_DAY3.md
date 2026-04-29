# Day 3 代码导读 - 评估体系

## 0. Day 3 解决的问题

之前 v2 跑出来质量"看起来不错"——但**没数据支撑**。简历上不能写"看起来不错"。

Day 3 后你能写：
> "在自建 5 题 benchmark 上，v2 相比 v1 baseline，
> 答案完整度（LLM-as-judge）提升 X%，引用准确率提升 Y%，
> 但 token 成本增加 Z%（多 agent 架构的代价）"

**这 3 个数字组成的对比表，是面试时的杀手锏**。

## 1. 文件结构

```
myagents/
├── eval/                      # ← Day 3 新增
│   ├── __init__.py
│   ├── benchmark.py           # 5 题数据集
│   ├── judge.py               # LLM-as-judge 评分器
│   ├── runner.py              # 批量评估脚本
│   └── results/               # 自动生成
│       └── eval_YYYYMMDD_HHMMSS.json
└── (原来的文件)
```

## 2. 三个核心设计决策（面试问点）

### 决策 1：为什么自建 benchmark 不用 HotpotQA？

> "学术 benchmark 像 HotpotQA 是为传统 QA 设计的，每题有 ground truth answer。
> 但我们要评估的是 deep research agent 的报告质量——不存在唯一正确答案。
> 自建 5 题 benchmark 覆盖 5 种类型（事实/对比/时效/深度/边界），
> 每题给 expected_aspects 而不是 ground truth，让 LLM judge 按覆盖度打分。
> 5 题不多，但够 demo。如果产品化会扩到 50-100 题，并加人工标注。"

### 决策 2：为什么 LLM-as-judge 要用 4 维度？

> "单一总分掩盖问题——比如 v2 可能完整度提升但深度下降。
> 4 维度（完整度/引用/深度/清晰度）让我能精确定位 v2 改进了什么、退化了什么。
> 这比 'v2 总分高 5 分' 信息量大 4 倍，简历讲故事时也更有料。"

### 决策 3：为什么 judge 用 opus，被评的也用 opus，不会有偏差吗？

> "确实有偏差——同模型给同家族输出打分会偏高。
> 缓解办法有三：(1) 用 tool_use 强制结构化打分，减少自由发挥；
> (2) 4 维度独立打分让偏差分散；(3) 我会人工抽检 20% 的评分，校准 judge。
> 理想情况是用不同家族的 judge（GPT-4 评 Claude 输出），
> 但我手头只有 Anthropic 中转站，所以这是当前 trade-off。
> 如果做 paper 这一定要交叉评估，但 demo 项目这个程度够用。"

**这个回答能体现你"懂局限性"——比"我用 LLM-as-judge 打分"扎实 10 倍。**

## 3. 怎么跑

### 第一次：先用 1 题试水

```powershell
cd C:\Users\YangyangLi\Desktop\myagents
.venv\Scripts\Activate.ps1

# 只跑 Q1，便宜，验证流程
python -m eval.runner --queries Q1
```

预期看到：v1 跑一遍 → judge 打分 → v2 跑一遍 → judge 打分 → 对比表

成本：~$0.5-1.5（按 opus 价格）

### 全套（5 题 × v1+v2 × judge）

```powershell
python -m eval.runner
```

预期耗时：15-25 分钟  
成本：$5-15

### 只跑生成不评分（调试用）

```powershell
python -m eval.runner --skip-judge
```

### 只跑 v2

```powershell
python -m eval.runner --only v2
```

## 4. 输出会长什么样

跑完 5 题全套后，最后会打印：

```
V1 vs V2 COMPARISON SUMMARY
==========================================================================================

Query                v1 score     v2 score     v1 time    v2 time    v1 tokens    v2 tokens   
------------------------------------------------------------------------------------------
Q1                   28/40        35/40        12.5s      45.2s      8500         42000       
Q2                   24/40        34/40        18.3s      98.4s      15000        159421      
Q3                   22/40        31/40        16.8s      78.5s      12000        135000      
Q4                   25/40        36/40        20.1s      105.0s     14500        180000      
Q5                   18/40        32/40        8.2s       38.5s      4500         22000       
------------------------------------------------------------------------------------------

Quality (avg total score / 40):
  v1: 23.40 | v2: 33.60 | Δ: +43.6%

Latency (avg seconds):
  v1: 15.18s | v2: 73.12s | Δ: +381.7%

Cost (avg tokens):
  v1: 10900 | v2: 107684 | Δ: +887.9%

Per-dimension comparison (avg, 0-10):
  Dimension     v1      v2      Δ%      
  completeness  6.20    9.00    +45.2%
  citation      6.80    9.20    +35.3%
  depth         5.40    8.40    +55.6%
  clarity       5.00    7.00    +40.0%
```

**这张表就是简历的核心证据**。

## 5. 简历可以写的 bullet point 模板

跑完后，根据真实数据替换 X/Y/Z：

```
项目: Deep Research Agent — 多智能体研究系统

· 多 agent 架构: 三层 Planner-Researcher-Synthesizer 设计，
  纯 Python 实现 (~1500 行)，对比单 agent baseline 在 5 题 benchmark 上：
  
  - 答案质量 (LLM-as-judge 4 维度) 提升 X% (从 23/40 到 34/40)
  - 完整度提升 X%，深度提升 Y%，引用准确率提升 Z%
  - 耗时 +X%, token 成本 +Y% (并行 sub-agent 的代价)
  
· 评估体系: 自建 5 题 benchmark (覆盖事实/对比/时效/深度/边界 5 类)
  + LLM-as-judge 4 维度自动评分 + tool_use 约束输出结构

· 工程实现: ThreadPoolExecutor 并行 researcher，sub-agent 上下文隔离，
  graceful degradation (单 researcher 失败不影响整体)
```

**注意：等你跑完了再填真实数据，不要编。** 编了的数字面试一查就翻车。

## 6. Day 3 的 limitations（面试主动说，加分）

1. **LLM-as-judge 单 judge**：理想要 3-5 个 judge 投票降噪
2. **5 题不够多**：学术评估需 100+ 题
3. **没有人工标注校准**：抽检 20% 是次优解
4. **同家族 judge 偏差**：opus 评 opus 输出会偏高
5. **没考虑 cost-effectiveness 比**：v2 质量提升 43% 但成本增加 887%，是否值得？这是个值得讨论的 trade-off

**面试加分回答**：
> "我清楚这个评估体系的 5 个 limitations。但作为 demo 项目它足够说明 v2 改进的方向，
> 而且在这个评估框架上做对比实验比'我感觉 v2 更好'扎实得多。
> 如果做产品版本，这 5 个 limitations 都要补——尤其是多 judge 投票和扩到 50+ 题。"

## 7. 完成 Day 3 的标准

- [ ] `python -m eval.runner --queries Q1` 跑通（试水）
- [ ] `python -m eval.runner` 跑完 5 题全套（如果预算允许）
- [ ] `eval/results/eval_*.json` 生成
- [ ] 终端打印的对比表截图保存（README 用）
- [ ] DEVLOG 记录真实数据
- [ ] git commit + push

## 8. 下一步预告 (Day 4)

Day 4 加 **Reflection** 亮点：
- 在 v2 基础上加 Critic agent
- Critic 给低分时，触发补充调研
- 对比 "v2 (无 Reflection)" vs "v2 + Reflection"
- 预期：Reflection 让 completeness/depth 再涨 10-20%，但 token 翻倍

Day 4 之后简历真的能写"在 baseline 基础上分阶段优化，每个改动都有数据"——这是技术成熟度的体现。
