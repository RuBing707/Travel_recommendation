# 第四周情绪映射与推荐触发修复日志

阶段名称：第四周真实在线案例复盘与推荐效果修复  
记录日期：2026-07-20

## 本轮目标

根据第二次 DeepSeek 实际运行结果，修复 `excited` 已识别但隐性需求漏填导致排序全为零、缺失槽位时过早推荐，以及空草案与 LLM 推荐文本矛盾的问题。修改保持在现有 Step 2、6、7、8 与 CLI 编排范围内，不扩展数据模型、POI 数据或排序公式。

## 修改文件

- `backend/travel_recommender/services/emotion_mapping.py`
- `backend/travel_recommender/services/llm_extractor.py`
- `backend/travel_recommender/services/poi_ranker.py`
- `backend/travel_recommender/services/itinerary_builder.py`
- `backend/travel_recommender/services/llm_responder.py`
- `scripts/demo_interactive.py`
- `tests/test_emotion_mapping.py`
- `tests/test_llm_extractor.py`
- `tests/test_poi_ranker.py`
- `tests/test_itinerary_builder.py`
- `tests/test_llm_responder.py`
- `tests/test_demo_interactive.py`
- `experiments/cases/deepseek_live_dialogue_002.md`
- `docs/design/emotion_label_system.md`
- `docs/design/pipeline.md`
- `docs/context/open_questions.md`
- `docs/project_overview.md`
- `AGENTS.md`
- `docs/progress/week4_emotion_mapping_fix_log.md`

## 实现内容

1. 新增统一的 18 标签情绪到隐性需求权重表，以及标准需求补齐、额外需求合并和旧状态回退函数。
2. Step 2 在 Pydantic 校验后由 Python 补齐标准情绪需求，不再要求 LLM 每次完整复述固定映射。
3. Step 6 与 Step 7 共用有效隐性需求读取逻辑，避免排序和节奏判断采用两套口径。
4. CLI 在预算等槽位缺失时暂停 Step 5-8，只做确定性追问，避免信息不足时提前推荐。
5. Step 8 在草案为空时直接降级，不调用 LLM，也不传入零分候选。
6. 终端摘要新增当前隐性需求，便于观察情绪是否真正进入确定性逻辑。
7. 保存第二次真实在线运行的原始输出、问题判断和修复后重放标准。

## 关键设计决策

1. 情绪到标准隐性需求的映射属于稳定业务规则，由 Python 保证；LLM 负责识别情绪和提取原话中的额外需求。
2. `EmotionState.inferred_needs` 仍保留在模型中，标准需求与 LLM 额外需求按首次出现顺序合并，不新增字段。
3. 排序公式及权重计算方式不变，本轮只保证公式能收到设计文档规定的情绪需求输入。
4. 槽位未齐全时不生成推荐，避免把低信息量候选包装成个性化结果。
5. Step 7 的正分门槛继续保留；空草案是有效安全状态，不用零分候选填充。

## 验证结果

目标测试结果：

```text
47 passed in 0.52s
```

全量测试结果：

```text
105 passed in 0.68s
```

本地确定性复现使用 `excited` 且 `inferred_needs=[]` 的状态，得到三个正分候选：中山广场 `0.183818`、星海广场 `0.174818`、莲花山观景台 `0.160909`；Step 7 输出“紧凑”节奏和 3 个地点。该结果证明漏填隐性需求不再使确定性推荐链路失效。

无网络全流程演示 `scripts/demo_full_pipeline.py` 运行成功：加载 20 个 POI，tired 情绪版 Top 5 相比无情绪版替换 1 个地点，平均休息友好度由 `0.420` 上升到 `0.540`，平均体力消耗由 `0.620` 下降到 `0.550`，方向符合现有 tired 映射。

## 已知限制

