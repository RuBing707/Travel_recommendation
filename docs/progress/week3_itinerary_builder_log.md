# Week 3 Step 7 简单行程组织模块日志

当前阶段准确命名：第三周最小原型实现

记录日期：2026-07-15

## 本轮目标

实现 Step 7 `build_itinerary()`，将 Step 6 的排序结果组织为最多三个 POI 的一日游展示草案，并根据隐性需求确定节奏与提示。

本轮不实现交通路线、地理顺序优化、营业时间、实时天气、完整行程规划、LLM 或前端。

## 修改文件

- `backend/travel_recommender/services/itinerary_builder.py`
- `tests/test_itinerary_builder.py`
- `AGENTS.md`
- `docs/project_overview.md`
- `docs/design/pipeline.md`
- `docs/context/open_questions.md`
- `docs/progress/week3_itinerary_builder_log.md`

## 实现内容

- 从排序结果前 `top_k` 个 POI 中保留 `score_total > 0` 的项目。
- `top_k` 被限制在 `0-3`，避免超出第一版草案边界。
- 慢节奏需求优先于紧凑需求；未命中时使用标准节奏。
- 从 `_ranking.matched_reasons` 取前两条，用中文分号拼接为 item 理由。
- 输出日期、items、pace 和 notes 四个字段。
- 日期为空时输出`日期待定`。
- 慢节奏和紧凑节奏分别生成固定提示。
- 已选 POI 总时长超过 300 分钟时增加小时数提示。
- 不修改传入的排序列表或 POI 字典。

## 接口决策

附件明确要求返回普通 `dict`，因此本轮没有新增 `ItineraryDraft` 或 `ItineraryItem` Pydantic 模型。该选择适合当前脚本原型，但若后续通过 FastAPI 暴露接口，应重新评估是否将草案结构升级为 Pydantic 模型。

## 测试覆盖

新增 10 个测试，覆盖：

- 默认三项与标准节奏；
- tired 慢节奏与休息提示；
- excited 紧凑节奏；
- `top_k=1`；
- 空排序结果；
- 非正总分排除；
- 日期待定；
- item 字段与前两条理由；
- 总时长超过五小时；
- Top-K 上限和输入不变性。

## 实际验证结果

- Step 7 指定测试：`10 passed in 1.11s`。
- 全量 pytest：`72 passed in 1.38s`。

## 已知限制

1. 草案沿用排序顺序，不判断景点之间的地理距离。
2. `suggested_duration_minutes` 直接使用 POI 的 `duration_minutes`，没有动态调整。
3. 理由完全来自 Step 6 的 `matched_reasons`；无理由时返回空字符串。
4. 当前返回普通字典，没有 Pydantic 输出校验。
5. Step 3-7 尚未串成单个端到端演示脚本。

## 下一步建议

串联 `update_state()`、`check_slots()`、`load_pois()`、`filter_candidates()`、`rank_candidates()` 和 `build_itinerary()`，形成无需 LLM 的确定性完整演示。
