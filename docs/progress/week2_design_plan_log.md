# Week 2 方案设计与技术论证日志

当前阶段准确命名：第二周方案设计与技术论证

记录日期：2026-07-07

## 本阶段目标

根据课程安排，第二周产出详细设计方案，内容包括技术选型、系统/实验设计和可行性初步论证。

本周重点不是重新推翻技术路线，而是把已经形成的方向整理成可提交、可答辩、可继续实现的设计方案。

## 已接入的项目长期记忆

ClaudeCode 已根据既有讨论生成以下项目上下文文档：

- `docs/context/project_intent.md`
- `docs/context/research_to_module_mapping.md`
- `docs/context/user_design_preferences.md`
- `docs/context/open_questions.md`

这些文档用于帮助后续 Codex 理解项目初心、论文到模块的映射、个人设计偏好和待确认问题。

## 本轮校准内容

### 1. 阶段校准

- `AGENTS.md` 从第一周更新为第二周。
- `docs/project_overview.md` 从第一周状态结构设计更新为第二周方案设计与技术论证。
- 新任务读取顺序中加入 `docs/context/` 项目长期记忆文档。

### 2. 论文事实校准

修正 `docs/context/research_to_module_mapping.md` 中 ECR 相关表述：

- ECR 论文实验场景是 ReDial 电影推荐, 不是旅游 POI。
- ECR 使用 GPT-3.5 标注用户话语、9 类情绪标签和 GPT-2 情绪分类器。
- ECR 的主要评价包括 AUC、Recall、Recall_True 和回复生成主观指标。
- 本项目不训练模型, 只能迁移 ECR 的设计思想, 不能声称复现其训练算法或实验结论。

### 3. 未解决问题边界校准

修正 `docs/context/open_questions.md`：

- `EmotionState.label` 当前并未限制到固定标签集合。
- `implicit_needs` 可追踪结构和 `PreferenceObservation.target_level` 仍是候选设计, 不是已实现能力。
- Week 3 原型范围尚未确定, 当前倾向是命令行或脚本 demo 优先, FastAPI 作为可选增强。
- POI 数据来源仍待确认, 建议优先考虑手工整理 20-30 个大连核心 POI。

### 4. 状态设计文档校准

修正 `docs/design/travel_state.md` 中与当前代码不一致的旧表述：

- `update_state` 已实现第一版 `TurnExtraction` 到 `TravelState` 的状态合并, 不再写入“状态合并函数未实现”。
- 五轮示例改为说明：当前脚本手工构造 `TurnExtraction` 后调用 `update_state`, 未实现的是自然语言到 `TurnExtraction` 的自动抽取。
- `PreferenceObservation.operation` 的说明改为“当前 `update_state` 已对列表字段和偏好日志实现部分保守语义”。

同时修正 `AGENTS.md` 中“超出第一周范围”的旧阶段表述为“超出第二周范围”, 并修正 `open_questions.md` 中“大连”的文字错误。

## 当前第二周设计结论

1. 项目最打动人的点：共情驱动推荐, 即情绪进入推荐决策, 不只是修饰回复语气。
2. 技术路线：LLM 结构化抽取 + Pydantic 状态建模 + Python 规则更新/过滤/排序 + LLM 生成解释。
3. POI 标签体系应同时包含：
   - 情绪体验标签, 如放松、治愈、浪漫、热闹、安静、适合散心。
   - 旅行约束标签, 如步行强度、拥挤程度、室内/室外、预算、停留时长、交通便利度。
4. 第三周原型暂不强行确定为 FastAPI, 优先保证命令行或脚本 demo 可展示状态变化和推荐差异。

## 尚未实现

- LLM 自动抽取 `TurnExtraction`
- POI schema 代码实现
- POI 示例数据
- 推荐过滤和排序
- RAG
- 行程规划
- 前端
- 时间衰减
- 向量聚合

## 2026-07-08 情绪标签体系补强

根据用户对“焦虑/顾虑/担心”等相似状态的追问，本轮将 `docs/design/emotion_label_system.md` 从单纯情绪集合扩展为“旅游情绪与决策状态标签体系”。

本轮关键调整：

- 不再保留泛化的 `concerned` 标签，改为按对象映射到更明确的 `anxious`、`apprehensive`、`budget_conscious` 或 `family_oriented`。
- 新增决策压力类标签：`indecisive`、`impatient`。
- 新增体力/身体状态类标签：`energetic`、`unwell`。
- 新增社交/陪伴与氛围类标签：`romantic`、`family_oriented`、`introverted_seeking_solitude`。
- 新增预算、探索风格和仪式感标签：`budget_conscious`、`bored`、`celebratory`、`independent`、`trend_following`。
- 同步更新 `EmotionState.label` 的 Pydantic Literal 约束和 LLM 抽取 prompt 中的允许标签集合。

