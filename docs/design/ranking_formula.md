# POI 过滤与排序规范 v0.1

更新日期：2026-07-20  
实现状态：Step 5 与 Step 6 已实现并通过测试

本文档是大连单城市一日游原型的 Step 5 POI 硬过滤和 Step 6 可解释排序规范，与以下实现保持一致：

- `backend/travel_recommender/services/poi_filter.py`
- `backend/travel_recommender/services/poi_ranker.py`
- `tests/test_poi_filter.py`
- `tests/test_poi_ranker.py`

本版以当前已测试代码作为行为基线。所有权重均为人工设定的原型参数，未经过训练或实验调优，不是论文结论，也不代表最优权重。

## 1. 核心原则

1. Step 5 只处理能够安全确认的硬排除条件。
2. `dislikes`、普通负向观察、`neutral` 和 `unknown` 不直接排除 POI，而在 Step 6 中降权或保持不变。
3. 情绪不作为独立第五因子直接给景点加分，而是通过当前情绪需求进入 `score_need`。
4. Step 6 使用兴趣、厌恶、需求和历史观察四个因子；当前需求由显式需求、当前情绪需求和可识别的体验约束组成。
5. 每个候选保留分项分数和理由，排序结果可解释、可复现。
6. 同分时保持候选输入的原始顺序。

## 2. 固定词语匹配

定义 `M(q, p) ∈ {0, 1}`：用户词 `q` 去除首尾空白后，直接或经固定同义词表命中 POI 的支持字段时为 `1`，否则为 `0`。

支持匹配的字段为：

- `name`
- `category`
- `activity_type`
- `indoor_outdoor`
- `tags`
- `avoid_when`

第一版不使用 `description`、自由文本模糊匹配、向量相似度或 RAG。当前固定同义词表为：

| 用户词 | 可命中的 POI 值 |
| --- | --- |
| `海边` | `海景`、`海滨散步` |
| `排队` | `排队风险`、`不想排队` |
| `走太多路` | `高步行`、`不想走太多路` |
| `高强度` | `高步行`、`不想高强度` |

新增同义词时必须同步检查 POI 数据和测试，不能依赖不可审计的常识扩展。

## 3. Step 5 硬约束过滤

函数接口：

```python
filter_candidates(
    state: TravelState,
    pois: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, list[str]]]
```

返回值包含通过过滤的候选列表，以及以 POI id 为键的排除原因。

### 3.1 当前实现规则

| 规则 | 触发条件 | 排除条件 |
| --- | --- | --- |
| 城市范围 | `poi.city != state.city` | 直接排除，并记录城市不匹配。 |
| 强拒绝 | 存在 `operation=REJECT`、`sentiment=negative`、`strength >= 0.8` 的观察 | `preference_score <= -0.8` 且观察目标命中 POI 支持字段时排除。 |
| 不想室外 | `hard_constraints` 含 `不想室外` | `indoor_outdoor == 室外` 时排除；`混合`不排除。 |
| 不想室内 | `hard_constraints` 含 `不想室内` | `indoor_outdoor == 室内` 时排除；`混合`不排除。 |
| 不想购物 | `hard_constraints` 含 `不想购物` | 活动类型为`购物逛街`、标签含`购物`或 `avoid_when` 含`不想购物`时排除。 |
| 回避条件命中 | 硬约束属于 POI schema 的闭合 `avoid_when` 集合 | 该约束经固定匹配命中 POI 的 `avoid_when` 时排除。 |

### 3.2 “高强度”规则的统一结论

当前 v0.1 **不因为 `physical_demand == 高` 就自动硬过滤**。`不想高强度`或`不想走太多路`只有在以下情况才会排除 POI：

- 用户形成满足阈值的强 `REJECT`，并命中该 POI；或
- 该表达是明确硬约束，并命中 POI 的 `avoid_when`。

其余体力相关表达，包括由 `tired`、`unwell` 推断出的“少走路”“避免高强度”，进入 Step 6 的 `score_need` 降权。这样可以避免仅凭情绪过度缩小候选集。

### 3.3 当前不能安全硬过滤的字段

- `budget_yuan` 是金额，POI 只有相对 `budget_score`，不能直接换算为淘汰阈值。
- `travel_date` 没有开放时间、天气或季节数据，不参与过滤。
- `dislikes` 是快捷负向标签，不等于不可妥协的硬约束。
- `neutral`、`unknown` 和疑问表达不触发排除。
- `implicit_needs` 默认属于软信号，不单独触发硬过滤；“至少一个室内休息点”等组合要求由 Step 7 处理。

