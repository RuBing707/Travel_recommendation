# Week 3 排序规范与进度文档统一日志

当前阶段准确命名：第三周最小原型实现

记录日期：2026-07-14

## 本轮目标

统一 Step 5/6 的设计规范、实际代码行为和项目进度文档，消除“代码已经实现但文档仍写未实现”以及“四因子代码与五因子文档并存”的冲突。

本轮只修改文档，不修改 Python 代码、测试、状态模型或 POI 数据。

## 修改文件

- `AGENTS.md`
- `docs/project_overview.md`
- `docs/design/ranking_formula.md`
- `docs/design/pipeline.md`
- `docs/design/experiment_plan.md`
- `docs/context/open_questions.md`
- `docs/progress/week3_ranking_spec_alignment_log.md`

## 统一后的关键决策

1. Step 6 v0.1 采用当前已测试的四因子公式：

   ```text
   score_total = 0.30 × score_interest
               + 0.30 × score_penalty
               + 0.30 × score_need
               + 0.10 × score_history
   ```

2. `suitable_emotions` 不作为独立第五因子。情绪通过 `implicit_needs` 和当前情绪对应的需求权重进入 `score_need`。
3. Step 5 不因 `physical_demand=高` 自动过滤。体力相关情绪需求默认由 Step 6 降权；只有强 `REJECT` 或明确硬约束命中 `avoid_when` 才排除。
4. `soft_preferences` 当前全部参与历史分，不排除最新观察。
5. 当前历史贡献为 `preference_score × strength × 0.3`，因此明确正负观察存在强度平方效应；分数再除以全部历史日志条数。
6. 强度平方是当前已测试行为，但尚未证明合理，保留为 O1-O5 实验后的复评项。

## 进度修正

- 已实现并验证：Step 3 状态更新、POI 加载、Step 5 硬过滤、Step 6 四因子排序。
- 已设计但尚未实现：Step 2 自动抽取、Step 4 槽位检查、Step 7 行程草案、Step 8 回复生成。
- 已设计但尚未正式执行：O1-O5 离线对照与用户感知实验。
- tired 单案例只证明情绪需求进入排序并改变名次，不能写成 H1 已成立。

## 文档一致性修正

- `ranking_formula.md` 从五因子设计稿改为与代码一致的实现规范。
- `pipeline.md` 更新 Step 5/6 状态、实际输出结构和体力约束语义。
- `experiment_plan.md` 删除独立 `E(p)` 对照描述，并更新可计算需求与实验前置状态。
- `AGENTS.md` 和 `project_overview.md` 更新为第三周最小原型阶段。
- `open_questions.md` 将 Step 5/6 从“尚未实现”改为“实现完成、实验待执行”。

## 验证结果

- 本轮未修改 Python 代码，因此没有新增测试。
- 文档修改前已运行全量测试：`53 passed in 1.05s`。
- 完成后进行了关键词一致性检查，确认当前治理与设计文档不再把 Step 5/6 描述为尚未实现。

## 已知限制

1. `implicit_needs` 仍无法区分用户显式需求和情绪推断需求，旧需求可能残留。
2. 历史分的强度平方和归一化方式仍需实验复评。
3. 当前只有 tired 单案例机制输出，O1-O5 尚未执行。
4. Step 4 尚未实现，Step 3-6 还没有端到端演示脚本。

## 下一步建议

1. 实现 Step 4 槽位与冲突检查。
2. 串联 Step 3、POI 加载、Step 5 和 Step 6，形成确定性演示脚本。
3. 执行 O1-O5 离线实验并如实记录 Top 5 集合、名次和属性变化。
4. 根据实验结果决定是否调整历史分语义或四因子权重。