当前限制：

- 新标签已经进入数据模型校验和 prompt 设计，但还没有实现排序公式，也没有把所有新标签映射到 POI 打分代码。
- 这些标签后续应先转成 `implicit_needs`，再参与 Step 5/6 的过滤和排序，不建议让排序模块直接面对 25 个原始标签。

## 2026-07-08 POI 数据量化补强

根据后续一日多景点组合和可解释排序的需要，本轮在 `data/pois/dalian_pois.json` 中为 20 个大连 POI 增加了 5 个量化字段：

- `physical_demand_score`
- `crowd_level_score`
- `budget_score`
- `time_cost_score`
- `rest_score`

设计决策：

- 保留原有 `低` / `中` / `高` 等可读枚举，同时增加 `0.0-1.0` 分数字段，采用“人工可读 + 算法可算”的双轨制。
- `physical_demand_score`、`crowd_level_score`、`budget_score`、`time_cost_score` 数值越高表示负担越大。
- `rest_score` 数值越高表示越适合休息、慢节奏、坐下或避晒。
- `suitable_emotions` 应只使用收窄后的情绪/状态标签；浪漫、预算、家庭同行、小众/热门等偏好或场景信息不再写入情绪标签，而应放入 `tags`、`avoid_when`、`hard_constraints` 或未来的 `trip_context`。

当前限制：

- 分数为第一版人工标注，不是实验学习得到的权重。
- 还未实现基于这些分数字段的 Step 5/6 过滤排序代码。
- `EmotionState.label` 的代码枚举已在 2026-07-08 后续同步为收窄后的 18 个情绪/状态标签。

## 2026-07-08 POI 评分人工核查同步

用户根据个人经验修改了 `docs/design/poi_score_review.md` 第 3 节“当前评分总表”。本轮以该表为准，将 20 个 POI 的以下字段同步回 `data/pois/dalian_pois.json`：

- `physical_demand_score`
- `crowd_level_score`
- `budget_score`
- `time_cost_score`
- `rest_score`

本轮还同步整理了 `poi_score_review.md`，将原本“建议调整项/暂不调整项”的旧说法改为“已同步到 JSON 的调整摘要”和“仍需人工确认的点”，避免文档与 JSON 分数不一致。

当前限制：

- 这些分数仍是人工经验标注，不是实验学习结果。
- 本轮没有修改 Python 代码，也没有实现推荐、排序或行程规划。

## 2026-07-08 POI 数据质量校验测试

本轮新增 `tests/test_poi_data_quality.py`，用于保证 `data/pois/dalian_pois.json` 与 `docs/design/poi_schema.md`、`docs/design/emotion_label_system.md` 保持一致。

测试覆盖内容：

- POI 数据集中包含 20 个唯一的大连 POI。
- 每条 POI 记录必须严格包含 `poi_schema.md` 中定义的字段。
- `category`、`activity_type`、`indoor_outdoor`、`physical_demand`、`crowd_level`、`budget_level` 必须命中 `poi_schema.md` 中的闭合枚举。
- `tags` 和 `avoid_when` 必须命中 `poi_schema.md` 中的闭合枚举。
- `suitable_emotions` 必须命中 `emotion_label_system.md` 中收窄后的 18 个情绪/状态标签，不能使用已移出的偏好类标签。
- 不允许出现空字符串、空列表、`null` 或 `"其他"` 兜底值。
- `physical_demand_score`、`crowd_level_score`、`budget_score`、`time_cost_score`、`rest_score` 必须完整且位于 `[0.0, 1.0]`。

实际验证结果：

- 已运行全量 pytest。
- 结果：`27 passed in 0.91s`。

当前边界：

- 本轮只新增数据校验测试，没有实现 POI 过滤、推荐排序、RAG、前端或行程规划。
- 本测试约束 POI 数据中的 `suitable_emotions`；`EmotionState.label` 已在 2026-07-08 后续同步为同一套 18 个情绪/状态标签。

## 2026-07-08 情绪标签代码同步

本轮将已确认的情绪标签收窄方案同步到代码、测试和抽取 prompt。

修改文件：

- `backend/travel_recommender/models/state.py`
- `tests/test_travel_state_models.py`
- `docs/design/llm_extraction_prompt.md`
- `docs/design/emotion_label_system.md`
- `docs/design/travel_state.md`
- `docs/context/open_questions.md`

实现内容：

