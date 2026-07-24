# Week 3 Step 6 POI 混合排序模块日志

当前阶段准确命名：第三周最小原型实现

记录日期：2026-07-11

## 本轮目标

实现 Step 6 POI 混合排序：接收 `TravelState` 和 Step 5 产生的候选 POI，为每个候选计算可解释的兴趣、厌恶、隐性需求和历史偏好分数，并按总分稳定降序返回。

本轮不实现 Step 2 LLM 抽取、Step 4 槽位检查、Step 7 行程规划、Step 8 回复生成、时间衰减、向量聚合或前端。

## 修改文件

- 新增 `backend/travel_recommender/services/poi_ranker.py`
- 新增 `tests/test_poi_ranker.py`
- 新增 `docs/progress/week3_poi_ranker_log.md`

没有修改现有 Python 文件、状态模型、POI JSON、测试或设计文档。`poi_filter.py` 中的 `_match_token()` 已经是可导入的模块级函数，排序模块直接复用，没有改变 Step 5 对外行为。

## 实现内容

- 新增 `rank_candidates(state, candidates)`；不原地修改输入 POI，而是在返回副本中附加 `_ranking`。
- `_ranking` 包含 `score_total`、`score_interest`、`score_penalty`、`score_need`、`score_history`、`matched_reasons` 和 `penalty_reasons`。
- 实现附件指定的四因子总分：

  ```text
  score_total = 0.30 * score_interest
              + 0.30 * score_penalty
              + 0.30 * score_need
              + 0.10 * score_history
  ```

- 兴趣匹配使用名称、类别、活动类型和标签，并记录实际命中字段。
- 厌恶同时检查普通匹配与更强的 `avoid_when` 信号，归一化到 `[-1, 0]`。
- 隐性需求通过五项 POI 分数、类别和标签计算，当前情绪能提供精确映射权重时使用 `emotion_label_system.md` 中的人工权重。
- 历史偏好复用 `preference_score()`，按照本轮附件规则使用全部 `soft_preferences` 观察。
- 同分 POI 保持候选输入中的原始顺序，保证重复实验稳定。

## 测试覆盖

新增 9 个测试，覆盖：

- 默认状态对全部 20 个 POI 正常评分；
- 海边兴趣提升海滨 POI；
- 排队禁忌降低有排队风险的 POI；
- tired 的少走路、慢节奏、多休息点需求优先低体力高休息 POI；
- 有无 `implicit_needs` 时排序不同；
- 同一 POI 的兴趣加分和厌恶惩罚同时保留；
- 历史偏好修正；
- 空候选列表；
- `_ranking` 字段完整，且输入 POI 不被原地修改。

## 实际验证结果

- 排序模块测试：`9 passed in 0.66s`。
- 全量 pytest：`53 passed in 1.05s`。
- 测试使用 Codex 自带 Python 3.12.13，并复用 `C:\tmp\empathetic-travel-pytest` 中已有的 pytest 9.1.1；本机仍没有独立安装的 Python/Conda，不修改项目依赖文件。

## tired 示例实际结果

状态固定为 `interests=["海边"]`、`dislikes=["排队"]`、`emotion=tired`。情绪版保留 `implicit_needs=["少走路", "慢节奏", "多休息点"]`；无情绪版同时清空 `emotion` 和 `implicit_needs`。

| 名次 | 有情绪版 | 总分 | 无情绪版 | 总分 |
| ---: | --- | ---: | --- | ---: |
| 1 | 渔人码头 | 0.474625 | 星海公园 | 0.300000 |
| 2 | 星海公园 | 0.457750 | 棒棰岛 | 0.300000 |
| 3 | 棒棰岛 | 0.410125 | 莲花山观景台 | 0.300000 |
| 4 | 莲花山观景台 | 0.363500 | 滨海路 | 0.300000 |
| 5 | 滨海路 | 0.346625 | 渔人码头 | 0.300000 |

情绪需求确实改变了 Top 5 内部次序：其中体力较低的渔人码头从第 5 升到第 1。低体力、高休息分的民主广场咖啡街从第 16 升到第 6，南山旅游风情街从第 15 升到第 7。

但两版 Top 5 的 POI 集合相同，只是顺序变化。因此这次机制验证说明情绪需求已经进入分数，不能据此声称 `experiment_plan.md` 中“前 5 至少替换一个 POI”的假设条件已经满足；后续应把它作为真实的权重敏感性校准案例。

## 已知限制与设计差异

1. `TravelState.implicit_needs` 只保存字符串，不保存需求来源和权重。同一需求在不同情绪中可能有不同权重。本轮安全策略是：精确命中当前 `emotion.label` 映射时使用文档权重；其余显式或旧需求使用权重 `1.0`，不丢弃信号。
2. 旧情绪需求目前可能残留在 `implicit_needs`，排序模块无法识别并自动清理，继续沿用状态模型的已知边界。
3. 本轮附件指定的是四因子公式和 `0.30/0.30/0.30/0.10` 权重；当前 `docs/design/ranking_formula.md` 已经记录另一套五因子公式、独立 `suitable_emotions` 因子和不同历史去重规则。本轮按最新附件实现，没有擅自覆盖设计文档。进入正式实验前必须统一二者。
4. 附件的历史公式在 `preference_score()` 已包含 `strength` 后再次乘以 `observation.strength`，因此实际为强度平方效应。本轮按附件实现，但需要在公式统一时明确这是否为有意设计。
5. Step 5 的“明确不想高强度”规则仍与 `ranking_formula.md` 存在先前已记录的差异，本轮没有修改过滤逻辑。

## 下一步建议

1. 先确认以四因子实现还是五因子设计文档作为唯一排序规范，并同步另一侧。
2. 明确历史偏好是否需要强度平方，以及是否排除每个 target 的最新观察。
3. 使用 `experiment_plan.md` 的 O1-O5 状态跑离线排序，记录 Top 5 集合差异、名次变化和属性均值，不只观察单个案例。
4. Step 6 规范统一后，再补 Step 4 槽位检查或进入离线实验；不要把本轮机制运行写成用户实验结果。
