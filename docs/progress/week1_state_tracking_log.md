# Week 1 状态追踪阶段日志

当前阶段准确命名：多轮用户状态追踪模块 v0.1

记录日期：2026-07-03

## 本阶段目标

围绕“无训练的共情式旅游对话推荐系统”的第一周范围，完成文献理解后的状态数据结构设计、状态更新原型、单元测试、演示脚本和本地运行依赖说明。

当前仍只支持：大连单城市一日游。

当前没有实现：LLM 调用、推荐排序、RAG、地图、实时天气、前端、完整行程规划。

## 已完成内容

### 1. 文献与项目理解

- 阅读并整理了 `AGENTS.md`、`docs/project_overview.md`、`docs/research_notes/paper_reading_notes.md`。
- 阅读了 ECR 论文 `docs/papers/Towards empathetic conversational recommender system.pdf`。
- 明确 ECR 可迁移思想：
  - 情绪不只用于回复语气，也应影响推荐理解。
  - 用户对实体的情绪反馈不能简单等同于“提到即喜欢”。
  - 推荐逻辑与自然语言回复应分工。
- 明确 ECR 中依赖训练的部分不能照搬：
  - 情绪分类器训练。
  - emotion-aware entity representation。
  - 生成模型微调。
  - ReDial/IMDb 电影数据上的实验结论不能直接当作旅游结论。

### 2. Pydantic 数据模型

新增并实现：

- `backend/travel_recommender/models/state.py`
- `backend/travel_recommender/models/__init__.py`
- `backend/travel_recommender/__init__.py`

核心模型：

- `TravelState`
  - 多轮对话中的持久用户状态。
  - 限制第一版只能是 `city="大连"` 和 `duration_days=1`。
- `TurnExtraction`
  - 单轮用户输入的结构化抽取结果。
  - 目前由测试和脚本手工构造，尚未接入 LLM。
- `PreferenceObservation`
  - 历史偏好观察日志中的一条记录。
  - 保存 target、operation、sentiment、strength、source_text、emotion。
- `EmotionState`
  - 当前主情绪及其推断出的旅行需求。
- `UpdateOperation`
  - 当前包含 `set`、`add`、`remove`、`clear`、`confirm`、`reject`。
  - 尚未包含 `strengthen`、`weaken`、`override`。

### 3. 状态设计文档

补充并多轮修订：

- `docs/design/travel_state.md`

文档中已明确：

- `interests` / `dislikes` 是当前聚合后的浅层快捷标签。
- `soft_preferences` 是历史观察日志，不是当前聚合偏好画像。
- `sentiment + strength` 的偏好分数规则：
  - `positive -> +strength`
  - `negative -> -strength`
  - `neutral -> 0`
  - `unknown -> 0`
- `implicit_needs` 当前会自动合并 `emotion.inferred_needs`，但不代表隐性需求应永久累计。
- 长期方案包括：
  - `preference_observations`
  - `preference_profile`
  - 结构化硬约束
  - 操作枚举拆分
  - 可追踪 `implicit_needs`
  - 带时间权重的偏好聚合

### 4. 第一版 update_state

新增：

- `backend/travel_recommender/state_update.py`

实现函数：

- `update_state(state: TravelState, extraction: TurnExtraction) -> TravelState`
- `preference_score(observation: PreferenceObservation) -> float`

当前支持的状态更新规则：

- `travel_date`、`budget_yuan`、`emotion`：
  - 本轮有新值则覆盖旧值。
  - 本轮未提供则保留旧值。
- `city`、`duration_days`：
  - 保持模型限制，不允许被清空为非法状态。
- `companions`、`interests`、`dislikes`、`hard_constraints`：
  - 合并新旧内容，去空、去重，保持首次出现顺序。
- `soft_preferences`：
  - 默认 append-only，作为历史观察日志。
- `PreferenceObservation` 对快捷标签的影响：
  - 正向明确观察加入 `interests`。
  - 负向明确观察加入 `dislikes`。
  - `neutral` 和 `unknown` 不直接改变快捷标签。
  - 最新明确观察改变方向时，从另一侧快捷标签移除 target。
- `turn_count`：
  - 每处理一轮加 1。

当前安全保留的问题：

- `implicit_needs` 无法区分“用户明确表达”和“情绪推断”，因此未实现旧情绪需求清理。
- `TurnExtraction` 没有 `missing_slots` 和 `conflicts` 字段，因此 update_state 暂时保留旧值。

### 5. 单元测试

新增并运行：

- `tests/test_travel_state_models.py`
- `tests/test_update_state.py`

覆盖内容：

- Pydantic 校验。
- 大连单城市限制。
- 一日游限制。
- 单值字段覆盖。
- 未提及字段保留。
- 列表合并去重。
- `soft_preferences` 追加历史。
- 正负向观察影响 `interests` / `dislikes`。
- `neutral` / `unknown` 不改变快捷标签。
- “星海广场会不会太晒”不会直接把星海广场加入 `dislikes`。
- `REMOVE` 和 `CLEAR` 在当前模型允许范围内工作。
- 偏好分数转换规则。

最近一次测试结果：