1. 修复后尚未使用 DeepSeek 在线重放第二个案例，不能据此声称线上推荐效果已经稳定。
2. `budget_yuan` 当前主要参与硬过滤边界与状态展示，POI 数据没有精确票价，不能做两人 500 元的精确费用核算。
3. `companions=["女朋友"]` 不会自动推导为“浪漫氛围”偏好；需要用户明确表达，或未来增加独立的出行情境建模。
4. 当前映射权重是人工经验值，尚未通过用户实验校准。
5. `implicit_needs` 仍无法区分显式需求和情绪推断来源，也未实现过期清理。
6. 决策状态类需求如“少选项”“替我做主”更适合影响对话策略，当前 POI 特征未必能让它们显著改变排序。

## 下一步建议

1. 使用与案例 002 相同的两轮输入重跑 `scripts/demo_interactive.py`，保存修复后完整输出。
2. 检查第一轮是否只追问预算、第二轮是否出现正分草案和“紧凑”节奏。
3. 再补充“想要浪漫、室内、少走路”等明确偏好，观察推荐是否按预期变化。
4. 在线重放通过后停止继续扩展代码，转入人工合理性评分、H2 小样本实验、报告和答辩材料整理。

## 后续交互收口：最终确认后自动退出

记录日期：2026-07-20

### 修改目标

项目成员在线运行后确认 tired 场景的推荐结果基本符合个人预期，同时发现“生成最终章程”没有命中最终确认命令，而且最终草案输出后程序仍继续等待输入。本轮将最终确认定义为明确的对话终止动作，不改变槽位齐全后继续展示当前草案的行为。

### 修改文件

- `scripts/demo_interactive.py`
- `tests/test_demo_interactive.py`
- `docs/design/pipeline.md`
- `docs/project_overview.md`
- `docs/progress/week4_emotion_mapping_fix_log.md`

### 实现内容

1. 最终草案成功输出后打印“最终行程已生成，本次对话结束”，随后退出 CLI 循环。
2. 继续支持“生成最终行程”“确认行程”“就这样安排”等原有表达。
3. 新增“生成最终章程”“生成最终安排”“确认这个方案”“按这个方案来”“可以结束了”等常见确认表达。
4. 槽位刚补齐时不自动结束，仍展示“当前确定性行程草案”，允许用户继续补充限制或改变偏好。
5. 最终确认命令继续跳过 Step 2，不增加 `turn_count`，只重新执行确定性推荐流程和 Step 8 最终说明。

### 测试结果

定向测试：

```text
11 passed in 0.45s
```

全量测试：

```text
111 passed in 0.66s
```

### 已知限制与下一步

- 当前使用明确短语匹配，不做开放式语义分类；未列入的复杂确认表达仍可能作为普通对话进入 Step 2。
- 不根据轮数或槽位齐全程度自动终止，因为用户可能继续补充约束。
- 下一步应重跑一次最终确认流程，确认终端显示结束提示后直接返回 PowerShell 提示符，再继续准备用户实验与答辩材料。

## 后续优化：真实案例基线与 Step 2 表达增强

记录日期：2026-07-20

### 修改目标

执行交互优化方案的第一、二阶段：保存第三次真实 DeepSeek 对话作为回归基线，并在不修改核心状态模型的前提下增强 Step 2 对独自出行、低拥挤、避开打卡点、假设性疲劳询问和景点类型重复的理解。

### 修改文件

- `experiments/cases/deepseek_live_dialogue_003.md`
- `backend/travel_recommender/services/llm_extractor.py`
- `tests/test_llm_extractor.py`
- `docs/design/llm_extraction_prompt.md`
- `docs/design/pipeline.md`
- `docs/project_overview.md`
- `docs/context/open_questions.md`
- `AGENTS.md`
- `docs/progress/week4_emotion_mapping_fix_log.md`

### 实现内容