- `EmotionState.label` 的 Pydantic Literal 集合收窄为 18 个情绪/状态标签：
  `excited`、`energetic`、`hopeful`、`tired`、`unwell`、`anxious`、`apprehensive`、`relaxed`、`curious`、`bored`、`disappointed`、`overwhelmed`、`indecisive`、`impatient`、`grateful`、`content`、`nostalgic`、`sentimental`。
- 从情绪枚举中移除偏好/场景/约束类标签：
  `romantic`、`celebratory`、`family_oriented`、`budget_conscious`、`introverted_seeking_solitude`、`independent`、`trend_following`。
- 更新 LLM 抽取 prompt，要求上述移出标签对应表达进入 `interests`、`dislikes`、`hard_constraints` 或 `preference_observations`，不进入 `emotions`。
- 更新模型测试，确认 `apprehensive`、`indecisive`、`unwell` 等保留标签合法，`independent`、`romantic` 等移出标签非法。
- 修正 `travel_state.md` 和 `open_questions.md` 中关于 `EmotionState.label` 仍未限制枚举的过期表述。

实际验证结果：

- 已运行全量 pytest。
- 结果：`27 passed in 0.97s`。

当前边界：

- 本轮只同步情绪标签集合，没有实现情绪到 POI 排序的具体公式。
- 被移出的标签不是“不能表达”，而是不再作为情绪标签；后续仍可作为偏好、场景、约束或未来 `trip_context` 的信息来源。

## 2026-07-10 排序公式 v0.1 设计

本轮新增 `docs/design/ranking_formula.md`，将 Step 5 的硬约束过滤与 Step 6 的可解释软排序分开设计。

设计内容：

- 明确只有强 `REJECT`、闭合硬约束和城市范围不符时直接排除 POI；普通 `dislikes`、`neutral`、`unknown` 仅降权。
- 定义 `Score(p) = α × I(p) + β × H(p) + γ × N(p) + δ × E(p) - λ × D(p)`，分别使用当前兴趣、历史偏好、隐性需求、当前情绪适配和厌恶惩罚。
- 记录每个权重均为初始手工设定，未经过实验调优，并写明对应原因。
- 将情绪映射表中的隐性需求逐项分为“当前可由 POI 字段计算”和“后续扩展预留”。
- 使用星海广场、大连博物馆、民主广场咖啡街做 `tired` 状态的手工对照：有隐性需求时高休息友好度 POI 上升；去掉情绪后，海边兴趣重新主导排序。

当前边界：

- 本轮只完成公式与案例设计，未实现 Step 5/6 Python 代码，也未新增或修改测试。
- `budget_yuan` 与相对 `budget_score` 不能直接换算；风险触发来源、天气、开放时间、交通和多 POI 组合仍是后续工作。

## 2026-07-10 实验方案设计 v0.1

本轮新增 `docs/design/experiment_plan.md`，用于规划 Week 3-4 的验证工作；它是设计稿，不包含或宣称任何实验结果。

设计内容：

- 提出三条可证伪假设：情绪路径是否造成符合映射预期的排序变化、用户能否识别被考虑的情绪状态、前列 POI 的可量化属性是否朝预设方向移动。
- 设计离线排序对比：5 个预定义 `TravelState` 覆盖 `tired`、`excited`、`anxious`、`unwell`、`relaxed`，每个状态比较完整情绪版与清空 `emotion`、`implicit_needs` 的纯偏好版。
- 定义前 5 名替换数量、排序差异率、属性方向变化和 1-3 分人工合理性 rubric，并提供待填结果表。
- 设计小样本用户感知共情评估：建议至少 5 名同学、每人 2 个脚本、随机或交替展示 A/B 版本，使用 5 题以内问卷和匿名结果表。
- 复用既有五轮 `tired` demo，并新增一条 `anxious` 的四轮固定对话脚本；明确当前最小实验使用人工构造或核验的状态，不依赖尚未实现的 LLM 自动抽取。

当前边界：

- Step 5/6 排序原型尚未实现，因此所有结果表均保持“待填”。
- 最小用户评估是课程项目的可行性 pilot，不作统计普适性结论；自由对话与 LLM 抽取正确性评估列为后续扩展。

## 下一步建议

1. 编写 `docs/design/pipeline.md`：明确 8 步流水线每一步的输入、输出、职责和当前实现状态。
2. 编写 `docs/design/technical_selection.md`：对比纯 LLM、规则推荐、LLM+Python 混合方案。
3. 编写 `docs/design/poi_schema.md`：先做文档版 POI schema, 暂不急着写代码。
4. 编写 `docs/design/evaluation_plan.md`：设计有情绪/无情绪推荐差异的 case study 和评价指标。

## 测试说明

本轮只修改 Markdown 文档, 没有修改 Python 代码和测试, 因此未运行 pytest。
