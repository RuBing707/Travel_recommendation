# 系统流水线设计

本文档描述第一版“无训练的共情式旅游对话推荐系统”的 8 步流水线。当前项目范围限定为大连单城市一日游，不实现训练、微调、实时天气、地图、完整 RAG、前端或完整行程规划。

## 总体数据流

文字版数据流如下：

1. Step 1 用户输入 `user_utterance: str`
2. Step 2 LLM 结构化抽取输出 `TurnExtraction`
3. Step 3 Python 状态更新输出 `TravelState`
4. Step 4 Python 槽位与冲突检查输出更新后的 `missing_slots` 和 `conflicts`
5. Step 5 Python POI 过滤输出 `candidate_pois: list[POI]`
6. Step 6 Python 混合排序输出 `ranked_pois: list[RankedPOI]`
7. Step 7 Python 简单行程组织输出 `itinerary: ItineraryDraft`
8. Step 8 LLM 共情回复生成输出 `assistant_message: str`

当前已实现并测试 Step 2 DeepSeek 结构化抽取、Step 3 状态更新、Step 4 槽位与冲突检查、POI 加载、Step 5 硬过滤、Step 6 混合排序、Step 7 简单行程草案和 Step 8 DeepSeek 共情回复。`scripts/demo_full_pipeline.py` 继续作为无网络、可复现的固定演示，其中 Step 2 使用手工 `TurnExtraction`、Step 8 使用确定性模板；`scripts/demo_interactive.py` 才是需要 `DEEPSEEK_API_KEY` 的真实交互入口。LLM 接入、失败降级、局部草案编辑和需求来源分离已通过离线测试；第四次真实案例推动的修复尚待使用相同话术在线重放，不能据此声称在线质量稳定。

### 当前命令行演示

`scripts/demo_full_pipeline.py` 使用三轮固定对话运行当前完整原型：

```text
固定用户话语
  → 手工 TurnExtraction
  → update_state
  → check_slots
  → load_pois / filter_candidates
  → rank_candidates
  → build_itinerary
  → 确定性终端回复
```

脚本还会深复制最终状态，清空 `emotion` 与 `implicit_needs`，重新执行过滤、排序和行程组织，并打印两版 Top 5 集合替换、名次变化、平均休息友好度和平均体力消耗。该输出是单个 tired 案例的机制演示，不等于 O1-O5 正式实验或用户评估结果。

### 当前 DeepSeek 交互演示

`scripts/demo_interactive.py` 循环读取用户输入，调用 DeepSeek 完成 Step 2 和 Step 8，并复用同一套 Step 3-7 Python 服务。密钥只从 `DEEPSEEK_API_KEY` 环境变量读取；缺少密钥时脚本提示后退出。抽取失败时使用最小 `TurnExtraction`，回复失败时使用确定性模板，不把 LLM 失败扩散到状态、过滤和排序逻辑。只要仍有 `missing_slots`，CLI 就暂停 Step 5-8 并使用确定性模板追问，不提前展示低信息量推荐。脚本会额外打印本轮抽取的兴趣、禁忌、硬约束、明确需求、偏好观察和行程调整，并在进程内保存当前草案供下一轮局部替换；该草案不会跨程序运行持久化。

## Step 1 用户输入

### 输入数据结构

| 字段 | 类型 | 来源 | 说明 |
| --- | --- | --- | --- |
| `session_id` | `str` | 系统 | 对话会话标识。第一版脚本 demo 可使用固定值。 |
| `user_utterance` | `str` | 用户 | 当前轮用户自然语言输入。 |
| `state` | `TravelState` | 系统 | 当前多轮持久状态。首轮默认为 `TravelState()`。 |

### 输出数据结构

| 字段 | 类型 | 去向 | 说明 |
| --- | --- | --- | --- |
| `utterance` | `str` | Step 2 | 原样传给 LLM 抽取。 |
| `current_state` | `TravelState` | Step 2/3 | 为 LLM 提供上下文，也作为 Step 3 的旧状态。 |

### 职责边界

做：

