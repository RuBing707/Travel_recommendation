# Week 3 Step 5 POI 硬约束过滤模块日志

当前阶段准确命名：第三周最小原型实现

记录日期：2026-07-11

## 本轮目标

实现 Step 5 POI 硬约束过滤：给定 `TravelState` 和已经加载的 POI 列表，返回通过过滤的候选 POI，以及每个被排除 POI 的可追溯原因。

本轮不实现 Step 4 槽位检查、Step 6 排序、LLM 调用、前端或行程规划。

## 修改文件

- `backend/travel_recommender/services/poi_filter.py`
- `tests/test_poi_filter.py`
- `docs/progress/week3_poi_filter_log.md`

## 实现内容

- 新增 `filter_candidates(state, pois)`，返回 `(candidates, filtered_reasons)`。
- 实现附件指定的 6 条规则：城市不匹配、强 `REJECT`、不想室外、不想室内、不想购物、硬约束命中 `avoid_when`。
- 新增 `_match_token()`，使用固定同义词表匹配 `name`、`category`、`activity_type`、`tags` 和 `avoid_when`；不使用自由文本模糊匹配或向量相似度。
- 强 `REJECT` 必须同时满足 `operation=reject`、`sentiment=negative`、`strength >= 0.8`；`unknown`、`neutral` 和 `dislikes` 不触发 Step 5 排除。
- 新增 9 个测试，覆盖默认通过、室内外、购物、强/弱/未知观察、怕晒、同义词和防御性城市过滤。

## 实际验证结果

- 指定测试：`tests/test_poi_filter.py`，`9 passed in 0.52s`。
- 全量 pytest：`44 passed in 0.75s`。
- “city=北京”测试使用 `TravelState.model_construct(city="北京")` 构造防御性异常状态；正常 `TravelState` 仍由 Pydantic 限制为大连，不改变现有模型边界。

## 设计差异

`ranking_formula.md` 的硬过滤表还有“明确不想高强度/不想走太多路”按 `physical_demand="高"` 过滤的规则，但本轮用户附件指定的 6 条规则未包含该项。为遵循当前实现范围，本模块只实现附件列出的 6 条；该差异需要在实现 Step 6 前统一，以免过滤规则和设计文档继续分叉。

## 当前边界与下一步

- `budget_yuan`、`travel_date`、`unwell` 和 `implicit_needs` 均不参与本轮硬过滤，保持 `ranking_formula.md` 的安全边界。
- 下一步可实现 Step 4 槽位与冲突检查，或在明确统一“高强度”规则后继续 Step 6 排序。