## 4. Step 6 四因子排序公式

函数接口：

```python
rank_candidates(
    state: TravelState,
    candidates: list[dict[str, Any]],
) -> list[dict[str, Any]]
```

对每个候选 POI `p` 计算：

```text
score_total(p) = 0.30 × score_interest(p)
               + 0.30 × score_penalty(p)
               + 0.30 × score_need(p)
               + 0.10 × score_history(p)
```

| 因子 | 当前范围 | 含义 |
| --- | --- | --- |
| `score_interest` | `[0, 1]` | 当前兴趣快捷标签与 POI 的匹配程度。 |
| `score_penalty` | `[-1, 0]` | 当前厌恶快捷标签造成的软惩罚。 |
| `score_need` | `[0, 1]` | 隐性需求与 POI 量化属性的匹配程度。 |
| `score_history` | `[-0.3, 0.3]` | 历史观察日志提供的小幅修正。 |

`score_total` 是排序分，不是概率。代码按总分降序排列，相同分数保持输入顺序。

### 4.1 兴趣分

对每个 `state.interests` 项：

- 首次命中 POI 的 `name`、`category`、`activity_type`、`indoor_outdoor` 或 `tags` 时加 `1.0`；因此“室内/室外”可直接匹配结构化室内外属性；
- 如果未发生直接字段命中，但兴趣为“放松”“放松休闲”“休息友好”“少累”或“低体力”，使用 `0.55 × (1 - physical_demand_score) + 0.45 × rest_score` 作为该兴趣项贡献；
- 如果未发生直接字段命中，但兴趣为“人少”或“低拥挤”，使用 `1 - crowd_level_score` 作为该兴趣项贡献；
- 如果兴趣字符串命中 `suitable_emotions`，额外加 `0.5`；
- 最后除以兴趣项总数，并裁剪到 `[0, 1]`；
- 没有兴趣时为 `0`。

形式化表示：

```text
score_interest = clamp(
    Σ(普通字段命中分 + suitable_emotions 命中分) / 兴趣项总数,
    0,
    1
)
```

通常兴趣使用中文 POI 词语，而 `suitable_emotions` 使用英文情绪标签，因此后者只是当前实现保留的兼容分支，不是独立情绪因子。

### 4.2 厌恶惩罚分

对每个 `state.dislikes` 项：

- 命中 POI 支持字段时减 `0.8`；
- 直接命中 `avoid_when` 时再减 `1.0`；
- 所有贡献除以厌恶项总数，并裁剪到 `[-1, 0]`；
- 没有厌恶项时为 `0`。

```text
score_penalty = clamp(
    Σ(-0.8 × 普通命中 - 1.0 × avoid_when命中) / 厌恶项总数,
    -1,
    0
)
```

该值本身为负数，因此在总公式中直接使用加号，不再额外写成“减去惩罚”。

### 4.3 隐性需求分

只计算当前代码能够映射到 POI 字段的需求。参与计算的需求按首次出现顺序去重，由 `explicit_needs + 当前情绪需求 + hard_constraints` 组成；`implicit_needs` 是前两类需求的兼容视图：

```text
score_need = Σ(need_score(n,p) × weight(n)) / Σweight(n)
```

如果当前 `emotion.label` 对该需求有明确映射权重，则使用 `emotion_label_system.md` 对应权重；否则使用 `1.0`。无法计算的需求跳过；没有可计算需求时为 `0`。

| 隐性需求 | 当前 `need_score` |
| --- | --- |
| `少走路`、`低步行`、`避免高强度`、`不想高强度`、`低强度`、`少累` | `1 - physical_demand_score` |
| `慢节奏`、`方便休息` | `rest_score` |
| `多休息点` | `min(rest_score × 1.2, 1)` |
| `休息友好`、`放松`、`放松休闲` | `0.55 × (1 - physical_demand_score) + 0.45 × rest_score` |
| `至少一个室内休息点` | 室内 POI 使用上述放松综合分；非室内 POI 为 `0`。Step 7 另负责组合层面的至少一个约束。 |
| `丰富体验` | 命中`地标`或`经典`为 `0.8`，否则 `0` |
| `新鲜感`、`探索性` | 命中对应标签为 `0.7`，否则 `0.3` |
| `确定`、`稳妥`、`确定性高`、`稳妥安排` | `0.6 × rest_score + 0.4 × (1-crowd_level_score)` |
| `低拥挤` | `1 - crowd_level_score` |
| `信息充分` | 自然景观、人文历史、博物馆展馆为 `0.7`，其他为 `0.3` |
| `少踩坑` | `0.5 × rest_score + 0.5 × (1-crowd_level_score)` |
| `简化决策` | `0`，该需求应主要影响输出策略 |
| `低压力` | `0.5 × rest_score + 0.5 × (1-budget_score)` |
| `安静` | 命中`安静`为 `0.8`，否则 `(1-crowd_level_score) × 0.5` |
| `历史文化`、`文化信息` | 人文历史或博物馆展馆为 `0.8`，否则 `0.1` |
| `城市记忆` | 人文历史或命中`怀旧`为 `0.8`，否则 `0.2` |
| `适合拍照` | 命中对应标签为 `0.8`，否则 `0.2` |
| `纪念意义` | 人文历史或命中`纪念`为 `0.8`，否则 `0.2` |
| `保持方向`、`保持当前方向` | 固定 `0.5` |
| `确认风险` | `0.5 × (1-crowd_level_score) + 0.5 × information_score` |
| `预算可控` | `1 - budget_score` |
| `可多安排`、`不折腾` | `1 - time_cost_score` |
| `高活动量可接受` | `physical_demand_score` |

