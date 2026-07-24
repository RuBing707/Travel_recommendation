# Week 2 任务清单（2026-07-07 ~ 2026-07-13）

## 优先级说明
- 🔴 **核心必做**：不完成会阻塞 Week 3 开发
- 🟡 **重要但非阻塞**：做了能显著提升 Week 3 效率
- 🟢 **锦上添花**：有时间和精力再做

---

## 任务 1：编写 pipeline.md 设计文档

**优先级**：🔴 核心必做

**输入**：
- 已有的 8 步流水线口头描述（见 project_intent.md 和 research_to_module_mapping.md）
- 已实现的 Step 3（state_update.py）代码和测试
- AGENTS.md 中的 LLM/Python 分工原则

**产出**：`docs/design/pipeline.md`，包含：
- 每一步的**输入数据结构**（具体到字段名和类型）
- 每一步的**输出数据结构**（具体到字段名和类型）
- 每一步的**职责边界**（做什么、不做什么）
- 步骤间的**数据流图**（文字版即可，Step N 输出 → Step N+1 输入）
- 每一步的**技术选型**（LLM / Python 函数 / Python 规则引擎）
- 每一步的**失败模式**（如果这步失败了，系统怎么降级）

**验收标准**：
- Step 2（LLM提取）的输出 schema 是否和 Step 3（update_state）的输入（TurnExtraction）字段一一对应
- Step 5/6/7 的输入字段是否可以从 TravelState 中完整获取
- 文档中不出现"待定"（做不到就写"第一版不实现，预留接口"）

**依赖**：无

**预估时间**：2-3 小时

---

## 任务 2：编写 poi_schema.md 设计文档 + 手工标注 20 个大连 POI

**优先级**：🔴 核心必做（本周最大工作量）

**输入**：
- DTCRSKG 论文的 POI 属性维度（category / activity_type / physical_demand / crowd_level / duration_minutes / 标签）
- TravelState 中的用户偏好字段（interests / dislikes / implicit_needs）
- 大连核心景点常识

**产出 A**：`docs/design/poi_schema.md`，包含：
- POI 数据模型的完整字段定义（字段名、类型、是否必填、示例值）
- 字段与用户偏好之间的**匹配规则**（例如：用户 implicit_needs 含"少走路" → 过滤 physical_demand="高"的 POI）
- category / activity_type 的**闭合枚举值**（不允许自由文本，防止后续匹配失败）

**产出 B**：`data/pois/dalian_pois.json`，包含 20 个大连核心 POI，每个 POI 至少填写：

```json
{
  "id": "dl_001",
  "name": "星海广场",
  "category": "自然景观",
  "activity_type": "步行观光",
  "physical_demand": "中",
  "crowd_level": "高",
  "duration_minutes": 60,
  "tags": ["适合拍照", "免费", "地标"],
  "description": "亚洲最大的城市广场"
}
```

**验收标准**：
- poi_schema.md 中每个字段的枚举值都是闭合的（不给"其他"这种兜底选项，如果暂时枚举不全就标注"当前仅支持以下 X 种"）
- 20 个 POI 覆盖至少 3 种 category，至少覆盖 physical_demand 和 crowd_level 的高低两极
- 每个 POI 的所有字段都填满，不允许 null 或空字符串
- JSON 能被 `json.load()` 解析不报错

**依赖**：无（但完成后会直接影响任务 5）

**预估时间**：4-5 小时（1 小时设计 schema + 3-4 小时标注）

---

## 任务 3：锁定情绪标签集合 + 情绪→隐性需求映射表

**优先级**：🔴 核心必做

**输入**：
- EmpatheticDialogues 的 32 类情绪标签
- open_questions.md 中的候选旅游情绪标签（14 个）
- 已有的 TravelState 代码（确认当前 label 字段无约束）

**产出 A**：`docs/design/emotion_label_system.md`（或合并到 travel_state.md 的新章节），包含：
- 最终锁定的旅游情绪标签集合（10-15 个，每个附中文含义和一两个典型用户话语示例）
- 每个标签 → 隐性需求的映射规则（例如 tired → [{need: "少走路", weight: 0.9}, {need: "慢节奏", weight: 0.7}, {need: "多休息点", weight: 0.6}]）
- 不在集合内的情绪如何处理（映射到最近标签 / 忽略 / 保留为自由文本？需要给出明确规则）

**产出 B**：在 EmotionState 的 Pydantic validator 中加上 `label` 的 Literal 约束（代码改动 2-3 行）

