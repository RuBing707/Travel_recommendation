---
title: 论文到模块的迁移映射
created: 2026-07-07
status: 个人分析, 部分迁移路径已确认, 部分为待验证方向
---

# 五篇论文各自启发哪个模块

## 总体迁移逻辑

8 步流水线:
1. 用户输入
2. LLM 结构化提取 → TurnExtraction
3. 状态更新 → TravelState
4. 槽位检查 → missing_slots
5. POI 候选过滤
6. 混合排序
7. 行程规划
8. 共情回复生成

5 篇论文中, 没有任何一篇可以直接照搬到本项目的完整流水线上。每篇论文的特定模块、方法或设计理念可迁移到 1-3 个步骤中。

---

## 1. ECR (RecSys 2024) — Towards Empathetic Conversational Recommender Systems

**核心贡献**: 提出 ECR 框架, 在对话推荐系统中引入共情能力。论文中的共情主要指系统捕捉和表达情绪的能力。ECR 包含两个主要模块:
- Emotion-aware Item Recommendation: 使用用户情绪增强实体/物品偏好建模。
- Emotion-aligned Response Generation: 使用情绪化评论和检索增强提示来微调预训练语言模型, 生成更有情绪表达和信息量的回复。

**需要注意**:
- ECR 的实验领域是 ReDial 电影推荐, 不是旅游 POI 推荐。
- ECR 使用 GPT-3.5 初始标注 ReDial 用户话语, 采用 9 类情绪标签, 并微调 GPT-2 情绪分类器。
- ECR 的推荐评价包含 AUC、Recall、Recall_True 等指标, 回复生成评价包含情绪强度、情绪说服力、逻辑说服力、信息量和拟人感等主观指标。
- 本项目不训练情绪分类器、不微调推荐模型或生成模型, 因此只能迁移设计思想, 不能声称复现 ECR 算法。

**迁移到本项目的模块**:

### → Step 6 (混合排序): 情绪感知的 POI 排序
- ECR 用情绪增强用户偏好建模。本项目用**显式映射表**迁移这一思想, 即情绪先转成隐性旅行需求, 再影响 POI 过滤和排序。
- 关键差异: ECR 是训练式模型, 本项目的隐性需求映射表(tired→少走路, anxious→确定性高 等)是白箱、可审计的规则。
- 已经实现: PreferenceObservation 记录每个偏好, preference_score() 转 [-1, 1], 这些可参与排序打分

### → Step 8 (共情回复生成): 情绪对齐的回复
- ECR 的 retrieval-augmented prompt 和情绪化评论微调思路可作为后续回复生成的参考。
- 本项目第一版不微调模型, 因此只考虑在 LLM prompt 中提供结构化状态、推荐理由和当前情绪。

### → 整体价值
- ECR 是本项目“情绪进入推荐决策”的重要文献支撑。
- 报告中可以引用 ECR 的问题意识和方法思想, 但不能把 ECR 在电影数据集上的实验结果直接写成本项目旅游场景的结论。

---

## 2. ReDial (NeurIPS 2018) — Towards Deep Conversational Recommendations

**核心贡献**:
- 提出 ReDial 数据集(10K 对话, 电影推荐)
- 模块化架构: 情感分析模块 + 对话状态跟踪模块 + 推荐引擎 + 回复生成器, 用 Switching Mechanism 控制何时推荐、何时闲聊
- 基线模型: AutoRec + HRED 编码 + MLP 评分预测

**迁移到本项目的模块**:

### → 整体架构: 模块化流水线设计
- ReDial 的 modular architecture 是本项目 8 步流水线的直接灵感来源
- Switching Mechanism(推荐 vs 闲聊的分发)在本项目中对应 Step 2 的 LLM prompt 设计: 用字段是否存在来区分信息提供、偏好表达、模糊询问

### → Step 2→3 的接口设计: Sentiment Analysis Module
- ReDial 的情感分析模块输出 → 本项目 TurnExtraction 中的 emotion + preference_observations 字段
- ReDial 验证了 "把情感作为独立模块输出, 喂给下游推荐" 的架构是可行的

### → 数据集构建参考
- ReDial 的数据标注 schema(对话轮次、推荐时机、用户反馈)可在本项目构建大连旅游对话数据集时参考

---

## 3. EmpatheticDialogues (ACL 2019) — Towards Empathetic Open-domain Conversation Models

**核心贡献**:
- 32 类细粒度情绪标签(从 Reddit 帖子收集, 比 Ekman 6 类更细致)
- EMOPREPEND: 在回复生成前 prepend 情绪词作为 conditioning signal
- 5 维人工评估框架: Emotional Reaction(ER)、Intent Classification Error(IC)、Exploration(EXPL)、Interpretation(INTER)、Gold Response Relevance(Gold)

**迁移到本项目的模块**:

### → Step 6/7: 情绪标签集合设计
- 32 类标签需要**裁剪**为旅游场景子集(10-15 类)
- 旅游场景高频情绪预计: excited, hopeful, tired, anxious, relaxed, curious, disappointed, overwhelmed, grateful, content
- 情绪不在旅游场景高频列表中(如 devastated, furious, terrified)的, 暂不纳入第一版

### → Step 8 (共情回复生成): EMOPREPEND 策略
- LLM prompt 中 prepend 当前用户情绪标签, 引导生成共情回复
- 例如 prompt 前缀: "用户当前情绪: tired(疲惫)。请生成回复时注意安抚用户的疲惫感。"