- 接收用户当前轮输入。
- 保留原文，供后续证据追踪使用。

不做：

- 不判断情绪。
- 不直接修改 `TravelState`。
- 不直接生成推荐结果。

### 技术选型

普通输入层或脚本函数。第一版可用命令行或测试脚本模拟。

### 失败模式与降级

- 输入为空：不进入后续推荐流程，返回简短追问，例如“你可以先告诉我想什么时候去大连玩。”
- 输入过长：第一版截断到 prompt 可接受长度，同时保留完整原文到日志的方案预留，不在当前实现中写日志系统。

## Step 2 LLM 结构化抽取

**实现状态：已实现并完成离线 mock 测试。** 当前接口为 `services/llm_extractor.py::extract_turn_extraction(utterance, current_state)`，底层由 `services/llm_client.py` 使用 `requests` 调用 DeepSeek。Pydantic 校验后，Python 会用 `services/emotion_mapping.py` 的固定表补齐标准情绪隐性需求，再合并 LLM 提供的额外需求；随后对四次真实案例中反复暴露的窄范围表达做确定性归一化。真实在线准确率和延迟尚未正式测量。

### 输入数据结构

| 字段 | 类型 | 来源 | 说明 |
| --- | --- | --- | --- |
| `utterance` | `str` | Step 1 | 当前用户话语。 |
| `current_state` | `TravelState` | Step 1 | 当前状态摘要，用于理解省略表达。 |
| `supported_city` | `str` | 系统常量 | 固定为 `"大连"`。 |
| `supported_duration_days` | `int` | 系统常量 | 固定为 `1`。 |

### 输出数据结构

Step 2 输出必须与现有 `TurnExtraction` 字段一一对应：

| 字段 | 类型 | 是否必填 | 说明 |
| --- | --- | --- | --- |
| `utterance` | `str` | 是 | 当前用户原文。 |
| `city` | `str \| None` | 否 | 只能为 `"大连"` 或 `null`。 |
| `travel_date` | `str \| None` | 否 | 自然语言日期或 ISO 日期文本。 |
| `duration_days` | `int \| None` | 否 | 只能为 `1` 或 `null`。 |
| `budget_yuan` | `int \| None` | 否 | 非负整数预算。 |
| `companions` | `list[str]` | 否 | 同行人。 |
| `interests` | `list[str]` | 否 | 明确正向兴趣快捷标签。 |
| `dislikes` | `list[str]` | 否 | 明确负向禁忌快捷标签。 |
| `hard_constraints` | `list[str]` | 否 | 用户明确不可妥协的限制。 |
| `explicit_needs` | `list[str]` | 否 | 本轮用户明确说出的体验条件，不包含只由情绪映射得到的需求。 |
| `preference_observations` | `list[PreferenceObservation]` | 否 | 实体级偏好观察日志。 |
| `emotions` | `list[EmotionState]` | 否 | 当前轮识别出的情绪信号。 |
| `itinerary_adjustments` | `list[ItineraryAdjustment]` | 否 | 对当前已展示草案提出的局部替换、删除或添加请求。 |
| `update_operation` | `UpdateOperation` | 否 | 默认 `"add"`。 |
| `confidence` | `float` | 否 | 0 到 1 的抽取置信度。 |

其中 `PreferenceObservation` 字段为：

| 字段 | 类型 |
| --- | --- |
| `target` | `str` |
| `operation` | `"set" \| "add" \| "remove" \| "clear" \| "confirm" \| "reject"` |
| `sentiment` | `"positive" \| "negative" \| "neutral" \| "unknown"` |
| `strength` | `float`，范围 0 到 1 |
| `source_text` | `str \| None` |
| `emotion` | `EmotionState \| None` |

`EmotionState` 字段为：

| 字段 | 类型 |
| --- | --- |
| `label` | 旅游情绪标签集合中的字符串 |
| `confidence` | `float`，范围 0 到 1 |
| `intensity` | `float`，范围 0 到 1 |
| `evidence` | `str \| None` |
| `inferred_needs` | `list[str]` |

`ItineraryAdjustment` 字段为：