1. 保存案例 003 的六段用户输入、关键实际输出、问题判断和修复后期望，不把离线修复写成在线结果。
2. 明确识别“我自己一个人”等独自出行表达，写入 `companions=["独自"]`。
3. 将明确的人少偏好归一化为“人少”正向观察、“拥挤”负向观察和 `怕拥挤` 硬约束。
4. 将“避开旅游/网红打卡点”归一化为“网红打卡”负向观察。
5. 对只有“会不会太累”的方案风险询问移除误抽取的 `tired`，转而记录安排过满、慢节奏和多休息点；明确“我现在很累”时仍保留 `tired`。
6. 将“自然景观太多、类型重复”保存为 `景点类型多样` 约束和 `自然景观占比过高` 观察，同时保留原有自然景观兴趣。
7. 增加不确定拥挤询问的反例，避免把“那里人会不会太多”直接升级为硬约束。

### 测试结果

Step 2 定向测试：

```text
11 passed in 0.43s
```

全量测试：

```text
115 passed in 0.72s
```

### 当前边界

- 本轮没有修改 `TravelState`、`TurnExtraction` 字段、状态更新、排序公式或 Step 7。
- `景点类型多样` 当前只能被保存，Step 7 尚未执行类别配比调整。
- 旧情绪推断需求仍会残留，属于第三阶段状态生命周期任务。
- Step 8 的无边界追问和“咖啡馆”事实误拦截仍未修复。
- 新规则已通过离线 mock 测试，案例 003 修复后的 DeepSeek 在线重放尚未执行。

### 下一步

1. 用案例 003 的相同输入在线重跑，核对首轮不再追问同行人，星海广场是否因 `怕拥挤` 被过滤。
2. 在线结果符合预期后，再单独设计并确认第三阶段的隐性需求来源与清理方案。

## 后续优化：案例 004 与七项交互修复

记录日期：2026-07-20

说明：本节是当前最新状态，覆盖上一个历史小节中“旧情绪需求、Step 8 追问和咖啡馆误拦截仍未修复”的当时结论；旧文字保留用于追踪问题演化。

### 修改目标

保存第四次真实 DeepSeek 对话作为不可覆盖的优化前基线，并按用户指定顺序完成抽取可观测性、属性匹配、放松量化、最小组合约束、局部草案替换、Step 8 事实边界和旧情绪需求清理。该工作直接服务于第四周在线复测、实验记录和答辩问题解释，没有扩展到地图、实时数据或完整行程规划。

### 修改文件

新增：

- `experiments/cases/deepseek_live_dialogue_004.md`

代码与脚本：

- `backend/travel_recommender/models/state.py`
- `backend/travel_recommender/models/__init__.py`
- `backend/travel_recommender/state_update.py`
- `backend/travel_recommender/services/emotion_mapping.py`
- `backend/travel_recommender/services/poi_filter.py`
- `backend/travel_recommender/services/poi_ranker.py`
- `backend/travel_recommender/services/itinerary_builder.py`
- `backend/travel_recommender/services/llm_extractor.py`
- `backend/travel_recommender/services/llm_responder.py`
- `scripts/demo_interactive.py`

测试：

- `tests/test_travel_state_models.py`
- `tests/test_update_state.py`
- `tests/test_emotion_mapping.py`
- `tests/test_poi_ranker.py`
- `tests/test_itinerary_builder.py`
- `tests/test_llm_extractor.py`
- `tests/test_llm_responder.py`
- `tests/test_demo_interactive.py`

同步文档：

- `AGENTS.md`
- `docs/project_overview.md`
- `docs/context/open_questions.md`
- `docs/design/travel_state.md`
- `docs/design/emotion_label_system.md`
- `docs/design/llm_extraction_prompt.md`
- `docs/design/pipeline.md`
- `docs/design/ranking_formula.md`
- `docs/progress/week4_emotion_mapping_fix_log.md`

### 实现内容

