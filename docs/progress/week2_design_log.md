# Week 2 方案设计与技术论证总结

当前阶段准确命名：第二周方案设计与技术论证

记录日期：2026-07-10

本文档是第二周的最终交接总结。`docs/progress/week2_design_plan_log.md` 保留为本周按时间记录的变更日志；两者职责不同，不互相替代。

## 本周目标

将第一周已完成的多轮状态追踪原型，整理为可在 Week 3 实现最小推荐闭环的设计基础：明确系统流水线、POI 数据、情绪规则、抽取接口、过滤排序公式和实验方法。

项目范围仍为大连单城市一日游；不训练模型，不实现完整 RAG、地图、实时天气、前端或完整行程规划。

## 已完成设计文档

| 文件 | 内容摘要 |
| --- | --- |
| `docs/design/pipeline.md` | 定义 8 步流水线的输入、输出、职责边界、技术选型与降级方式。 |
| `docs/design/poi_schema.md` | 定义 POI 闭合枚举、字段、用户状态匹配规则和五项量化分数。 |
| `docs/design/poi_score_review.md` | 人工核查 20 个 POI 的五项评分，并作为 JSON 同步依据。 |
| `docs/design/emotion_label_system.md` | 锁定 18 个旅游情绪/状态标签，区分情绪、偏好和约束，并给出需求映射与人工权重依据。 |
| `docs/design/llm_extraction_prompt.md` | 定义 Step 2 的结构化抽取 prompt、JSON Schema、few-shot 示例和失败兜底。 |
| `docs/design/ranking_formula.md` | 定义 Step 5 硬过滤、Step 6 可解释排序公式、手工权重和有/无情绪对照示例。 |
| `docs/design/experiment_plan.md` | 定义可证伪假设、离线排序对照、小样本用户感知评估、问卷和实验素材。 |
| `docs/design/travel_state.md` | 同步状态模型、情绪标签引用、偏好分数规则和当前实现边界。 |

配套数据与验证：

- `data/pois/dalian_pois.json`：20 个手工标注的大连 POI，含闭合枚举和五项 `0-1` 量化分数。
- `tests/test_poi_data_quality.py`：校验 POI 字段、枚举、情绪标签、空值和评分范围。
- 最近一次全量 pytest 结果为 `27 passed in 0.87s`；本次收尾仅修改文档，未重新运行 pytest。

## 关键设计决策

1. 情绪进入排序，而不是只改变回复语气。
   - 原因：这是项目的核心研究问题；路径固定为“情绪 → 隐性需求 → POI 属性/排序因子”。

2. `EmotionState.label` 锁定为 18 个情绪/状态标签。
   - 原因：旅行偏好、同行场景和预算约束混入情绪会使映射和排序边界失真。标签集合已同步至状态模型、POI 数据校验和 LLM prompt。

3. 将 `romantic`、`independent`、`trend_following` 等移出情绪字段。
   - 原因：它们描述的是偏好、场景或约束，应进入 `interests`、`dislikes`、`hard_constraints` 或 `PreferenceObservation`，而不是当前情绪。

4. POI 同时使用可读枚举和五项量化分数。
   - 原因：`低/中/高` 便于人工检查，`physical_demand_score`、`crowd_level_score`、`budget_score`、`time_cost_score`、`rest_score` 便于后续规则排序和实验对照。

5. 过滤与排序分层。
   - 原因：明确 `REJECT` 和硬约束应在 Step 5 过滤；普通 `dislikes`、未知表达和情绪需求在 Step 6 降权，避免把不确定询问误解为拒绝。

6. 排序权重保持手工、可解释、可调整。
   - 原因：项目不训练模型；所有初始权重均在 `ranking_formula.md` 标注为未经过实验调优，并将在 Week 3-4 的案例与小样本数据中审查。

7. 实验优先验证机制，再做小样本感知评估。
   - 原因：当前没有训练数据和自动抽取接口，先用固定脚本验证“有/无情绪”排序是否按预设规则变化，再请同学评估是否感受到系统考虑其状态。

## 本周完成的正式任务

`docs/week2_tasks.md` 中的任务 1-8 已完成：

- 任务 1：流水线设计。
- 任务 2：POI schema、20 个 POI 和评分校验。
- 任务 3：情绪标签、需求映射、代码标签约束和测试同步。
- 任务 4：实验方案。
- 任务 5：Step 5-6 排序公式设计。
- 任务 6：LLM 抽取 JSON Schema 与 prompt。
- 任务 7：AGENTS、`project_overview.md` 和 `travel_state.md` 收尾同步；`open_questions.md` 中已完成设计与仍待实现的问题也已校准。
- 任务 8：本周最终总结日志。

## 已知问题与设计债务

1. `implicit_needs` 仍无法区分显式需求和情绪推断需求，情绪变化后旧需求可能残留。
2. `PreferenceObservation.target` 没有 `target_level`，无法区分具体 POI、类别、活动和体验标签的影响范围。
3. `hard_constraints` 仍为 `list[str]`，数值预算无法与相对 `budget_score` 直接换算。
4. `ranking_formula.md` 需要一个小型、固定的中文同义词映射表；当前尚未实现或测试该映射。
5. 20 个 POI 和五项分数是手工课程项目标注，尚未逐条记录外部事实来源或评分依据。
6. Step 2、4、5、6、7、8 均只有设计或接口说明，尚无对应完整运行代码。

以上问题已同步至 `docs/context/open_questions.md` 的相关条目，或已在对应设计文档中标注为后续扩展。

## 未完成但不阻塞 Week 3 的材料

- 尚未形成独立的 `technical_selection.md` 或 `risk_analysis.md`。现有技术路线、范围控制和风险边界分散记录在 `project_overview.md`、`pipeline.md`、`user_design_preferences.md`、`ranking_formula.md` 和本日志中。
- 这不阻塞 Step 5-6 最小原型，但课程报告定稿前可将这些分散内容整理为独立章节。

## Week 3 建议范围

优先完成一个不依赖 LLM 或前端的最小闭环：

1. 加载并校验 20 个 POI。
2. 实现 Step 5 硬约束过滤，输出过滤原因。
3. 实现 Step 6 可解释排序，输出总分、分项得分、命中理由和惩罚理由。
4. 使用 S1 疲惫脚本和 S2 焦虑脚本，打印有情绪版与纯偏好版的 Top-5 对照。
5. 为过滤、排序和对照案例增加单元测试；通过后再运行实验一。

FastAPI、LLM 自动抽取、行程草案和用户研究应在该闭环稳定后再决定是否进入范围。

## 收尾验证

- 已核对设计文档与状态模型：`EmotionState.label` 统一引用 18 标签文档；`PreferenceObservation.strength` 的当前 `preference_score()` 用途已写明。
- 已核对实验方案：所有结果表均为“待填”，没有虚构实验数据或把设计稿写成运行结果。
- 已核对项目阶段：第二周的任务清单已收口；尚未开始第三周代码实现。