| 字段 | 类型 |
| --- | --- |
| `action` | `"replace" \| "remove" \| "add"` |
| `target_poi` | `str \| None` |
| `replacement_poi` | `str \| None` |
| `replacement_requirements` | `list[str]` |
| `count` | `int`，范围 1 到 3 |
| `source_text` | `str \| None` |

### 职责边界

做：

- 把自然语言转成 `TurnExtraction`。
- 区分明确偏好、负向偏好、不确定询问和闲聊。
- 把“星海广场会不会太晒”这类表达标成 `unknown` 或 `neutral`，不直接写成拒绝。

不做：

- 不计算 `missing_slots`。
- 不计算 `conflicts`。
- 不做 POI 过滤和排序。
- 不把超出范围的城市或多日游强行改写成合法值；应降低置信度或交给系统兜底。

### 技术选型

DeepSeek Chat Completions JSON mode + Pydantic v2。完整 JSON Schema 由当前 `TurnExtraction.model_json_schema()` 生成，并与 `docs/design/llm_extraction_prompt.md` 的字段约束保持一致。

### 失败模式与降级

- LLM 返回非 JSON：系统构造最小 `TurnExtraction(utterance=原文, confidence=0.0)`。
- 字段类型错误：丢弃错误字段，保留可校验字段。
- 城市不是大连或天数不是 1：不写入状态，Step 4 写入 `conflicts`。
- 情绪标签不在集合内：按 `emotion_label_system.md` 的规则映射到最近支持标签；无法映射时不写入 `emotions`。
- 合法情绪标签但 LLM 漏填 `inferred_needs`：由 Python 固定映射补齐；LLM 提供的额外需求按首次出现顺序保留。

### 当前确定性语义保护

- “我自己一个人、我一个人去、独自出行”归一化为 `companions=["独自"]`。
- “希望人少、不想人太多、避开人群”归一化为“人少”正向偏好、“拥挤”负向偏好和 `hard_constraints=["怕拥挤"]`。
- “避开旅游/网红打卡点”归一化为“网红打卡”负向观察。
- 只有“会不会太累”而没有“我现在/最近很累”等当前状态证据时，不保留误抽取的 `tired`，改为记录“安排太满”、慢节奏和多休息点。
- “自然景观太多、类型重复”保留原有自然景观兴趣，同时记录“景点类型多样”和“自然景观占比过高”。当前 Step 7 尚未消费类型多样性约束，因此这里只保证信息不丢失。
- “换一个室内放松项目、室内可以休息的地方”归一化为 `interests=["室内", "休息友好"]` 和 `hard_constraints=["至少一个室内休息点"]`；`室内/室外` 是 POI 属性，不是情绪。
- “少走路、慢节奏、多休息点、低拥挤、休息友好”等本轮明确体验条件同时进入 `explicit_needs`，情绪映射自动产生的需求只留在 `EmotionState.inferred_needs`。
- 针对当前草案的“把 A 换成 B”“把 A 换成室内休息点”“更换其中一个”等表达会生成 `ItineraryAdjustment`。POI 名称和替换属性分开保存，避免 Step 7 只能整体重排。
- 上述规则是针对已观测高频中文表达的窄范围保护，不等同于开放域语义理解，也不替代后续真实案例评估。

## Step 3 多轮状态更新

### 输入数据结构

| 字段 | 类型 | 来源 |
| --- | --- | --- |
| `state` | `TravelState` | Step 1 |
| `extraction` | `TurnExtraction` | Step 2 |

### 输出数据结构

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `updated_state` | `TravelState` | 合并当前轮信息后的持久状态。 |

`TravelState` 当前关键字段包括：

| 字段 | 类型 |
| --- | --- |
| `city` | `str` |
| `travel_date` | `str \| None` |
| `duration_days` | `int` |
| `budget_yuan` | `int \| None` |
| `companions` | `list[str]` |
| `interests` | `list[str]` |
| `dislikes` | `list[str]` |
| `hard_constraints` | `list[str]` |
| `soft_preferences` | `list[PreferenceObservation]` |
| `emotion` | `EmotionState \| None` |
| `implicit_needs` | `list[str]` |
| `explicit_needs` | `list[str]` |
| `emotion_inferred_needs` | `list[str]` |
| `missing_slots` | `list[str]` |
| `conflicts` | `list[str]` |
| `turn_count` | `int` |

