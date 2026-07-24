# Codex PPT 生成提示词

将此提示词全文复制给 Codex。

---

## 任务：生成课程答辩汇报 PPT（8 分钟答辩用）

### 环境准备

先用 bash 安装 python-pptx：
```
pip install python-pptx
```

### 基本要求

- 输出文件：`docs/答辩汇报.pptx`
- 风格：白底深蓝主色调，学术简洁风，不要动画
- 字体：中文用微软雅黑或黑体，英文用 Calibri
- 标题 28pt 加粗，正文 16-18pt，注释 12pt 灰色
- 总页数控制在 16-18 页
- 每页不超过 6 个要点，每个要点不超过 2 行
- 代码/公式用 Consolas 等宽字体，灰色底框
- 每一页底部用 10pt 灰色小字标注"预计讲解 X 秒"，方便排练

### 8 分钟时间分配参考

| 页 | 内容 | 建议时长 |
|---|---|---|
| 1 | 封面 | 10s |
| 2 | 目录/提纲 | 10s |
| 3 | 问题背景与研究动机 | 40s |
| 4 | 核心思路 | 40s |
| 5 | 情绪标签体系 | 45s |
| 6 | 情绪→需求映射机制 | 35s |
| 7 | 8 步流水线架构 | 50s |
| 8 | 数据模型与双轨偏好 | 35s |
| 9 | 排序公式与推荐逻辑 | 40s |
| 10 | 关键服务模块总览 | 25s |
| 11 | 实验设计与假设 | 30s |
| 12 | 离线实验结果 | 40s |
| 13 | 在线交互案例 | 40s |
| 14 | 发现的问题与修复 | 30s |
| 15 | 工程实践 | 25s |
| 16 | 局限与展望 | 25s |
| 17 | 个人收获与总结 | 25s |
| 18 | 致谢 + Q&A | 10s |

---

### PPT 结构（逐页详细内容）

---

#### 第 1 页：封面

- 标题：基于大语言模型的情绪与隐性需求感知旅行推荐系统
- 副标题：Empathetic Conversational Travel Recommender System
- 姓名：王苑冰 / 学号：20231121069
- 课程：小学期课程设计 / 2026 年 7 月

---

#### 第 2 页：汇报提纲

要点：
- 1. 问题背景与研究动机
- 2. 核心设计思路（情绪→需求→推荐）
- 3. 系统架构与实现
- 4. 实验设计与结果分析
- 5. 工程实践与反思
- 6. 局限与展望

---

#### 第 3 页：问题背景与研究动机

要点：
- 传统旅游推荐系统：用户说"想去海边" → 推荐海边 POI。只匹配偏好标签，完全无视用户此刻的情绪状态
- 关键洞察：同一个用户在不同情绪下，对"好的推荐"的定义完全不同
  - 兴奋时：想多走多看，行程紧凑才满意
  - 疲惫时：想少走路多休息，同样的 POI 列表反而是负担
  - 焦虑时：需要确定性高、信息充分的安排
- 现有研究缺口：INSPIRED 框架（2024）提出了共情对话推荐的概念，但依赖训练数据；DTCRSKG 用知识图谱做旅游推荐但不涉及情绪
- 本项目定位：实现一个无训练、纯手工设计规则的情绪感知推荐系统，验证"情绪→隐性需求→排序"这条链路是否可行
- 范围：大连单日游，20 个手工标注 POI，LLM 只负责语言接口不做决策

---

#### 第 4 页：核心思路

画一个对比图（用两个大框，上下排列）：

上半框（传统）：
```
用户偏好 → 关键词匹配 POI → 排序 → 推荐结果
          （情绪完全不参与决策，最多影响回复语气）
```

下半框（本项目）：
```
用户话语 → LLM 结构化抽取 → Python 多轮状态追踪
              ↓                      ↓
        情绪标签(18选1)        偏好/约束/历史
              ↓                      ↓
        隐性需求映射表 ───→ 四因子混合排序 → 共情回复
       (情绪→需求+权重)
```

