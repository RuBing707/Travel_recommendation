# TravelState 数据结构设计

本文档描述状态追踪模块中已经实现的数据模型。内容以当前代码
`backend/travel_recommender/models/state.py` 为准，重点说明数据结构和校验规则；完整流水线实现状态见 `docs/design/pipeline.md`。

## 1. TravelState 的作用

`TravelState` 是多轮旅游对话中的持久用户状态，用来保存用户在多轮表达中逐步透露的旅行条件、偏好、情绪和待确认信息。

当前项目第一版只支持“大连单城市一日游”，因此 `TravelState` 在模型层已经限制：

- `city` 只能是 `大连`。
- `duration_days` 只能是 `1`。

它的定位是状态更新、约束检查、POI 过滤、排序和共情回复的结构化输入。当前已实现 DeepSeek 自动抽取、`update_state`、过滤、排序和简单行程草案；简单草案不等同于包含交通与营业时间的完整行程规划。POI 过滤与排序规则见 `docs/design/ranking_formula.md`。

## 2. TravelState 字段说明

| 字段名 | 类型 | 是否必填 | 默认值 | 示例 | 用途 |
| --- | --- | --- | --- | --- | --- |
| `city` | `str` | 否 | `"大连"` | `"大连"` | 目的地城市。当前原型只允许大连，传入其他城市会校验失败。 |
| `travel_date` | `str \| None` | 否 | `None` | `"周六"`、`"2026-07-05"` | 用户计划出行日期。当前只保存文本，不解析日期。 |
| `duration_days` | `int` | 否 | `1` | `1` | 出游天数。当前原型只允许一日游，不能传入 `2` 或更多。 |
| `budget_yuan` | `int \| None` | 否 | `None` | `500` | 总预算，单位为人民币元。必须大于等于 0。 |
| `companions` | `list[str]` | 否 | `[]` | `["朋友"]` | 同行人，例如朋友、对象、家人。列表会去除空字符串和重复项。 |
| `interests` | `list[str]` | 否 | `[]` | `["海边", "咖啡"]` | 当前聚合后的正向浅层快捷标签，便于快速查看用户兴趣。列表会去除空字符串和重复项。 |
| `dislikes` | `list[str]` | 否 | `[]` | `["排队", "太晒"]` | 当前聚合后的负向浅层快捷标签，便于快速查看用户禁忌。列表会去除空字符串和重复项。 |
| `hard_constraints` | `list[str]` | 否 | `[]` | `["预算不超过500元"]` | 后续过滤和校验需要保留的硬约束。列表会去除空字符串和重复项。 |
| `soft_preferences` | `list[PreferenceObservation]` | 否 | `[]` | 见 PreferenceObservation 示例 | 历史观察日志，保存偏好目标、证据、情绪、强度和操作，不等同于当前聚合偏好。 |
| `emotion` | `EmotionState \| None` | 否 | `None` | `EmotionState(label="tired")` | 当前主情绪状态。新明确情绪会覆盖旧主情绪。 |
| `implicit_needs` | `list[str]` | 否 | `[]` | `["少走路", "慢节奏"]` | 兼容读取视图，始终由 `explicit_needs + emotion_inferred_needs` 去重合并得到，不再作为独立事实源直接永久累积。 |
| `explicit_needs` | `list[str]` | 否 | `[]` | `["人少", "至少一个室内休息点"]` | 用户明确表达且可安全保留的体验需求。情绪改变时不会被误删。 |
| `emotion_inferred_needs` | `list[str]` | 否 | `[]` | `["少走路", "慢节奏"]` | 只由当前主情绪推断的需求。主情绪改变时由 `update_state` 替换，旧情绪需求不会继续残留。 |
| `missing_slots` | `list[str]` | 否 | `[]` | `["出行日期", "预算"]` | 仍需追问的信息。Step 4 会根据日期、预算和同行人重新计算。 |
| `conflicts` | `list[str]` | 否 | `[]` | `["疲惫状态下高强度活动可能不合适"]` | Step 4 按当前固定规则检测到的范围或活动冲突。 |
| `turn_count` | `int` | 否 | `0` | `3` | 已处理的用户轮次数。必须大于等于 0。 |

