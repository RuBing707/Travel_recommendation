# POI 数据结构设计

本文档定义第一版大连一日游 POI 数据模型。任务目标是支撑后续 Step 5 候选过滤和 Step 6 情绪感知排序。当前只做数据 schema 与手工标注，不实现推荐代码。

## 1. 设计原则

1. 字段必须能和 `TravelState` 中的 `interests`、`dislikes`、`implicit_needs`、`hard_constraints` 对接。
2. 枚举字段使用闭合集合，第一版只支持本文列出的值，不使用自由文本和“其他”兜底。
3. 每个 POI 所有字段都必须填写，不允许 `null`、空字符串或空列表。
4. 第一版只覆盖大连核心一日游场景，后续扩展多城市时再增加枚举。

## 2. POI 字段定义

| 字段名 | 类型 | 必填 | 示例 | 用途 |
| --- | --- | --- | --- | --- |
| `id` | `str` | 是 | `"dl_001"` | POI 稳定唯一标识。 |
| `name` | `str` | 是 | `"星海广场"` | 展示名称。 |
| `city` | `str` | 是 | `"大连"` | 当前仅支持 `"大连"`。 |
| `category` | `str` | 是 | `"自然景观"` | 一级类别，用于兴趣匹配和覆盖多样性。 |
| `activity_type` | `str` | 是 | `"步行观光"` | 用户在该 POI 的主要活动方式。 |
| `indoor_outdoor` | `str` | 是 | `"室外"` | 区分室内、室外和混合空间。 |
| `physical_demand` | `str` | 是 | `"中"` | 体力和步行负担。 |
| `physical_demand_score` | `float` | 是 | `0.55` | 体力负担量化值，范围 0 到 1，越高越累。 |
| `crowd_level` | `str` | 是 | `"高"` | 常见拥挤程度。 |
| `crowd_level_score` | `float` | 是 | `0.85` | 拥挤和排队压力量化值，范围 0 到 1，越高越拥挤。 |
| `budget_level` | `str` | 是 | `"免费"` | 游览成本等级，不含餐饮购物。 |
| `budget_score` | `float` | 是 | `0.0` | 成本压力量化值，范围 0 到 1，越高越贵。 |
| `duration_minutes` | `int` | 是 | `60` | 建议停留时长，必须大于 0。 |
| `time_cost_score` | `float` | 是 | `0.33` | 时间占用量化值，范围 0 到 1，越高越耗时。 |
| `rest_score` | `float` | 是 | `0.7` | 休息友好度，范围 0 到 1，越高越适合坐下、避晒或慢节奏停留。 |
| `tags` | `list[str]` | 是 | `["适合拍照", "地标"]` | 体验标签，用于匹配兴趣、禁忌和隐性需求。 |
| `suitable_emotions` | `list[str]` | 是 | `["excited", "curious"]` | 较适合的情绪状态标签。 |
| `avoid_when` | `list[str]` | 是 | `["怕晒", "不想排队"]` | 明显不适合的用户状态或禁忌。 |
| `description` | `str` | 是 | `"大连代表性城市广场与海滨地标"` | 简短事实描述，用于解释生成。 |

## 3. 闭合枚举

### category

当前仅支持以下 6 种：

- `自然景观`
- `人文历史`
- `主题乐园`
- `商业街区`
- `博物馆展馆`
- `美食休闲`

### activity_type

当前仅支持以下 8 种：

- `步行观光`
- `海滨散步`
- `室内参观`
- `动物观赏`
- `游乐体验`
- `购物逛街`
- `餐饮休息`
- `文化参观`

### indoor_outdoor

当前仅支持以下 3 种：

- `室内`
- `室外`
- `混合`

### physical_demand

当前仅支持以下 3 种：

- `低`
- `中`
- `高`

### crowd_level

当前仅支持以下 3 种：

- `低`
- `中`
- `高`

### budget_level

当前仅支持以下 4 种：

- `免费`
- `低`
- `中`
- `高`

### tags

当前仅支持以下 24 种：

- `地标`
- `适合拍照`
- `海景`
- `亲子`
- `安静`
- `热闹`
- `室内`
- `室外`
- `历史文化`
- `自然风光`
- `咖啡休息`
- `美食`
- `购物`
- `低步行`
- `高步行`
- `慢节奏`
- `新鲜感`
- `浪漫`
- `科普`
- `避晒`
- `雨天友好`
- `免费`
- `夜景`
- `排队风险`

### suitable_emotions

当前仅支持 `docs/design/emotion_label_system.md` 中保留的情绪/状态标签集合。偏好类、场景类和约束类标签不应写入该字段，例如 `romantic`、`budget_conscious`、`family_oriented`、`independent`、`trend_following` 不再作为 POI 的 `suitable_emotions`。

### avoid_when

当前仅支持以下 12 种：

- `怕晒`
- `不想排队`
- `不想走太多路`
- `想安静`
- `怕拥挤`
- `预算紧张`
- `怕无聊`
- `不适合雨天`
- `不想室外`
- `不想室内`
- `不想购物`
- `不想高强度`

## 4. 字段与用户偏好的匹配规则