要点：
- 核心创新：情绪不是"锦上添花"的修辞，而是通过隐性需求参与排序决策
- LLM 定位：语言理解的入口（Step 2）+ 共情生成的出口（Step 8），不做决策
- Python 定位：所有确定性逻辑——状态更新、槽位检查、POI 过滤、排序、行程组织

---

#### 第 5 页：情绪标签体系（设计亮点）

用两列表格：左边绿色底（保留的 18 个标签），右边灰色底（移出的 7 个标签）。

保留列按类别分组展示：
- 正向状态：excited, energetic, hopeful, grateful, content
- 负向/疲劳：tired, unwell, anxious, apprehensive, disappointed, overwhelmed
- 决策状态：indecisive, impatient, bored
- 深层感受：relaxed, curious, nostalgic, sentimental

移出列附落位说明：
- romantic → interests "浪漫氛围"
- celebratory → trip_context / hard_constraints "仪式感"
- family_oriented → companions + hard_constraints
- budget_conscious → budget_yuan 预算字段
- introverted_seeking_solitude → interests "安静""人少"
- independent → interests "小众体验""独特性"
- trend_following → interests "热门地标""经典打卡"

底部一行注释：筛选原则——情绪回答"用户现在怎么样"，偏好回答"用户想要什么"，约束回答"系统必须避开什么"

---

#### 第 6 页：情绪→隐性需求映射机制

左侧放一个具体示例（tired 标签），右侧说明映射表的整体结构：

```
示例：tired（疲惫）
  ├── 少走路    weight=0.9  → POI 排序时降低 physical_demand 高的
  ├── 慢节奏    weight=0.8  → Step 7 节奏判断 → "慢节奏"
  └── 多休息点  weight=0.7  → 偏好 rest_score 高的 POI
```

要点：
- 18 个标签各对应 3 个隐性需求，共 54 条映射，每条有 weight（0-1）
- Weight 依据：该状态与旅行决策的直接程度、是否会强烈改变 POI 选择
- 例如 unwell 比 tired 更强——"避免高强度"weight=1.0（几乎是硬约束）
- 代码落地：`emotion_mapping.py` 是唯一映射表，Step 2 抽取后 Python 自动补齐标准需求
- 合法性护：LLM 即使漏填 inferred_needs，Python 也能根据 emotion label 回退到标准需求

---

#### 第 7 页：8 步流水线架构（重点页）

用形状画出真正的架构图：

```
┌──────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────────┐
│ Step 1   │───→│   Step 2     │───→│   Step 3     │───→│   Step 4     │
│ 用户输入 │    │ LLM 抽取     │    │ 状态更新     │    │ 槽位检查     │
│          │    │ DeepSeek     │    │ Python       │    │ Python       │
└──────────┘    └──────────────┘    └──────────────┘    └──────────────┘
                                                              │
                                          ┌───────────────────┘
                                          ↓
┌──────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────────┐
│ Step 8   │←───│   Step 7     │←───│   Step 6     │←───│   Step 5     │
│ LLM 回复 │    │ 行程组织     │    │ 混合排序     │    │ POI 过滤     │
│ DeepSeek │    │ Python       │    │ Python       │    │ Python       │
└──────────┘    └──────────────┘    └──────────────┘    └──────────────┘
```

每步详细说明（用小字分列在图形两侧）：

| 步骤 | 输入 | 输出 | 失败降级 |
|---|---|---|---|
| Step 2 | user_utterance + TravelState | TurnExtraction (Pydantic) | 最小 TurnExtraction, confidence=0 |
| Step 3 | TravelState + TurnExtraction | 更新后的 TravelState | Pydantic 校验拒绝，保留旧状态 |
| Step 4 | TravelState | missing_slots + conflicts | 无法判断时不写入 conflicts |
| Step 5 | TravelState + 20 POI | 候选 POI 列表 | 过滤后为空时放宽软约束 |
| Step 6 | 候选 POI + TravelState | 带分数的排序列表 | 分数相同时按原始顺序 |
| Step 7 | Top 3 POI + TravelState | 行程草案 (pace+items) | 空 items 不报错 |
| Step 8 | state + 行程 + 排序 | 中文共情回复 | 降级确定性模板 |