示例：

```python
TravelState(
    city="大连",
    travel_date="周六",
    duration_days=1,
    budget_yuan=500,
    companions=["朋友"],
    interests=["海边", "咖啡"],
    dislikes=["排队"],
    emotion=EmotionState(label="tired", inferred_needs=["少走路", "慢节奏"]),
)
```

## 3. 硬槽位与软偏好的区别

硬槽位是后续推荐和校验中更接近“条件”的信息，通常具有明确边界，适合直接用于过滤或约束判断。当前模型中的硬槽位主要包括：

- `city`
- `travel_date`
- `duration_days`
- `budget_yuan`
- `companions`
- `hard_constraints`
- 部分明确禁忌可记录在 `dislikes`

软偏好是用户表达出的倾向、态度或体验需求，不一定能直接过滤 POI，但会影响后续排序、解释和共情回复。当前模型中的软偏好主要包括：

- `interests`
- `dislikes`
- `soft_preferences`
- `emotion`
- `implicit_needs`
- `explicit_needs`
- `emotion_inferred_needs`

其中，`interests` 和 `dislikes` 是当前聚合后的浅层快捷标签，只保留目标名称，便于状态展示和简单规则读取；`soft_preferences` 是历史观察日志，保留每次偏好表达的证据、情绪、强度和操作。后续如果需要计算当前聚合偏好，应从 `soft_preferences` 聚合得到，而不是把 `soft_preferences` 当成已经聚合好的偏好画像。

例如，“预算 500 元以内”更像硬槽位；“想安静一点”“不想太累”“喜欢海边氛围”更像软偏好或隐性需求。

## 4. EmotionState 字段说明

`EmotionState` 表示当前用户情绪及其旅行相关含义。

| 字段名 | 类型 | 是否必填 | 默认值 | 示例 | 用途 |
| --- | --- | --- | --- | --- | --- |
| `label` | `TourismEmotionLabel` | 是 | 无 | `"tired"` | 主情绪标签。允许集合以 `docs/design/emotion_label_system.md` 中保留的 18 个情绪/状态标签为准；代码会去掉前后空格并转为小写。 |
| `confidence` | `float` | 否 | `1.0` | `0.8` | 情绪识别置信度，范围为 0 到 1。 |
| `intensity` | `float` | 否 | `0.5` | `0.7` | 情绪强度，范围为 0 到 1。 |
| `evidence` | `str \| None` | 否 | `None` | `"最近有点累"` | 支持该情绪判断的原始短语或理由。 |
| `inferred_needs` | `list[str]` | 否 | `[]` | `["少走路", "慢节奏"]` | 从情绪推断出的旅行需求，会去除空字符串和重复项。 |

当前代码会把需求来源分开保存：`TurnExtraction.explicit_needs` 中的本轮明确体验条件累积到 `TravelState.explicit_needs`，当前情绪带来的需求进入 `emotion_inferred_needs`。`implicit_needs` 只是两者的兼容合并视图。用户主情绪从 `excited` 变为 `tired` 时，`update_state` 会替换情绪推断需求，同时保留明确需求。“慢节奏”“多休息点”等不可妥协表达还可同时保留在 `hard_constraints`，供 Step 6 和 Step 7 直接消费。

如果情绪标签没有变化，但新的明确约束与情绪推断需求冲突，也会应用最小覆盖规则。例如用户仍然很期待出行，却说“这个行程太累，别安排太满”，系统保留 `excited`，但从有效情绪需求中移除“可多安排”和“高活动量可接受”。这避免把语气情绪与行程强度偏好混为一谈。

这个最小实现解决了旧情绪需求永久残留的问题，但还没有为每条需求记录来源轮次、证据、置信度或有效期。

## 5. PreferenceObservation 字段说明

`PreferenceObservation` 表示一条实体级偏好或反馈。这里的实体可以是 POI、POI 类别，也可以是旅行特征。

