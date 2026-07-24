---
title: 待确认问题与未解决事项
created: 2026-07-07
updated: 2026-07-20
status: 动态更新, 解决了就划掉
---

# 待确认问题清单

本文档记录项目中已识别但尚未做出最终决定的问题。分为: 已有方案待实现、需导师/用户确认、纯开放问题。

---

## 一、核心设计债务与实现状态

### 1. implicit_needs 的来源追踪与生命周期

**原问题**: 旧实现无法区分用户明确需求和情绪推断需求，情绪变化后旧 `implicit_needs` 可能残留。

**候选方案**: 将 implicit_needs 从 `list[str]` 改为 `list[ImplicitNeed]`, 其中:
```python
class ImplicitNeed(BaseModel):
    need: str              # "少走路"
    source: str            # "emotion_inference" | "user_explicit"
    active: bool           # 当前是否生效
    turn: int              # 来源轮次
```
当 source=="emotion_inference" 且对应 emotion 已被替换时, 旧 need 自动标记 active=False。

**当前最小实现**: `TurnExtraction` 已增加 `explicit_needs` 输入字段，`TravelState` 已增加 `explicit_needs` 和 `emotion_inferred_needs`，`implicit_needs` 改为两者的兼容合并视图。`update_state()` 在主情绪变化时替换情绪推断需求，并保留明确需求；情绪未变化但出现慢节奏或休息约束时，会抑制冲突的“可多安排”“高活动量可接受”，不误改情绪标签。相应模型、抽取、映射和状态更新测试已覆盖。

**仍待解决**: 上述 `ImplicitNeed` 结构化方案尚未实现，单条需求仍没有来源轮次、证据、置信度、有效期和 active 状态。因此可以描述为“旧情绪需求最小清理已实现”，不能描述为“完整需求生命周期管理已实现”。

---

### 2. PreferenceObservation 缺少 target_level 字段

**问题**: 当前 PreferenceObservation.target 只存字符串("星海广场"), 无法区分这个偏好是针对:
- 具体 POI 实例 ("星海广场")
- POI 类别 ("海边"、"博物馆")
- 活动类型 ("走路"、"排队")
- 体验标签 ("安静"、"网红打卡")

**候选方案**: 增加 target_level 字段:
```python
target_level: Literal["poi_instance", "poi_category", "activity_type", "experience_tag"]
```
不同的 target_level 在 PreferenceObservation 写入时会影响其影响范围(instance 只影响一个 POI, category 影响一类 POI)。

**状态**: 候选设计, 代码未实现。修改核心模型前需要先评估对现有测试和 update_state 的影响。

---

### 3. 情绪标签集合锁定

**问题**: 旅游推荐场景不需要开放式情绪标签。偏好、场景和约束类表达如果混入 `EmotionState.label`，会让后续情绪到隐性需求、POI 排序和共情回复的边界变得模糊。

**当前方案**: `EmotionState.label` 已锁定为 `docs/design/emotion_label_system.md` 中保留的 18 个情绪/状态标签：

```python
TOURISM_EMOTION_LABELS = {
    "excited", "energetic", "hopeful", "tired", "unwell",
    "anxious", "apprehensive", "relaxed", "curious", "bored",
    "disappointed", "overwhelmed", "indecisive", "impatient",
    "grateful", "content", "nostalgic", "sentimental",
}
```

`romantic`、`celebratory`、`family_oriented`、`budget_conscious`、`introverted_seeking_solitude`、`independent`、`trend_following` 已从情绪标签中移出，应进入偏好、场景或约束字段。

**状态**: 已在 `backend/travel_recommender/models/state.py`、`docs/design/llm_extraction_prompt.md` 和相关测试中同步。固定映射现已落地到 `services/emotion_mapping.py`，标签集合本身已锁定。

---

### 4. 情绪→隐性需求映射与排序实现

**现状**: 18 个情绪/状态标签及映射已写入 `emotion_label_system.md` 并实现于 `services/emotion_mapping.py`。Step 2 会确定性补齐标准隐性需求；Step 6 和 Step 7 对旧状态提供同一映射回退。Step 5 硬过滤、固定中文同义词匹配和 Step 6 四因子排序已经实现并测试，排序公式规范统一在 `ranking_formula.md`。