### 职责边界

做：

- 单值字段新值覆盖旧值。
- 列表字段合并、去空、去重并保序。
- `soft_preferences` 作为历史观察日志追加。
- 根据最新明确 `PreferenceObservation` 更新 `interests` / `dislikes` 快捷标签。
- 将明确需求保存在 `explicit_needs`，将当前情绪需求保存在 `emotion_inferred_needs`，再生成兼容视图 `implicit_needs`。
- 新明确情绪覆盖旧主情绪时替换情绪推断需求，保留用户明确需求。
- 新增明确的慢节奏或休息约束时，即使情绪标签不变，也抑制与之冲突的“可多安排”“高活动量可接受”；情绪仍可用于 Step 8 的语气。
- 每轮处理后 `turn_count + 1`。

不做：

- 不调用 LLM。
- 不自动检测缺失槽位和冲突。
- 不记录单条需求的来源轮次、证据、置信度或有效期；当前只做显式来源与情绪来源的最小分离。

### 技术选型

Python 函数：`backend/travel_recommender/state_update.py::update_state`。当前已有单元测试覆盖。

### 失败模式与降级

- `TurnExtraction` 校验失败：不调用 `update_state`，返回旧状态和校验错误。
- `EmotionState` 标签非法：由 Pydantic 拒绝，Step 2 兜底后再重试。
- 操作语义不适用于某字段：采用当前代码中的保守语义，不猜测跨字段复杂操作。

## Step 4 槽位与冲突检查

**实现状态：已实现并测试。** 当前接口为 `services/slot_checker.py::check_slots(state)`，原地重算 `missing_slots` 和 `conflicts` 并返回同一状态实例。

### 输入数据结构

| 字段 | 类型 | 来源 |
| --- | --- | --- |
| `state` | `TravelState` | Step 3 |

### 输出数据结构

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `missing_slots` | `list[str]` | 仍需追问的信息。 |
| `conflicts` | `list[str]` | 超范围、矛盾或需要确认的问题。 |
| `state` | `TravelState` | 写入上述字段后的状态。 |

第一版槽位集合固定为：

| 槽位 | 类型 | 缺失判断 |
| --- | --- | --- |
| `travel_date` | `str \| None` | 为 `None` 时缺失。 |
| `budget_yuan` | `int \| None` | 为 `None` 时缺失，但不阻塞演示推荐。 |
| `companions` | `list[str]` | 为空时可追问，但不阻塞演示推荐。 |

当前写入值固定为：

| 缺失条件 | 写入 `missing_slots` |
| --- | --- |
| `travel_date is None` | `出行日期` |
| `budget_yuan is None` | `预算` |
| `companions` 为空 | `同行人` |

当前冲突规则固定为：

| 触发条件 | 写入 `conflicts` |
| --- | --- |
| 防御性异常状态中 `city` 非空且不为大连 | `当前仅支持大连一日游，已自动调整为大连` |
| 防御性异常状态中 `duration_days > 1` | `当前仅支持一日游，已调整为 1 天` |
| `emotion=tired` 且兴趣包含`徒步`、`爬山`或`高强度` | `疲惫状态下高强度活动可能不合适` |
| `emotion=anxious` 且兴趣包含`探险`或`刺激` | `焦虑状态下高风险活动可能不合适` |

正常 Pydantic 构造会拒绝非大连城市和多日游；前两条用于检查绕过校验进入系统的防御性异常状态。提示文字沿用 v0.1 接口约定，但函数只记录冲突，不修改 `city` 或 `duration_days`。

### 职责边界

做：

- 判断是否还需要追问日期、预算、同行人。
- 防御性标记“非大连”“多日游”等超范围状态。
- 按固定兴趣标签标记 tired 和 anxious 的活动冲突。
- 每次覆盖旧检查结果，避免已补齐槽位或已消失冲突继续残留。