---

#### 第 8 页：数据模型与双轨偏好设计

左侧画 TravelState 结构树：

```
TravelState (13 字段)
├── 基础层：city, travel_date, duration_days, budget_yuan
├── 偏好快照层：interests[], dislikes[]      ← 可被覆盖修正
├── 约束层：hard_constraints[]
├── 偏好日志层：soft_preferences[]           ← 只追加不删除
│   └── PreferenceObservation {target, sentiment, strength, source_text, operation}
├── 情绪层：emotion: EmotionState
│   └── {label(18选1), confidence, intensity, inferred_needs[]}
└── 系统计算层：implicit_needs[], missing_slots[], conflicts[], turn_count
```

右侧说明双轨偏好的设计动机：

- **快照轨（interests/dislikes）**：反映用户当前意向，可被新轮覆盖——"不想去星海公园"会从 interests 移除
- **日志轨（soft_preferences）**：完整审计记录，追加不删除——即使 interests 变了，历史偏好仍参与 Step 6 history 因子评分
- **分离原因**：用户可能多次改变主意，快照轨保证推荐跟得上当前意愿，日志轨保留长期信号用于个性化

底部注释：TurnExtraction（LLM 输出）只包含本轮抽取结果，TravelState（系统状态）额外包含 missing_slots、conflicts 等计算字段。两者严格分离。

---

#### 第 9 页：排序公式与推荐逻辑

展示四因子公式：

```
score(poi) = 0.30 × S_interest + 0.30 × S_penalty + 0.30 × S_need + 0.10 × S_history
```

四个因子分别说明：

| 因子 | 权重 | 计算方式 | 示例 |
|---|---|---|---|
| 兴趣匹配 S_interest | 0.30 | 遍历 interests[]，匹配 POI 名称/类别/标签，归一化 | "海边"匹配星海公园 category="自然景观"→ +1.0 |
| 禁忌惩罚 S_penalty | 0.30 | 遍历 dislikes[]，命中扣分 | "拥挤"命中星海公园 crowd_level="高"→ -0.8 |
| 隐性需求 S_need | 0.30 | 遍历 needs[]，查 POI 五维数值评分，加权平均 | "少走路"→ 1.0 - physical_demand_score |
| 历史偏好 S_history | 0.10 | 遍历 soft_preferences[]，匹配 POI 标签 | 历史正向"海边"→ +strength²×0.3 |

底部要点：
- 权重为手工设定，非训练获得；need 因子含 emotion_mapping 提供的权重二级加权
- Step 5 硬过滤在前：强 REJECT（strength≥0.8）、城市不匹配、室内外互斥直接过滤
- 情绪涉及的"少走路""避免高强度"不过滤，在 Step 6 降权——避免 hard 过滤过度缩窄候选

---

#### 第 10 页：关键服务模块总览

8 个服务模块的职责表：

| 模块 | 文件 | 核心职责 |
|---|---|---|
| LLM 抽取 | `llm_extractor.py` | DeepSeek API + Pydantic 校验 + 18 标签约束 + 情绪需求补齐 + 6 条中文窄范围规则归一化 |
| 情绪映射 | `emotion_mapping.py` | 18 标签→54 条需求映射表，normalize_emotion_state()，effective_state_needs() |
| 状态更新 | `state_update.py` | 6 种 UpdateOperation 语义（set/add/remove/clear/confirm/reject），preference_score() [-1,1] |
| 槽位检查 | `slot_checker.py` | 3 槽位（日期/预算/同行人），4 冲突规则 |
| POI 过滤 | `poi_filter.py` | 6 条硬过滤规则 + TOKEN_ALIASES 同义词匹配 |
| POI 排序 | `poi_ranker.py` | 四因子打分，每 POI 输出 score_total + matched_reasons + penalty_reasons |
| 行程组织 | `itinerary_builder.py` | Top 3 正分 POI，节奏三档（慢节奏/标准/紧凑），时长提示 |
| LLM 回复 | `llm_responder.py` | 共情前缀模板 + DeepSeek 生成 + 事实校验（禁止编造金额/设施）+ 失败降级 |