**已验证**: tired 单案例中，隐性需求改变了 Top 5 内部顺序；本地回归还验证了 `excited` 在 LLM 未填 `inferred_needs` 时仍可得到正分候选和“紧凑”草案。前者 Top 5 集合没有替换，后者不是在线模型实验，因此都不能单独证明 H1 成立。

**未完成部分**: 尚未批量执行 `experiment_plan.md` 的 O1-O5，也未进行权重敏感性分析或用户评估。

**状态**: 实现完成，实验验证待执行。

---

### 5. Step 5-6 最小原型边界

**现状**: POI 加载、Step 5 硬过滤和 Step 6 Top-5 排序已经实现。当前代码使用四因子公式，不包含独立 `suitable_emotions` 因子。

**已决定**: v0.1 以当前四因子实现作为唯一排序规范；体力相关情绪需求默认进入 Step 6 降权，不仅凭 `physical_demand=高` 硬过滤。

**仍需确认**: 历史分当前存在强度平方并按全部日志条数平均的效应。应在 O1-O5 运行后决定是否改为单次强度、最新观察优先或按命中条数归一化。

**状态**: Step 5/6 范围已确定并实现；历史分公式等待实验后复评。

---

## 二、需要确认的问题

### 6. POI 数据来源和标注方式

**问题**: 大连一日游的 POI 数据从哪里来?
- 选项 A: 从携程/马蜂窝爬取(合规问题)
- 选项 B: 手工整理 20-30 个大连核心景点(工作量大但可控)
- 选项 C: 从公开数据集获取(是否有合适的中文旅游数据集?)

**影响**: 数据来源决定 POI schema 的字段粒度。爬取的数据字段多但需要清洗; 手工数据字段自由但数量少。

**状态**: 当前已采用手工整理的 20 个大连 POI，并为其完成闭合枚举和五项人工量化标注。仍缺少每条 POI 事实与评分的外部来源/核查记录；这不阻塞 Week 3 原型，但报告定稿前应补充数据来源说明或明确标为人工课程项目标注。

---

### 7. 评价指标

**问题**: 如何评估系统做得好不好?

**现状**: 评价指标、可证伪假设、离线排序对照、用户小样本问卷与记录模板已写入 `docs/design/experiment_plan.md`。

**未确定**: 实际能否招募至少 5 名参与者、何时收集数据，以及是否需要导师确认问卷与人工评分的呈现方式。

**状态**: 第二周实验设计完成；Week 3-4 执行时不得编造数据，并应保留所有原始记录。

---

### 8. Week 3 原型范围

**问题**: 4 周项目中, Week 3 是核心实现周, 具体要实现到什么程度?

**候选范围**:
- 命令行或脚本 demo: 最稳, 可展示多轮状态追踪和推荐结果变化
- FastAPI 骨架: 更接近系统, 但开发量更高
- LLM → TurnExtraction 接口: 需要先设计 JSON schema 和失败兜底
- POI 数据加载: 需要先确定 POI schema 和小规模数据来源

**已决定**:
- Step 8 使用 DeepSeek 生成受约束的共情说明，失败时降级为确定性模板。
- 当前交付入口为命令行，不实现前端或 FastAPI 服务。

**状态**: Step 2-8、固定 CLI 和 DeepSeek 交互 CLI 均已实现。Step 7 支持 Top-K 草案、最小组合约束和当前 CLI 会话内的局部替换，但仍不是完整路线规划；交互 CLI 额外独立打印 Python 生成的确定性草案。已保存四次真实在线观察案例；案例 004 推动的七项修复已通过离线测试，但相同话术在线重放和正式用户实验仍待执行。

---

### 9. missing_slots / conflicts 是否进入 TurnExtraction

**问题**: 当前 TravelState 中有 missing_slots 和 conflicts 字段, 但这些是由 State Tracker(Step 3-4)计算的, 不需要 LLM 来填。是否应该从 TurnExtraction 中移除?

**已有倾向**: missing_slots 和 conflicts 只存在于 TravelState(系统内部状态), 不进入 TurnExtraction(LLM 输出的结构)。LLM 只需要理解用户说了什么, 不需要判断缺什么。

**状态**: 倾向已明确, 在实现 Step 2 LLM prompt 时正式确定。

---

## 三、纯开放问题

### 10. 是否引入 RAG

**问题**: POI 除基本属性(名称/类别/评分)外, 是否需要引入 RAG 补充 POI 的详细信息(景点介绍、用户评论摘要)供 LLM 回复生成时参考?