不做：

- 不让 LLM 直接填写 `missing_slots` 和 `conflicts`。
- 不直接过滤 POI。

### 技术选型

Python 规则函数。第一版不引入复杂规则引擎。

### 失败模式与降级

- 无法判断是否冲突：不写入 `conflicts`，在回复中温和追问。
- 必填槽位缺失：不进入完整推荐，生成追问式回复。

## Step 5 POI 候选过滤

**实现状态：已实现并测试。** 当前行为以 `services/poi_filter.py` 和 `ranking_formula.md` 为准。

### 输入数据结构

| 字段 | 类型 | 来源 |
| --- | --- | --- |
| `state.city` | `str` | `TravelState` |
| `state.duration_days` | `int` | `TravelState` |
| `state.budget_yuan` | `int \| None` | `TravelState` |
| `state.dislikes` | `list[str]` | `TravelState` |
| `state.hard_constraints` | `list[str]` | `TravelState` |
| `state.implicit_needs` | `list[str]` | `TravelState` |
| `pois` | `list[POI]` | `data/pois/dalian_pois.json` |

POI 字段见 `docs/design/poi_schema.md`，包括 `id`、`name`、`category`、`activity_type`、`physical_demand`、`crowd_level`、`duration_minutes`、`tags`、`description` 等。

### 输出数据结构

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `candidate_pois` | `list[POI]` | 通过硬约束过滤的 POI。 |
| `filtered_reasons` | `dict[str, list[str]]` | 被过滤 POI 的原因，键为 POI id。 |

### 职责边界

做：

- 过滤不属于大连的数据。
- 根据明确硬约束、闭合 `avoid_when` 命中和强 `REJECT` 过滤明显不合适的 POI。
- 由情绪推断的“少走路”或“避免高强度”不直接过滤，交给 Step 6 降权。

不做：

- 不生成最终排序。
- 不生成自然语言解释。
- 不处理实时天气和开放时间。

### 技术选型

Python 规则函数。数据源为手工 JSON。

### 失败模式与降级

- POI JSON 解析失败：返回空候选并提示数据不可用。
- 过滤后候选为空：放宽软性过滤，仅保留城市和一日游范围。
- 用户给出无法结构化的硬约束：保留在 `hard_constraints`，回复中追问澄清。

## Step 6 混合排序

**实现状态：已实现并测试。** 当前唯一规范为 `ranking_formula.md` 的四因子公式。

### 输入数据结构

| 字段 | 类型 | 来源 |
| --- | --- | --- |
| `candidate_pois` | `list[POI]` | Step 5 |
| `state.interests` | `list[str]` | `TravelState` |
| `state.dislikes` | `list[str]` | `TravelState` |
| `state.soft_preferences` | `list[PreferenceObservation]` | `TravelState` |
| `state.implicit_needs` | `list[str]` | `TravelState` |
| `state.hard_constraints` | `list[str]` | `TravelState` |
| `state.emotion` | `EmotionState \| None` | `TravelState` |

### 输出数据结构

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `ranked_pois` | `list[dict]` | POI 副本列表；每项增加 `_ranking` 分数与理由，不修改输入。 |

当前 `_ranking` 结构：

| 字段 | 类型 |
| --- | --- |
| `score_total` | `float` |
| `score_interest` | `float` |
| `score_penalty` | `float` |
| `score_need` | `float` |
| `score_history` | `float` |
| `matched_reasons` | `list[str]` |
| `penalty_reasons` | `list[str]` |

### 职责边界

做：

- 使用 `0.30 × interest + 0.30 × penalty + 0.30 × need + 0.10 × history` 计算排序分。
- `室内/室外` 兴趣直接匹配 POI 的 `indoor_outdoor` 字段。
- `放松`、`休息友好`、`少累`、`低体力`使用 `0.55 × (1 - physical_demand_score) + 0.45 × rest_score` 量化，不依赖标签恰好同名。
- 让当前情绪需求、显式需求和可识别的体验约束进入 `score_need`，而不是只影响回复语气。
- 保留每个分数的理由，便于 Step 8 解释。