| 字段名 | 类型 | 是否必填 | 默认值 | 示例 | 用途 |
| --- | --- | --- | --- | --- | --- |
| `target` | `str` | 是 | 无 | `"星海广场"`、`"海边"`、`"排队"` | 偏好或反馈指向的对象。代码会去掉前后空格。 |
| `operation` | `UpdateOperation` | 否 | `UpdateOperation.ADD` | `UpdateOperation.REJECT` | 表示这条观察希望如何影响状态。当前 `update_state` 已对列表字段和偏好日志实现部分保守语义。 |
| `sentiment` | `str` | 否 | `"positive"` | `"negative"` | 用户态度，只允许 `positive`、`negative`、`neutral`、`unknown`。 |
| `strength` | `float` | 否 | `0.5` | `0.9` | 偏好强度，范围为 0 到 1。当前 `preference_score()` 会用它将单条观察转换为 `[-1, 1]`；时间衰减和跨观察复杂聚合尚未实现。 |
| `source_text` | `str \| None` | 否 | `None` | `"星海广场会不会太晒"` | 这条观察来自的用户原文证据。 |
| `emotion` | `EmotionState \| None` | 否 | `None` | `EmotionState(label="apprehensive")` | 绑定到该实体的情绪，标签必须来自 `emotion_label_system.md` 中保留的情绪/状态集合。 |

`sentiment` 和 `strength` 会在当前 `preference_score` 中转换为 `[-1, 1]` 范围内的偏好分数，规则如下：

| `sentiment` | 分数规则 | 示例 |
| --- | --- | --- |
| `positive` | `+strength` | `strength=0.8` 时分数为 `0.8` |
| `negative` | `-strength` | `strength=0.7` 时分数为 `-0.7` |
| `neutral` | `0` | 不表达明确正负偏好 |
| `unknown` | `0` | 信息不足，暂不计入正负偏好 |

示例：

```python
PreferenceObservation(
    target="星海广场",
    operation=UpdateOperation.REJECT,
    sentiment="negative",
    strength=0.9,
    source_text="星海广场会不会太晒",
)
```

### 5.1 ItineraryAdjustment 字段说明

`ItineraryAdjustment` 表示用户针对当前已展示草案提出的一次局部编辑。它由 `TurnExtraction.itinerary_adjustments` 携带，并由交互式 CLI 把当前草案作为会话内临时上下文交给 Step 7；它不存入 `TravelState`，也不代表已实现完整路线规划。

| 字段名 | 类型 | 是否必填 | 默认值 | 示例 | 用途 |
| --- | --- | --- | --- | --- | --- |
| `action` | `Literal["replace", "remove", "add"]` | 是 | 无 | `"replace"` | 指定局部替换、删除或添加。 |
| `target_poi` | `str \| None` | 否 | `None` | `"中山广场"` | 当前草案中要替换或删除的 POI。 |
| `replacement_poi` | `str \| None` | 否 | `None` | `"莲花山观景台"` | 用户点名的新 POI。 |
| `replacement_requirements` | `list[str]` | 否 | `[]` | `["室内", "休息友好"]` | 用户没有点名地点时，新候选必须满足的属性。 |
| `count` | `int` | 否 | `1` | `1` | 要编辑的地点数量，当前限制为 1 到 3。 |
| `source_text` | `str \| None` | 否 | `None` | `"把中山广场换成室内休息点"` | 保留该编辑请求的原始证据。 |

## 6. UpdateOperation 操作含义

当前代码中的 `UpdateOperation` 实际包含以下枚举值：