**考量**:
- 有利: 回复更具体生动("星海广场有亚洲最大的城市广场, 白天可以看到跨海大桥")
- 有弊: 增加系统复杂度, 需要 POI 知识库, RAG 检索需要额外开发

**状态**: 第一版大概率不做。若后续想做, 可在报告"未来展望"部分提及。

---

### 11. 天气 API 是否集成

**问题**: 用户询问天气相关("明天会不会下雨")时, 系统是否需要实时查询天气?

**考量**:
- 有利: 体现 system 2 的 relational reasoning(INSPIRED 中的 sociable 策略)
- 有弊: 需要外部 API, 增加依赖, 且对推荐决策的影响路径不清晰

**状态**: 第一版不做。如果用户问天气, LLM 回复中礼貌说明无法查询即可。

---

### 12. 多轮对话的终止条件

**问题**: 系统如何知道"对话结束了, 可以开始生成推荐了"?

**可能方案**:
- 方案 A: 固定轮数(如 3-5 轮后自动触发推荐)
- 方案 B: LLM 判断用户意图, 识别"开始推荐"信号
- 方案 C: 用户显式触发(说"帮我推荐吧")

**状态**: 已采用“持续生成当前草案 + 用户显式确认”的组合方案。日期存在时系统持续更新推荐；槽位齐全后打印当前确定性草案；用户输入“生成最终行程”“确认行程”“就这样安排”等命令时，系统不再调用 Step 2，而是基于当前状态重新运行 Step 5-7 并展示最终确定性草案。该“最终”仅表示当前对话确认，不代表包含交通、精确时刻和实时信息的完整路线规划。

---

### 13. 报告中的实验部分内容

**问题**: 课程报告要求有实验结果和分析。本项目没有训练模型, 没有标注数据集, 实验部分写什么?

**可能方向**:
- Case study: 构造几条典型对话 → 展示有/无情绪的排序差异
- 消融实验: 去掉某个偏好模块(snapshot vs history)后的推荐变化
- 人工评估: 请同学试用, 收集反馈

**状态**: 实验结构已在 `docs/design/experiment_plan.md` 固定；Week 3-4 的任务是实现排序原型、收集真实离线/用户数据并如实报告，而不是继续虚构或预填结果。

---

## 更新日志

- 2026-07-07: 初始版本, 整理之前所有讨论中识别的待确认问题
- 2026-07-07: Codex 校准文档边界: 修正 EmotionState label 校验状态、POI 数据来源文字、Week 3 原型范围和若干“已确定”表述
- 2026-07-08: Codex 将情绪标签集合更新为已锁定的 18 个标签，并记录偏好/场景/约束类标签已移出 EmotionState。
- 2026-07-10: 第二周设计收口：更新已完成的情绪映射、POI schema、实验方案和 Week 3 最小原型边界；新增 POI 数据来源追溯与同义词匹配实现两个待处理问题。
- 2026-07-14: 同步第三周实现进度：Step 5/6 已实现；四因子公式成为 v0.1 唯一规范；保留历史强度平方、implicit_needs 来源和 O1-O5 实验为待处理问题。
- 2026-07-14: Step 4 固定槽位与冲突检查已实现；下一步调整为 Step 3-6 串联和离线实验。
- 2026-07-15: Step 7 简单行程草案已实现；明确其不包含交通路线和完整行程规划。
- 2026-07-15: 新增无 LLM 全流程命令行 demo；Step 2 与 Step 8 仍分别为手工抽取和确定性模板。
- 2026-07-20: 同步 DeepSeek 交互实现与真实案例修复；确定显式最终草案触发、完整句截断、结构化草案独立展示和数据外明显事实降级规则。
- 2026-07-20: 第二次真实案例暴露 `excited` 缺少隐性需求时排序全为零；新增确定性情绪映射、缺失槽位暂停推荐和空草案隔离，在线重放待执行。
- 2026-07-20: 保存第三次真实案例；为独自出行、低拥挤、避开打卡点、假设性疲劳询问和类型多样性表达增加 Step 2 窄范围保护，保留状态生命周期、行程多样性执行和 Step 8 稳定性问题供后续处理。
- 2026-07-20: 保存案例 004；实现抽取调试输出、室内外属性匹配、放松量化、室内休息点组合约束、会话内局部替换、Step 8 追问/拥挤表述修复，以及显式需求与当前情绪需求分离。离线测试已通过，在线重放待执行。