不做：

- 不重新抽取用户意图。
- 不写死最终行程。
- 不使用训练模型。

### 技术选型

Python 可解释打分函数。第一版使用手工权重，权重后续由实验调优。

### 失败模式与降级

- 所有分数相同：按 POI 数据中稳定顺序返回，并说明“当前信息不足以拉开差异”。
- 偏好与禁忌冲突：负向信号优先，记录 `penalty_reasons`。
- 情绪为空：不产生独立情绪加分，只使用显式兴趣、禁忌和历史偏好排序。
- 情绪存在但 `inferred_needs` 为空：使用 `emotion_mapping.py` 的标准需求回退，不让合法情绪因 LLM 漏字段而失效。

## Step 7 简单行程组织

**实现状态：已实现并测试。** 当前接口为 `services/itinerary_builder.py::build_itinerary(ranked_pois, state, top_k=3, *, previous_itinerary=None, adjustments=None)`，返回普通字典。`previous_itinerary` 和 `adjustments` 只服务于当前会话内的局部编辑；没有传入时保持原有 Top-K 行为。

行程节奏与 Step 6 共用有效隐性需求读取逻辑；例如 `excited` 即使未携带 `inferred_needs`，也可依据标准映射得到“紧凑”节奏。普通 `dislikes` 仍不直接改变节奏。

### 输入数据结构

| 字段 | 类型 | 来源 |
| --- | --- | --- |
| `ranked_pois` | `list[dict]` | Step 6，POI 中包含 `_ranking`。 |
| `state.duration_days` | `int` | `TravelState` |
| `state.travel_date` | `str \| None` | `TravelState` |
| `state.emotion` | `EmotionState \| None` | `TravelState` |
| `state.implicit_needs` | `list[str]` | `TravelState` |
| `state.hard_constraints` | `list[str]` | `TravelState` |
| `previous_itinerary` | `ItineraryDraft \| None` | 交互式 CLI 当前会话 |
| `adjustments` | `list[ItineraryAdjustment] \| None` | Step 2 |

### 输出数据结构

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `itinerary` | `ItineraryDraft` | 一日游候选安排草案。 |

`ItineraryDraft` 第一版建议结构：

| 字段 | 类型 |
| --- | --- |
| `date` | `str`，无日期时为`日期待定` |
| `items` | `list[ItineraryItem]` |
| `pace` | `"慢节奏" \| "标准" \| "紧凑"` |
| `notes` | `list[str]` |

`ItineraryItem` 第一版建议结构：

| 字段 | 类型 |
| --- | --- |
| `poi_id` | `str` |
| `name` | `str` |
| `suggested_duration_minutes` | `int` |
| `reason` | `str` |

### 职责边界

做：

- 从排序前 `top_k` 个 POI 中保留 `score_total > 0` 的候选，`top_k` 最大为 3；没有正分候选时允许返回 0 个。
- `implicit_needs` 或显式 `hard_constraints` 含`少走路`、`慢节奏`或`多休息点`等信号时使用`慢节奏`；否则含`丰富体验`或`可多安排`时使用`紧凑`；默认使用`标准`。慢节奏信号优先，普通 `dislikes` 不直接改变节奏。
- 每个 item 复制 POI id、名称和 `duration_minutes`，并拼接前两条 `matched_reasons` 作为理由。
- 当存在“至少一个室内休息点”约束时，确保所选组合中至少包含一个 `indoor_outdoor == "室内"` 且放松综合分不低于 `0.6` 的候选；没有合格候选时不编造地点。
- 当本轮含局部调整时，优先保留上一份草案中未被替换的项目，只编辑目标位置；点名替换和按“室内、休息友好”等属性替换都支持。
- 慢节奏、紧凑节奏和总时长超过 300 分钟时添加固定提示。
- 第一版只输出草案，不做交通路线优化。

不做：

- 不做地图路径规划。
- 不查实时营业时间。
- 不保证真实交通时间。
- 不把当前草案写入 `TravelState` 或数据库，程序退出后不恢复草案。