| 枚举值 | 含义 | 当前状态 |
| --- | --- | --- |
| `SET` / `"set"` | 设置某个字段或值。可作为覆盖类操作的语义基础。 | 已定义枚举，当前 `update_state` 对单值字段有新值则覆盖，对列表字段合并。 |
| `ADD` / `"add"` | 添加新信息，例如新增兴趣、禁忌或偏好观察。 | 已定义枚举，`PreferenceObservation` 和 `TurnExtraction` 默认使用它，当前 `update_state` 支持。 |
| `REMOVE` / `"remove"` | 移除某个已有信息。 | 已定义枚举，当前 `update_state` 支持在列表字段和偏好日志中按本轮提供值移除。 |
| `CLEAR` / `"clear"` | 清空某类信息。 | 已定义枚举，当前 `update_state` 支持清空可清空字段，但不会清空 `city` 和 `duration_days` 为非法状态。 |
| `CONFIRM` / `"confirm"` | 确认已有信息。 | 已定义枚举，当前 `update_state` 按保守合并处理。 |
| `REJECT` / `"reject"` | 拒绝或负向反馈某个对象。 | 已定义枚举，当前 `update_state` 对列表字段按移除处理，对偏好观察仍追加日志。 |

用户提示中提到的 `add`、`strengthen`、`weaken`、`override` 与当前代码存在差异：

- `add`：当前已实现为 `UpdateOperation.ADD`。
- `strengthen`：当前代码中没有该枚举值，属于后续可能扩展；如果加入，可表示增强已有偏好强度。
- `weaken`：当前代码中没有该枚举值，属于后续可能扩展；如果加入，可表示降低已有偏好强度。
- `override`：当前代码中没有该枚举值，属于后续可能扩展；目前最接近的已实现枚举是 `SET`，但代码尚未实现覆盖逻辑。

因此，在当前实现里不能写入 `UpdateOperation.STRENGTHEN`、`UpdateOperation.WEAKEN` 或 `UpdateOperation.OVERRIDE`。

## 7. 多轮状态更新规则

当前代码已实现第一版 `update_state`。根据现有字段，状态更新模块当前遵循以下规则：

1. 单轮用户输入先被表示为 `TurnExtraction`，再合并进 `TravelState`。
2. `city` 只能是 `大连`；如果用户提出其他城市，应进入冲突或超范围处理，而不是直接写入状态。
3. `duration_days` 只能是 `1`；如果用户提出两日游或多日游，应进入冲突或超范围处理。
4. `budget_yuan`、`travel_date` 这类单值字段，后续可用最新明确表达覆盖旧值。
5. `companions`、`interests`、`dislikes`、`hard_constraints` 等列表字段，应合并、去空、去重。
6. `interests` 和 `dislikes` 应作为当前聚合后的浅层快捷标签维护；`soft_preferences` 应作为历史观察日志保留，不应简单压平成一个字符串列表。
7. `emotion` 表示当前主情绪，后续可由最新明确情绪覆盖旧情绪。
8. 显式需求槽位内容保存在 `explicit_needs`；当前主情绪的 `inferred_needs` 写入 `emotion_inferred_needs`。情绪改变时替换后者；明确慢节奏或休息约束也会抑制与之冲突的活动量需求。`implicit_needs` 随后重建为两类需求的合并视图。
9. `missing_slots` 和 `conflicts` 是显式存储字段，当前由 Step 4 `check_slots()` 原地重新计算。
10. `turn_count` 由 `update_state` 在每处理一轮后递增；模型仍校验其不能小于 0。

## 8. 可覆盖字段与需保留字段

适合覆盖的字段：

- `travel_date`：用户说“不是周六，是周日”时应覆盖。
- `budget_yuan`：用户说“预算改成 800”时应覆盖。
- `emotion`：用户即时情绪可能变化，新的明确情绪可覆盖旧主情绪。
- `missing_slots`：追问后补齐的信息应从缺失列表中移除。
- `conflicts`：冲突被澄清后应更新或移除。

应保留或累积的字段：

- `companions`：除非用户明确修改或清除，否则应保留。
- `interests`：当前聚合后的正向浅层快捷标签应保留，除非用户明确撤销或新的聚合规则重算。
- `dislikes`：当前聚合后的负向浅层快捷标签应保留，除非用户明确撤销或新的聚合规则重算。
- `hard_constraints`：硬约束应保留，除非用户明确修改或撤销。
- `soft_preferences`：实体级观察日志应保留历史证据，尤其要区分正向、负向和不确定反馈。
- `explicit_needs`：明确需求默认保留，除非用户明确撤销或清空。
- `emotion_inferred_needs`：只保留当前主情绪对应的需求，主情绪改变时覆盖。
- `implicit_needs`：由前两者派生，不应被当作第三份独立历史记录。