**验收标准**：
- 映射表覆盖全部锁定标签，没有"待补充"的空格
- 每个映射规则的 weight 有依据说明（哪怕是"人工经验估计"也算依据，但不能没有）
- 代码改动后现有 22 个测试仍然全部通过

**依赖**：无（但建议先和导师确认标签列表合理性，确认后再改代码）

**预估时间**：2 小时（1.5 小时设计 + 0.5 小时改代码跑测试）

---

## 任务 4：设计实验方案

**优先级**：🔴 核心必做（课程报告需要实验章节）

**输入**：
- open_questions.md 中的问题 13（报告实验部分内容）
- 已有的 demo_state_tracking.py（5 轮对话，可复用为实验素材）
- 已实现的 update_state() 和 preference_score()

**产出**：`docs/design/experiment_plan.md`，包含：

1. **研究假设**（至少 3 条，可证伪）：
   - H1: 有情绪感知的推荐排序结果与无情绪感知的排序结果存在显著差异
   - H2: 用户能识别出系统是否"考虑了我的情绪状态"
   - （H3 由你来定）

2. **实验设计**：
   - 实验 1（离线）：构造 3-5 条对话，对比"有情绪感知排序"vs"纯偏好排序"的 POI 推荐列表差异，标注差异是否合理
   - 实验 2（在线/用户研究）：N 个被试，每人完成对话后填简短的感知共情问卷（问卷题目附在文档中）

3. **指标定义**：
   - 离线：推荐列表差异率、差异合理性人工评分
   - 在线：user-perceived empathy 评分（1-5 Likert）、推荐接受率

4. **实验素材**（对话脚本、问卷题目、数据记录表格模板）

**验收标准**：
- 每条假设都可以被实验数据证实或证伪（不能是"我们相信共情有用"这种不可证伪的命题）
- 实验 1 可以直接在 Week 3 用已实现的代码跑（不需要额外开发）
- 问卷题目不超过 5 道（太多被试不耐烦）
- 文档中明确标注"本实验未实际执行，实验数据将在 Week 3-4 收集"

**依赖**：任务 1（pipeline.md）完成后，对排序模块的输入输出更清楚。**可以并行开始，但实验 1 的排序对比细节需要等任务 5 的设计确定**

**预估时间**：2-3 小时

---

## 任务 5：设计 Step 5-6（POI 过滤 + 混合排序）的评分公式

**优先级**：🔴 核心必做

**输入**：
- TravelState 的 interests / dislikes / implicit_needs / soft_preferences 字段
- 任务 2 的 POI schema（category / physical_demand / crowd_level / tags）
- 任务 3 的情绪→隐性需求映射表
- preference_score() 已有的 [-1, 1] 转换

**产出**：`docs/design/ranking_formula.md`，包含：
- **硬约束过滤规则**（哪些条件直接排除 POI，例如：dislikes 中的标签直接过滤）
- **软偏好打分公式**（每个因子的权重和计算方式），例如：

  ```
  score(poi) = 
    + α * tag_match(poi.tags, state.interests)       // 兴趣匹配
    - β * tag_match(poi.tags, state.dislikes)         // 厌恶惩罚
    + γ * need_match(poi, state.implicit_needs)       // 隐性需求匹配
    + δ * preference_history_bonus(poi, state.soft_preferences)  // 历史偏好修正
  ```

- 每个权重（α, β, γ, δ）的**初始值**和**调整依据**（哪怕初始值就是手工拍的，也要写清楚为什么拍这个值）
- 排序列表示例（选 3 个 POI，手工走一遍公式，展示计算过程）

**验收标准**：
- 公式中每个变量都能在 TravelState 或 POI 数据中找到对应字段
- 有至少一个"带上情绪 vs 不带情绪"的排序对比示例（用同一个 TravelState，去掉 implicit_needs 后看排序变化）
- 明确标注"权重初始值为手工设定，后续需要实验调优"

**依赖**：依赖任务 2（POI schema）和任务 3（映射表）完成。**排在任务 2、3 之后做**

**预估时间**：2 小时

---

## 任务 6：设计 Step 2 LLM 提取的 JSON Schema + Prompt 模板

**优先级**：🟡 重要但非阻塞（Week 3 写代码时需要，本周只需设计）

**输入**：
- TurnExtraction 的 Pydantic 模型定义（已有代码）
- TravelState 中哪些字段由 LLM 填、哪些由系统计算（open_questions.md 问题 9 的结论）
- open_questions.md 问题 12（对话终止条件）