### 技术选型

Python 简单规则函数。当前返回 `ItineraryDraft` 形状的字典；第一版不实现完整行程规划。

### 失败模式与降级

- 候选为空、Top-K 内均为非正分或 `top_k <= 0`：返回空 `items`，不报错。
- 日期缺失：生成不绑定具体日期的草案。
- 节奏无法判断：默认 `"标准"`。

## Step 8 共情回复生成

**实现状态：已实现并完成离线 mock 测试与四次真实在线案例审查。** 当前接口为 `services/llm_responder.py::generate_response(state, itinerary, ranked_pois, final=False)`；LLM 失败或输出明显包含结构化输入未提供的金额、设施时，自动返回不依赖网络的模板回复。行程草案为空时不调用 LLM，也不向它暴露零分 Top 5，避免把不合适候选描述成推荐结果。第四次案例暴露的无边界追问、咖啡类事实误拦截和无依据“保证不拥挤”已做离线修复；相同案例尚待在线重放，真实在线回复质量也尚未经过正式用户实验。

### 输入数据结构

| 字段 | 类型 | 来源 |
| --- | --- | --- |
| `state` | `TravelState` | Step 3/4 |
| `ranked_pois` | `list[RankedPOI]` | Step 6 |
| `itinerary` | `ItineraryDraft` | Step 7 |
| `missing_slots` | `list[str]` | Step 4 |
| `conflicts` | `list[str]` | Step 4 |

### 输出数据结构

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `assistant_message` | `str` | 面向用户的中文回复。 |

### 职责边界

做：

- 解释推荐为什么符合用户显式偏好和当前情绪。
- 只追问 `missing_slots` 中明确列出的信息；列表为空时不继续追问。
- 用共情语气回应用户情绪，但不编造天气、价格、开放时间等实时信息。
- POI 拥挤描述只能引用结构化 `crowd_level_score` 派生出的低、中、高判断，不使用“保证不拥挤”“绝对没人”等承诺。
- 普通对话解释当前草案；`final_itinerary` 模式概括 Step 7 已生成的结构化草案。

不做：

- 不改变排序结果。
- 不凭空添加 POI 数据中没有的事实。
- 不声称已经使用 RAG、地图或实时天气。

### 技术选型

DeepSeek Chat Completions 中文生成。Prompt 中提供结构化状态、前 5 个排序结果、POI 可信属性、推荐理由、行程草案和情绪标签。普通回复最多 400 个字符，最终草案说明最多 600 个字符；超长时优先在完整句末截断。CLI 同时独立打印 Python 生成的地点顺序、停留时长、节奏和备注，避免把 LLM 自由文本当作确定性行程数据。

### 失败模式与降级

- LLM 生成失败：使用模板回复，列出 POI 名称和匹配理由。
- 回复包含输入未提供的明显金额或设施：拒绝该回复并降级为确定性模板；“咖啡馆”可由 POI 名称或标签中的“咖啡/咖啡街”提供依据。
- `missing_slots` 为空但 LLM 末尾误加追问时，仅删除追问句并保留其余有依据内容；若删除后为空才降级为模板。
- 回复对中高拥挤 POI 声称“人少”，或使用无依据的绝对拥挤承诺时，删除相关句并继续执行事实边界检查。
- 存在冲突：不生成确定推荐，先提出澄清问题。

### 交互式最终草案触发

`scripts/demo_interactive.py` 支持“生成最终行程”“确认行程”“确认这个方案”“按这个方案来”等命令，并兼容“生成最终章程”这一常见误输入。该命令不再调用 Step 2，也不增加对话轮次，而是基于当前 `TravelState` 和会话内的当前草案重新运行 Step 5-7，再输出 Step 8 说明和一份确定性行程草案。最终草案成功输出后，CLI 打印结束提示并自动退出；槽位刚补齐时仍只展示当前草案，不会擅自结束，用户可以继续补充需求或指定替换。当前草案不包含交通时间、精确票价、实时开放信息或精确出发时刻。