## 9. 暂未实现的功能

以下内容符合项目方向，但当前代码尚未实现：

- 更复杂的缺失槽位、阻塞级别和追问优先级判断。
- 时间衰减：例如较早表达的轻微偏好随轮次降低权重。
- 向量累积：例如将“安静”“氛围感”“放松”等语义偏好累积为向量表示。
- 带时间权重的偏好聚合：根据历史观察、强度、轮次和最近性生成当前偏好画像。
- `strength` 的增强、削弱或聚合计算。
- `strengthen`、`weaken`、`override` 这三个更新操作枚举。
- RAG、地图、实时天气、前端和包含交通路线、营业时间的完整行程规划。
- 对局部行程编辑进行跨轮持久化；当前草案只保存在交互式 CLI 的运行内存中。
- 每条明确需求和情绪推断需求的轮次、证据、置信度与有效期追踪。

## 10. 五轮对话状态变化示例

以下示例是基于现有字段和第一版 `update_state` 的状态记录示意。五轮固定演示脚本仍手工构造 `TurnExtraction`，以便脱离网络复现；交互式 CLI 已接入 DeepSeek 自动抽取。

### 初始状态

```python
TravelState()
```

关键状态：

- `city = "大连"`
- `duration_days = 1`
- `turn_count = 0`
- 其他字段为空或 `None`

### 第 1 轮

用户：“我周六想在大连玩一天。”

可能的状态变化：

- `travel_date` 设为 `"周六"`
- `duration_days` 保持 `1`
- `turn_count` 变为 `1`

状态片段：

```python
TravelState(
    city="大连",
    travel_date="周六",
    duration_days=1,
    turn_count=1,
)
```

### 第 2 轮

用户：“和朋友一起，预算大概 500。”

可能的状态变化：

- `companions` 添加 `"朋友"`
- `budget_yuan` 设为 `500`
- `turn_count` 变为 `2`

状态片段：

```python
TravelState(
    travel_date="周六",
    budget_yuan=500,
    companions=["朋友"],
    turn_count=2,
)
```

### 第 3 轮

用户：“最近有点累，不想走太多路。”

可能的状态变化：

- `emotion` 设为 `EmotionState(label="tired", evidence="最近有点累", inferred_needs=["少走路", "慢节奏"])`
- `emotion_inferred_needs` 设为 `"少走路"` 和 `"慢节奏"`
- `implicit_needs` 兼容视图自动包含这两个需求
- `dislikes` 可添加 `"走太多路"`
- `turn_count` 变为 `3`

状态片段：

```python
TravelState(
    emotion=EmotionState(
        label="tired",
        evidence="最近有点累",
        inferred_needs=["少走路", "慢节奏"],
    ),
    emotion_inferred_needs=["少走路", "慢节奏"],
    implicit_needs=["少走路", "慢节奏"],
    dislikes=["走太多路"],
    turn_count=3,
)
```

### 第 4 轮

用户：“想看看海边，也想找个咖啡馆坐坐。”

可能的状态变化：

- `interests` 添加 `"海边"` 和 `"咖啡馆"`
- `soft_preferences` 添加两个 `PreferenceObservation`
- `turn_count` 变为 `4`

状态片段：

```python
TravelState(
    interests=["海边", "咖啡馆"],
    soft_preferences=[
        PreferenceObservation(target="海边", sentiment="positive", strength=0.5),
        PreferenceObservation(target="咖啡馆", sentiment="positive", strength=0.5),
    ],
    turn_count=4,
)
```

### 第 5 轮

用户：“星海广场会不会太晒？我不太想暴晒排队。”

可能的状态变化：