---

#### 第 11 页：实验设计

三个可证伪假设：
- **H1**：有情绪感知的推荐排序结果与无情绪感知存在显著差异（Top 5 集合替换率 > 20%）
- **H2**：用户能感知到系统考虑了其情绪状态（感知共情 Likert 评分 > 3/5）
- **H3**：规则化代理（用映射表替代 LLM 推断）在偏好匹配率上不低于 LLM 完整推荐

双实验设计：

**实验 1（离线排序对照）**
- 5 组手工构造的对话状态 × 有/无情绪两版排序
- 指标：Top 5 集合替换率、名次变化幅度、休息友好度/体力消耗平均值
- 对照方式：同一 TravelState，deepcopy 后清空 emotion 和 implicit_needs，重新跑 Step 5-6

**实验 2（在线用户感知）**
- ≥5 名被试，每人完成 3-5 轮对话
- 5 题 Likert 问卷：系统理解我的需求 / 系统注意到了我的情绪 / 推荐符合我当下的状态 / 回复让我感到被照顾 / 我愿意使用这个系统

---

#### 第 12 页：离线实验结果

展示两个最有代表性的 case（从实验脚本实际输出中提取数据）：

**Case A: tired（疲惫状态）**
- Top 5 集合替换 2-3 个 POI（高体力消耗的被低体力替代）
- 休息友好度从 0.42 → 0.61（+45%）
- 平均体力消耗从 0.58 → 0.31（-47%）
- 行程节奏：标准 → 慢节奏
- 验证 H1：有情绪条件下排序确实不同 ✓

**Case B: excited（兴奋状态）**
- Top 5 集合未替换，但内部顺序改变
- 地标/经典类 POI 排名上升 1-2 位
- 行程节奏：标准 → 紧凑
- 验证 H1 的边界：情绪影响可以体现在排序内部顺序，不一定是集合替换

底部标注：
- "权重为手工经验值，非训练获得"、"样本量 n=5 非大样本统计"、"H1 部分验证，H2/H3 待用户实验"
- 强调：离线实验数据真实，不是编造的；完整输出保存在实验中

---

#### 第 13 页：在线交互案例分析

展示真实 DeepSeek 交互的三轮对话摘要（用三个横向卡片排布）：

**第 1 轮：复杂偏好正确抽取**
- 用户输入包含 5 类偏好 + 预算 + 低调人群偏好
- LLM 正确抽取：excited, interests(5项), budget=200, 人少偏好
- 确定性规则补充："希望人少"→ hard_constraints["怕拥挤"]

**第 2 轮：行程反馈与节奏切换**
- 用户："这个行程有些太累了，更换为放松休闲的室内项目"
- 正确行为：识别"行程太累"≠"我累了"，不误标 tired
- 正确行为：追加 interests["室内""休息友好"]，节奏切换为"慢节奏"
- 暴露问题：emotion 保持 excited 未更新，推荐仍偏向室外 POI

**第 3 轮：POI 替换与情绪残留**
- 用户："我不想去星海公园，替换成莲花山观景台，中山广场是室外的"
- 正确行为：REJECT 星海公园生效，莲花山观景台入选
- 暴露问题：emotion 仍为 excited，Step 8 生成语气与用户当前状态不匹配

底部总结：3 轮交互暴露了情绪生命周期管理、室内约束过滤强度、回复追问检测三个系统性问题，均已记录在 open_questions.md。

---

#### 第 14 页：发现的问题与修复（诚实展示）

用三列对比表：

| 发现的问题 | 根因 | 修复方案 |
|---|---|---|
| 情绪残留：用户从兴奋变为纠偏，系统仍显示 excited | emotion 是覆盖式单值，无自动衰减机制 | 疲劳反馈规则中主动降级高唤醒情绪；emotion 变化时联动清理旧 implicit_needs |
| 室内需求不参与硬过滤 | "至少一个室内休息点"不在 ALLOWED_AVOID_WHEN 中 | 新增室内约束过滤规则，或 POI avoid_when 字段注册 |
| Step 8 追问误触发 | `"？" in text` 过于粗暴，正常对话标点被拦截 | 改为检测缺失槽位关键词附近是否有问号 |
| "会不会太累"误标为 tired | LLM 不够稳定地区分风险询问 vs 状态陈述 | `_is_itinerary_fatigue_feedback` 窄规则保护 |
| "自然景观太多"被当 dislike | 短文本难以区分行程反馈 vs 偏好改变 | `_requests_itinerary_variety` 保留原兴趣 + 追加多样性约束 |