```text
22 passed
```

### 6. 演示脚本

新增：

- `scripts/demo_state_tracking.py`

脚本手工构造 5 轮 `TurnExtraction`，每轮调用 `update_state` 并打印：

- 更新前后 diff。
- `interests`
- `dislikes`
- `soft_preferences`
- `emotion`
- `implicit_needs`
- 完整 `TravelState`

5 轮示例：

1. “我周六想在大连玩一天。”
2. “和朋友一起，预算500。”
3. “最近有点累，不想走太多路。”
4. “想看看海，也想找个咖啡馆坐坐。”
5. “星海广场会不会太晒？我不太想暴晒排队。”

演示结果符合预期：

- 第 5 轮中 `暴晒` 和 `排队` 进入 `dislikes`。
- `星海广场` 作为 `unknown` observation 保留在 `soft_preferences`。
- `星海广场` 没有直接进入 `dislikes`。

### 7. 本地环境依赖

新增：

- `requirements.txt`
- `environment.yml`

当前依赖：

- `pydantic`
- `pytest`
- `fastapi`
- `uvicorn`

推荐创建 conda 环境：

```powershell
conda env create -f environment.yml
conda activate empathetic-travel
python -m pytest
```

或手动安装：

```powershell
conda create -n empathetic-travel python=3.11 -y
conda activate empathetic-travel
pip install -r requirements.txt
python -m pytest
```

## 关键设计决策

1. `interests` 和 `dislikes` 保存当前聚合后的浅层快捷标签，用于快速查看用户当前正负偏好。
2. `soft_preferences` 保存历史观察日志，不是当前聚合偏好画像。
3. 偏好分数规则：
   - `positive -> +strength`
   - `negative -> -strength`
   - `neutral -> 0`
   - `unknown -> 0`
4. 不确定表达不应直接解释为拒绝。例如“星海广场会不会太晒”只记录为 `unknown` observation，不直接加入 `dislikes`。
5. `implicit_needs` 当前无法区分显式来源和情绪推断来源，因此 `update_state` 暂不自动清理旧情绪需求。
6. `hard_constraints` 当前仍为 `list[str]`，后续过滤阶段需要设计结构化硬约束。
7. 当前尚未接入自然语言到 `TurnExtraction` 的自动抽取；测试和演示脚本仍手工构造 `TurnExtraction`。

## 当前项目边界

已经完成：

- 文献理解。
- 状态结构设计。
- 状态更新原型。
- 单元测试。
- 演示脚本。
- 本地环境依赖文件。

尚未完成：

- LLM 抽取。
- FastAPI 接口。
- POI 数据结构和示例数据。
- 推荐过滤与排序。
- RAG。
- 行程规划。
- 前端。
- 地图。
- 实时天气。

## 已知设计债务

1. `soft_preferences` 实际是历史观察日志，长期建议改名为 `preference_observations`。
2. 当前缺少 `preference_profile`，因此还没有真正的当前聚合偏好画像。
3. `hard_constraints` 仍是 `list[str]`，后续过滤需要结构化约束模型。
4. `implicit_needs` 无法区分显式需求和情绪推断需求。
5. `UpdateOperation` 同时服务槽位和偏好，长期建议拆分。
6. `missing_slots` 和 `conflicts` 当前只存在于 `TravelState`，`TurnExtraction` 不能表达本轮更新。

## 下一步建议

优先级从高到低：

1. 补充 `docs/design/pipeline.md`，明确当前系统流程和模块边界。
2. 设计 POI schema，但只做数据结构，不做完整推荐。
3. 实现最小 LLM 抽取接口前，先设计抽取 prompt 输出 JSON schema。
4. 为 `TurnExtraction` 是否增加 `missing_slots`、`conflicts` 做一次小评审。
5. 后续若进入推荐阶段，先实现规则过滤和简单排序，不直接做完整 RAG 或行程规划。

## 2026-07-03 项目治理补强记录

本轮目标：检查并补强现有项目治理与记录体系，避免后续 Codex 工作缺少上下文、重复建档或越过阶段边界。

修改文件：

- `AGENTS.md`
- `docs/progress/week1_state_tracking_log.md`
- `docs/design/travel_state.md`
- `docs/templates/codex_task_template.md`

治理结论：

- 保留 `docs/progress/week1_state_tracking_log.md` 作为当前阶段日志，不新增重复的 `dev_log.md`。
- 不新增 ADR-001，因为“当前偏好状态与历史观察分离”已经由 `travel_state.md` 和本日志记录；新增 ADR 会与现有文档职责重复。
- 新增任务模板 `docs/templates/codex_task_template.md`，因为项目中没有等价模板。

文档一致性修正：

- 修正 `travel_state.md` 中“尚未实现真正状态更新函数”的过期描述。
- 修正 `travel_state.md` 中“偏好分数转换尚未实现”的过期描述。
- 保持未实现功能的边界说明：LLM 抽取、推荐、RAG、行程规划、前端、时间衰减、向量聚合仍未实现。

测试说明：

- 本轮只修改文档和模板，没有修改 Python 代码或测试，因此未重新运行 pytest。