### → 评估: 5 维评估框架
- 第一版可能只做 2-3 维: Emotional Reaction(用户感知到共情了吗) + Intent Classification(推荐是否命中需求) + Exploration(是否让用户发现了新选择)
- Gold Response Relevance 在旅游推荐中不适用(没有 gold response), 可改为 Task Success(用户是否接受了推荐)

---

## 4. INSPIRED (EMNLP 2020) — INSPIRED: Toward Sociable Recommendation Dialogue Systems

**核心贡献**:
- 1,001 段推荐对话, 标注了 8 种 sociable recommendation strategies:
  1. Sharing Personal Opinions
  2. Asking Questions
  3. Sharing Information
  4. Showing Attention
  5. Providing Suggestions
  6. Providing Options
  7. Making Comments
  8. Sharing Knowledge
- 分析结果显示 Similarity 是最有效的推荐理由, Information 是最常用的推荐策略

**迁移到本项目的模块**:

### → Step 8 (共情回复生成): 策略模板
- 8 种策略可作为 LLM prompt 中的 strategy instruction
- 不同对话阶段使用不同策略:
  - 早期(信息收集): Asking Questions + Showing Attention
  - 中期(推荐生成): Providing Options + Sharing Information
  - 后期(确认): Sharing Personal Opinions + Providing Suggestions

### → Step 2 (LLM 提取): 用户策略识别
- INSPIRED 的策略分类也可反过来用于识别用户当前的对话策略
- 例如用户说"星海广场会不会太晒" → 这是用户在 Sharing Personal Opinions + Asking Questions, 系统不应将此视为 dislike 星海广场

### → 评估
- 策略有效性分析(Similarity > Information > Personal Opinion) 可用于设计系统主动发起的推荐话术模板权重

---

## 5. DTCRSKG (Mathematics 2022) — 融合知识图谱和深度学习模型的对话式旅游推荐

**核心贡献**:
- 双通道编码架构: TK-BERT(对话编码, 注入知识图谱三元组) + TK-BERT4Rec(交互序列编码) → 融合 → MLP → POI 预测
- 知识图谱构建: (实体, 关系, 属性) 三元组, 例如 (星海广场, category, 自然景观), (老虎滩, suitable_for, 亲子)
- 中文旅游对话数据集(携程飞猪评论+人工构造对话)
- 可见矩阵(Visible Matrix): 控制 KG 信息注入哪些 token 位置

**迁移到本项目的模块**:

### → Step 5 (POI 候选过滤): POI 属性 schema 设计
- DTCRSKG 的三元组结构直接指导本项目的 POI 数据模型设计
- POI 属性维度(从论文推导):
  - category: 自然景观 / 人文历史 / 主题乐园 / 商业街区 / 博物馆 / 美食
  - activity_type: 步行观光 / 室内参观 / 户外运动 / 餐饮 / 购物 / 看演出
  - physical_demand: 低 / 中 / 高 (对应步行量、爬坡等)
  - crowd_level: 低 / 中 / 高
  - duration_minutes: 建议游览时长
  - 标签: 适合拍照 / 亲子 / 情侣 / 安静 / 网红打卡 等

### → Step 6 (混合排序): 双通道思路的离散化
- DTCRSKG 用双通道 BERT 编码对话+交互, 本项目采用**两阶段排序**:
  1. 硬约束过滤(city, date, 预算, 时长)
  2. 软偏好打分(interests, dislikes, implicit_needs 加权)
- 本质上是把 DTCRSKG 的连续融合改成离散规则融合, 牺牲一些表达能力换取完全可解释性

### → 知识图谱结构
- 本项目第一版不需要构建完整 KG, 但 POI schema 预留三元组结构
- 后续若扩展多城市版本, DTCRSKG 的 KG 构建方法可作为参考

---

## 论文之间的关联

| 关联 | 论文对 | 说明 |
|------|--------|------|
| 情绪标签来源 | EmpatheticDialogues ↔ ECR | EmpatheticDialogues 提供细粒度共情对话标签启发；ECR 实验中采用自己的 9 类 ReDial 情绪标签。两者都只能作为本项目旅游情绪标签设计的参考。 |
| 对话策略 | INSPIRED → ReDial | INSPIRED 补充了 ReDial 缺少的 "推荐师应该怎么说话" |
| 领域迁移 | DTCRSKG ↔ ECR | DTCRSKG 专注旅游但无情绪, ECR 有情绪但非旅游, 本项目是两者的交集 |
| 架构共识 | ReDial → INSPIRED → ECR | 三篇都采用模块化架构, 只是模块划分粒度不同 |

---

## 已知局限(如实记录,不编造)

- 以上迁移路径是**设计层面的分析**, 除 Step 3(状态更新)已有代码外, 其余步骤的论文迁移尚未实现
- ECR 的实验指标和数值不能照抄到本项目报告中作为旅游实验结果 — 那是 ECR 在 ReDial 电影推荐数据上的结果, 不代表本项目
- DTCRSKG 的双通道 BERT 需要训练, 本项目第一版不训练模型, 因此"双通道"仅作用于 schema 设计层面, 不作用于模型层面
- EmpatheticDialogues 的 5 维评估框架, 本项目可能只用到 2-3 维, 具体需要和导师确认