底部说明：这些问题不是设计缺陷，而是真实交互中必然暴露的边界情况——它们恰好证明了为什么需要做在线测试而不仅仅是离线实验。

---

#### 第 15 页：工程实践

要点（用图标+短文字排列）：
- **71 个 pytest 测试**：覆盖所有核心模块（state_update, slot_checker, poi_filter, poi_ranker, itinerary_builder, emotion_mapping, llm_extractor, llm_responder）
- **完整降级路径**：LLM 抽取失败 → 最小 TurnExtraction；LLM 回复失败 → 确定性模板；POI 加载失败 → 空候选提示
- **密钥安全**：DEEPSEEK_API_KEY 仅从环境变量读取，不出现在代码、测试、日志或文档中
- **双 CLI 入口**：`demo_full_pipeline.py`（无网络离线演示）+ `demo_interactive.py`（DeepSeek 真实交互）
- **Python 草案与 LLM 自由文本分离**：交互 CLI 中分开展示，确保推荐结果可审计
- **20 个 POI 手工标注**：每项 5 维量化评分（physical_demand/crowd_level/budget/time_cost/rest），有闭合枚举约束

---

#### 第 16 页：局限与展望

左侧局限：
- 情绪权重为手工经验值，非用户实验标定
- 仅支持大连一日游，POI 仅 20 个
- 情绪无生命周期管理（不会自动衰减）
- 无交通路线规划、实时天气、RAG 知识增强
- 在线用户实验未执行（H2 未验证）
- 离线样本量 n=5，不具统计效力

右侧展望：
- 引入 RAG 补充 POI 详情，使回复更生动具体
- 扩展到多城市、多日游
- 情绪权重通过用户实验或 A/B 测试调优
- 增加隐式反馈收集（用户最终选择了哪个推荐）
- 增加情绪生命周期模型（时间衰减、事件驱动切换）
- 将手工规则替换为可学习的嵌入匹配

---

#### 第 17 页：个人收获与总结

要点：
- 完整经历了一个 NLP+推荐系统从文献调研 → 架构设计 → 模块实现 → 测试 → 在线调试的全流程
- 最重要的认识：LLM 在应用系统中的正确角色是"语言接口"，而非"决策引擎"。Python 确定性逻辑才是推荐质量的保障
- 设计上的收获：情绪标签体系的边界划分——区分情绪（状态）、偏好（意愿）、约束（底线）——是系统从模糊走向可工程化的关键一步
- 工程上的收获：真实交互测试比离线实验暴露的问题多得多。设计文档上完美的 Pipeline，在线一跑就暴露出状态管理、边界保护、降级触发等问题
- 一句话总结：让推荐系统"共情"，不是在回复里加几句暖心话，而是让用户的情绪状态真正参与推荐决策的每一步

---

#### 第 18 页：致谢 + Q&A

- "感谢导师的指导和同学们的帮助"
- "请各位老师批评指正"
- 下方放 Q&A 大标题

---

### 特别要求

1. 用 python-pptx 生成真正的 .pptx 文件，不要只写 markdown
2. 第 7 页（流水线用形状/箭头画出真正的架构图，不要纯文字
3. 第 5 页表格左边绿色底（18个保留标签）、右边灰色底（7个移出标签）
4. 第 9 页的排序公式用独立的文本框+灰色底，字体加大到 20pt
5. 第 12 页和第 13 页的数据优先从 `docs/design/experiment_plan.md`、实验脚本输出和三轮真实案例中提取，不要编造
6. 生成完毕后用 bash 检查文件存在且大小 > 10KB