| 用户状态字段 | POI 字段 | 第一版匹配规则 |
| --- | --- | --- |
| `interests` | `name` / `category` / `activity_type` / `tags` | 命中任一字段则记为正向匹配。 |
| `dislikes` | `name` / `category` / `activity_type` / `tags` / `avoid_when` | 命中明显禁忌时过滤或降权；强负向词优先过滤。 |
| `implicit_needs` 含 `少走路` | `physical_demand` / `tags` | `physical_demand="高"` 降权；含 `低步行` 加分。 |
| `implicit_needs` 含 `慢节奏` | `tags` / `duration_minutes` | 含 `慢节奏` 或可坐下休息的 POI 加分。 |
| `implicit_needs` 含 `多休息点` | `activity_type` / `tags` | `餐饮休息`、`咖啡休息` 加分。 |
| `implicit_needs` 含 `低拥挤` | `crowd_level` | `低` 加分，`高` 降权。 |
| `implicit_needs` 含 `确定性高` | `tags` / `category` | 地标、博物馆展馆等信息明确的 POI 加分。 |
| `implicit_needs` 含 `避晒` | `indoor_outdoor` / `tags` | `室内`、`混合`、含 `避晒` 加分；纯室外降权。 |
| `hard_constraints` 含预算限制 | `budget_level` | 第一版只做粗粒度过滤：预算紧张时优先免费和低预算。 |
| `emotion.label` | `suitable_emotions` | 当前情绪命中时加解释理由；排序权重由后续排序公式文档确定。 |

## 5. 量化分数字段

第一版采用“可读枚举 + 量化分数”的双轨制。枚举值便于人工检查和报告展示，分数字段便于后续排序、过滤和一日多景点组合。

### 分数含义

| 字段 | 范围 | 方向 | 用途 |
| --- | --- | --- | --- |
| `physical_demand_score` | `0.0-1.0` | 越高越累 | 计算一日总步行/体力负担；疲惫、身体不适时降权。 |
| `crowd_level_score` | `0.0-1.0` | 越高越拥挤 | 焦虑、怕排队、想安静时降权。 |
| `budget_score` | `0.0-1.0` | 越高越贵 | 预算紧张时过滤或降权。 |
| `time_cost_score` | `0.0-1.0` | 越高越耗时 | 组合多个 POI 时控制总时间。 |
| `rest_score` | `0.0-1.0` | 越高越适合休息 | 疲惫、放松、慢节奏需求时加分。 |

### 初始打分标准

这些分数是第一版人工标注值，不是论文实验结论。后续可以通过用户反馈或实验调优。

| 字段 | 低值参考 | 中值参考 | 高值参考 |
| --- | --- | --- | --- |
| `physical_demand_score` | `0.1-0.3`：室内、低步行、可坐下 | `0.4-0.6`：常规逛街或短距离步行 | `0.7-1.0`：长距离步行、上下坡、长时间游览 |
| `crowd_level_score` | `0.1-0.3`：通常人少、安静 | `0.4-0.6`：常规人流 | `0.7-1.0`：热门、排队风险高 |
| `budget_score` | `0.0`：免费 | `0.25`：低成本 | `0.55`：中等成本；`0.9`：高成本门票或消费压力 |
| `time_cost_score` | `0.2-0.4`：40 到 70 分钟 | `0.45-0.65`：80 到 100 分钟 | `0.8-1.0`：150 到 180 分钟 |
| `rest_score` | `0.1-0.3`：高强度、难休息 | `0.4-0.6`：可短暂停留 | `0.7-1.0`：咖啡、室内展馆、餐饮休息、慢节奏友好 |

### 一日多景点组合中的使用方式

后续 Step 7 如果要安排一整天多个景点，可以先使用以下聚合值：

```text
total_duration_minutes = sum(poi.duration_minutes)
total_physical_demand = sum(poi.physical_demand_score)
average_crowd_pressure = average(poi.crowd_level_score)
average_budget_pressure = average(poi.budget_score)
average_rest_score = average(poi.rest_score)
```

示例规则：

- 用户 `tired` 或 `unwell`：限制 `total_physical_demand`，提高 `rest_score` 高的 POI 权重。
- 用户 `anxious` 或 `apprehensive`：降低 `crowd_level_score` 高的 POI 权重。
- 用户预算有限：降低 `budget_score` 高的 POI 权重。
- 用户 `energetic`：可放宽 `total_physical_demand` 和 `total_duration_minutes`。

## 6. 与论文知识图谱结构的关系

DTCRSKG 论文中的 POI 表示更接近知识图谱三元组，例如：

```text
(星海广场, category, 自然景观)
(星海广场, activity_type, 步行观光)
(星海广场, physical_demand, 高)
(星海广场, tag, 适合拍照)
```

当前项目没有直接采用完整知识图谱存储，而是使用更适合小规模原型的扁平 JSON。该结构与三元组并不冲突，因为每个字段都可以无损转换成三元组：

| JSON 字段 | 三元组关系 |
| --- | --- |
| `category` | `(poi, category, value)` |
| `activity_type` | `(poi, activity_type, value)` |
| `physical_demand` | `(poi, physical_demand, value)` |
| `crowd_level` | `(poi, crowd_level, value)` |
| `tags[]` | `(poi, tag, value)` |
| `suitable_emotions[]` | `(poi, suitable_for_emotion, value)` |
| `avoid_when[]` | `(poi, avoid_when, value)` |

因此，第一版保留扁平 JSON，后续若扩展为知识图谱，可以由当前数据自动生成三元组，不需要重做 POI 标注。

## 7. 手工数据位置

20 个大连 POI 标注在：

`data/pois/dalian_pois.json`

该文件覆盖 6 种 `category`，并覆盖 `physical_demand` 与 `crowd_level` 的高、中、低三档。每个 POI 均包含上述 5 个量化分数字段。