1. 保存案例 004 的三轮真实输入、优化前实际草案、数据核对和七条验收条件；没有把离线修复写成已在线验证。
2. 交互式 CLI 每轮显示实际抽取的 `interests`、`dislikes`、`hard_constraints`、`explicit_needs`、`preference_observations` 和 `itinerary_adjustments`，便于判断问题发生在抽取、状态、排序还是行程组织阶段。
3. `室内/室外` 直接匹配 POI 的 `indoor_outdoor`；“放松、休息友好、少累、低体力”使用体力分与休息分计算，不再要求 POI 标签恰好同名。
4. Step 7 在存在“至少一个室内休息点”时检查整个 Top 3 组合，并选择室内且放松综合分合格的候选。
5. 新增 `ItineraryAdjustment`。交互式 CLI 在内存中保留当前草案，Step 7 可按目标 POI 或替换属性编辑指定位置，并保留未受影响地点；该状态不跨程序持久化。
6. Step 8 在槽位齐全时只移除误生成的追问句，不再直接丢弃整段有效回复；拥挤描述受结构化分值约束，删除“保证不拥挤”等绝对承诺，并修复“咖啡街”支持“咖啡馆”表述时的误拦截。
7. `TurnExtraction.explicit_needs` 提供明确需求输入通道，`TravelState` 使用 `explicit_needs` 和 `emotion_inferred_needs` 区分来源，`implicit_needs` 成为兼容合并视图。主情绪改变时替换旧情绪需求，同时保留用户明确需求；若情绪不变但新增慢节奏或休息约束，则只抑制冲突的“可多安排”“高活动量可接受”，保留情绪标签用于共情语气。

### 关键设计决策

- 保持 Step 6 的 `0.30/0.30/0.30/0.10` 总权重不变，只补齐因子内部的结构化属性映射。
- 放松综合分采用 `0.55 × (1 - physical_demand_score) + 0.45 × rest_score`：体力负担是“少累”的直接因素，休息友好度作为重要但次要因素。
- “至少一个室内休息点”的合格条件为 `indoor_outdoor == 室内` 且放松综合分不低于 `0.6`；这是原型人工阈值，不是训练或论文结论。
- 行程调整与长期用户状态职责分开：`ItineraryAdjustment` 属于本轮输入，当前草案属于 CLI 会话内临时状态，二者都不写入 `TravelState`。
- 通过 `TurnExtraction.explicit_needs` 完成显式需求输入闭环，并与当前情绪需求做最小来源分离；暂不引入带时间戳的完整需求对象，控制第四周修改范围。

### 实际验证结果

全量测试：

```text
136 passed in 0.83s
```

无网络全流程演示运行成功：加载 20 个 POI，完成三轮状态更新、Step 4-8 和 tired 情绪消融对照。有情绪版 Top 5 比无情绪版替换 1 个 POI，5 个名次位置发生变化；平均休息友好度由 `0.420` 升至 `0.540`，平均体力消耗由 `0.620` 降至 `0.550`，方向符合 tired 映射。该结果是固定案例机制验证，不是在线用户实验结论。

### 当前边界

- 案例 004 是修复前真实在线输出；七项修复只完成离线测试，相同话术尚未在线重放。
- 局部替换依赖当前 CLI 进程保存的上一版草案，程序退出后不会恢复。
- Step 7 只实现一个室内休息点等最小组合约束，没有交通距离、地理顺序、营业时间和完整日程优化。
- `explicit_needs` 与 `emotion_inferred_needs` 已分离，但单条需求仍没有来源轮次、证据、置信度和有效期。
- `crowd_level_score` 来自静态手工 POI 数据，只能支持“相对低/中/高拥挤”描述，不能承诺当天实际客流。
- 自然语言局部替换仍采用 LLM Schema 加窄范围中文保护，尚未证明覆盖所有表达。

### 下一步

1. 使用案例 004 的原始三轮输入在线重放，逐轮保存新增调试输出、草案和 Step 8 回复。
2. 核对第二轮是否只替换一个地点且包含室内休息点；第三轮应精确处理仍存在于当前草案的目标并保留未指定地点。若修复后的第二轮已经没有中山广场，则第三轮对中山广场的旧草案引用不应被写成必须替换成功。
3. 在线结果符合验收条件后，把实际输出另存为复测记录；若仍失败，只针对失败层做最小修正。
4. 停止继续扩展功能，转入离线人工评分、用户感知实验和答辩材料整理。