当前模型已经用 `explicit_needs` 和 `emotion_inferred_needs` 区分两类来源，主情绪变化时旧情绪需求会被替换。明确的慢节奏或休息约束还会抑制当前情绪映射中冲突的“可多安排”“高活动量可接受”，但保留情绪标签本身。每条需求仍只是字符串，尚不能记录来源轮次、证据、置信度或有效期。排序器只在需求与当前主情绪精确对应时使用该情绪权重，其余可识别需求与约束使用 `1.0`。

### 4.4 历史观察分

当前 v0.1 使用 `soft_preferences` 中的**全部观察**，不排除每个 target 的最新一条：

```text
contribution(o,p)
  = preference_score(o) × o.strength × 0.3 × M(o.target,p)

score_history(p)
  = Σ contribution(o,p) / len(state.soft_preferences)
```

其中：

```text
preference_score(o) = +strength  positive
                    = -strength  negative
                    = 0          neutral / unknown
```

因此当前正负明确观察的实际贡献与 `strength²` 成正比，例如强度 `0.8` 的正向命中贡献为 `0.8 × 0.8 × 0.3 = 0.192`。分母是全部历史日志条数，而不是命中条数，所以日志越长，单条观察的修正越弱。

这是当前已测试实现，不代表已经证明“强度平方”最合理。正式实验前后应结合结果决定是否改为只乘一次强度、是否只保留每个 target 的最新明确观察，以及是否按命中条数归一化；任何调整都必须同时修改代码、测试和本文档。

## 5. 排序输出结构

排序器不会修改输入 POI，而是在每个返回副本中增加 `_ranking`：

```text
_ranking:
  score_total
  score_interest
  score_penalty
  score_need
  score_history
  matched_reasons
  penalty_reasons
```

`matched_reasons` 包含兴趣、隐性需求和正向历史命中；`penalty_reasons` 包含厌恶和负向历史命中。所有分数保留六位小数。

## 6. 已验证案例

当前测试已覆盖默认排序、海边兴趣、室内外属性、放松综合分、排队禁忌、疲惫状态、情绪消融、兴趣与厌恶并存、历史偏好、空候选、输出字段和输入不变性。

已运行的 tired 机制案例使用：

```text
interests = ["海边"]
dislikes = ["排队"]
emotion = tired
implicit_needs = ["少走路", "慢节奏", "多休息点"]
```

情绪版中，渔人码头从无情绪版第 5 名升至第 1 名；民主广场咖啡街从第 16 名升至第 6 名。两版 Top 5 集合相同，但内部顺序发生变化。这只能证明情绪需求已进入排序，不能据此声称实验假设 H1 已经得到支持。

## 7. 当前限制与重新评估条件

1. 权重 `0.30/0.30/0.30/0.10` 为人工初始值，尚未实验调优。
2. 历史偏好存在强度平方和按全部日志平均的效应。
3. 需求已经区分显式与当前情绪来源，但仍缺少逐条来源轮次、证据、置信度和有效期。
4. `suitable_emotions` 不作为独立排序因子，避免与隐性需求重复放大。
5. 数值预算、天气、开放时间、交通距离和真实排队时间没有足够字段支持。
6. 当前 Step 7 只增加最小组合约束和会话内局部替换，不包含交通路线优化或完整行程规划。

完成 O1-O5 离线实验后，若多数案例没有产生预期方向变化，应优先重新评估需求映射、四因子权重和历史分公式，而不是把不符合假设的结果解释成实验成功。