- `soft_preferences` 添加对 `"暴晒"` 和 `"排队"` 的明确负向观察。
- `soft_preferences` 可添加对 `"星海广场"` 的待确认观察，`sentiment` 使用 `"unknown"` 或 `"neutral"`。
- `dislikes` 添加 `"暴晒"` 和 `"排队"`。
- 不直接使用 `REJECT` 表示拒绝 `"星海广场"`，因为用户是在询问风险，并未明确说“不去星海广场”。
- `turn_count` 变为 `5`。

状态片段：

```python
TravelState(
    dislikes=["走太多路", "暴晒", "排队"],
    implicit_needs=["少走路", "慢节奏"],
    soft_preferences=[
        PreferenceObservation(
            target="暴晒",
            operation=UpdateOperation.ADD,
            sentiment="negative",
            strength=0.9,
            source_text="星海广场会不会太晒？我不太想暴晒排队。",
        ),
        PreferenceObservation(
            target="排队",
            operation=UpdateOperation.ADD,
            sentiment="negative",
            strength=0.9,
            source_text="星海广场会不会太晒？我不太想暴晒排队。",
        ),
        PreferenceObservation(
            target="星海广场",
            operation=UpdateOperation.ADD,
            sentiment="unknown",
            strength=0.0,
            source_text="星海广场会不会太晒？",
        )
    ],
    turn_count=5,
)
```

## 11. 长期方案

当前模型适合第一周的数据结构设计和状态追踪原型。长期如果要支撑更稳定的推荐、排序和解释，可以逐步演进为以下结构：

1. 将 `soft_preferences` 明确改名或拆分为 `preference_observations`，专门保存历史观察日志，包括原文证据、情绪、强度、操作和轮次。
2. 新增 `preference_profile`，作为当前聚合偏好画像，由 `preference_observations` 计算得到，包含每个目标的 `[-1, 1]` 偏好分数。
3. 将 `hard_constraints` 从 `list[str]` 演进为结构化硬约束，例如字段、操作符、值和单位，便于后续直接用于 POI 过滤。
4. 拆分操作枚举：槽位操作可使用 `set`、`clear`、`confirm`；偏好操作可使用 `add`、`strengthen`、`weaken`、`reject`、`remove`、`override`。
5. 在现有 `explicit_needs` / `emotion_inferred_needs` 来源分离基础上，引入可追踪需求条目，进一步记录来源轮次、证据、置信度和是否仍活跃。
6. 增加带时间权重的偏好聚合，根据历史观察、强度、最近性和用户明确撤销信息，生成当前有效偏好。

## 12. 当前代码与设计需求的冲突或待确认点

1. 用户提示要求说明 `strengthen`、`weaken`、`override`，但当前 `UpdateOperation` 枚举没有这三个值。当前实际枚举是 `set`、`add`、`remove`、`clear`、`confirm`、`reject`。
2. 当前已实现第一版 `update_state`、Step 2 DeepSeek 自动抽取和 Step 4 固定规则检查，但复杂冲突推理与自适应追问策略仍未实现。
3. `TurnExtraction.travel_date` 和 `TravelState.travel_date` 当前都是字符串或空值，没有日期解析和时区处理。
4. `EmotionState.label` 当前已限制为 `emotion_label_system.md` 中保留的 18 个情绪/状态标签；偏好、场景和约束类表达不应写入该字段。
5. `PreferenceObservation.sentiment` 已限制为 `positive`、`negative`、`neutral`、`unknown`；当前 `preference_score` 已实现 `[-1, 1]` 分数转换，但尚未实现复杂聚合、时间衰减或向量聚合。
6. 当前模型支持 `hard_constraints` 字符串列表，但尚未定义结构化硬约束类型，例如开放时间、最大步行距离或交通方式。
7. `soft_preferences` 当前字段名容易被理解为“当前聚合偏好”，但本文按低风险方案明确其语义为历史观察日志；长期可考虑改名为 `preference_observations`。
8. `ItineraryAdjustment` 解决的是当前 CLI 会话中的局部草案编辑，不进入 `TravelState`；程序退出后不会恢复上一份草案。