**产出**：`docs/design/llm_extraction_prompt.md`，包含：
- LLM 的 system prompt（中文，包含角色设定、提取规则、输出格式约束）
- JSON Schema（即 TurnExtraction 字段的 JSON 表示，作为 LLM function calling 的 parameters）
- 至少 3 个 few-shot 示例（用户话语 → 期望的 TurnExtraction JSON）
- 失败兜底规则（LLM 返回格式错误 / 字段缺失 / 超出约束时，系统如何处理）
- missing_slots / conflicts 的明确立场：**不进入 TurnExtraction，由 Step 4 系统计算**

**验收标准**：
- JSON Schema 与 TurnExtraction Pydantic 模型字段一一对应（不能多也不能少）
- Few-shot 示例覆盖至少三种情况：明确偏好表达、模糊不确定表达、纯闲聊/问候
- 兜底规则有明确的处理逻辑（不是笼统的"报错"）

**依赖**：无（但建议在任务 1 pipeline.md 完成后写，信息更完整）

**预估时间**：2 小时

---

## 任务 7：更新 AGENTS.md 和 travel_state.md

**优先级**：🟡 重要但非阻塞

**输入**：
- 本周产生的新设计文档（pipeline.md, poi_schema.md, 等）
- open_questions.md 中确认解决或推进的问题
- 已实现的代码

**产出 A**：`AGENTS.md` 新增章节：
- 架构约定（LLM/Python 边界、Pydantic 约定、测试要求）— 从 user_design_preferences.md 提取关键约束
- 数据流概述（引用 pipeline.md 的 8 步流程，不用重复写）
- 当前版本范围（大连单日、哪些模块已完成、哪些在开发中）

**产出 B**：`docs/design/travel_state.md` 补充：
- 任务 3 产出的情绪标签集合与映射表的位置引用
- 已知 issues 中标注已解决的问题

**验收标准**：
- AGENTS.md 新增内容不超过 50 行（避免膨胀，用引用而非重复）
- travel_state.md 的补充内容是对其他文档的指针，不是复制粘贴

**依赖**：依赖任务 1-6 基本完成。**放在本周最后做**

**预估时间**：1 小时

---

## 任务 8：Week 2 进度日志

**优先级**：🔴 核心必做（课程周报要求）

**输入**：本周 1-7 的完成情况

**产出**：`docs/progress/week2_design_log.md`，按模板记录：
- 本周完成了哪些设计文档
- 做出了哪些决策（每条决策附 why）
- 新发现了哪些问题（加入 open_questions.md）
- 哪些原计划任务未完成，为什么，对 Week 3 的影响

**验收标准**：
- 如实记录，完成和未完成的都写清楚
- 如果有未完成的任务，标注是否阻塞 Week 3

**依赖**：任务 1-7 完成后

**预估时间**：0.5 小时

---

## 依赖关系图

```
Week 2 Start
    │
    ├── 任务1 (pipeline.md) ─────────────┐
    ├── 任务2 (POI schema + 标注) ───────┤
    ├── 任务3 (情绪标签 + 映射表) ───────┤
    ├── 任务4 (实验方案) ────────────────┤── 任务5 (排序公式) ──┐
    ├── 任务6 (LLM prompt 设计) ─────────┘                    │
    │                                                         │
    └── ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─┤
                                                              │
                        任务7 (更新 AGENTS.md + travel_state.md)
                        任务8 (进度日志)
```

- 任务 1/2/3/4/6 五者**无相互依赖**，可并行推进
- 任务 5 **必须在 2 和 3 之后**
- 任务 7 **在所有文档产出之后**
- 任务 8 **本周最后**

---

## 时间估算汇总

| 任务 | 优先级 | 预估时间 | 累计 |
|------|--------|---------|------|
| 任务2：POI schema + 标注 | 🔴 | 4-5h | 5h |
| 任务1：pipeline.md | 🔴 | 2-3h | 8h |
| 任务3：情绪标签+映射表 | 🔴 | 2h | 10h |
| 任务4：实验方案 | 🔴 | 2-3h | 13h |
| 任务5：排序公式 | 🔴 | 2h | 15h |
| 任务6：LLM prompt 设计 | 🟡 | 2h | 17h |
| 任务7：文档更新 | 🟡 | 1h | 18h |
| 任务8：进度日志 | 🔴 | 0.5h | 18.5h |

**总计约 18-19 小时**，按 5 个工作日算每天约 3.5-4 小时。如果时间不够，任务 6 和 7 可以推到 Week 3 头两天。
