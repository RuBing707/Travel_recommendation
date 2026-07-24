# 第四周 DeepSeek 交互 Demo 修复日志

阶段名称：第四周真实在线案例复盘与答辩演示加固  
记录日期：2026-07-20  
案例来源：`experiments/cases/deepseek_live_dialogue_001.md`

## 一、本轮目标

根据项目成员实际运行 `scripts/demo_interactive.py` 后提供的七轮对话，修复回复半句截断、槽位齐全后继续追问、明显数据外事实、休息要求未稳定进入节奏，以及缺少最终行程触发和确定性草案展示的问题。

本轮不实现地图、天气、RAG、前端、FastAPI、完整路线规划或未经核验的实际票价，也不扩展 `TravelState` 核心字段。

## 二、修改文件

### Python

- `backend/travel_recommender/services/llm_responder.py`
- `backend/travel_recommender/services/llm_extractor.py`
- `backend/travel_recommender/services/itinerary_builder.py`
- `scripts/demo_interactive.py`

### 测试

- `tests/test_llm_responder.py`
- `tests/test_llm_extractor.py`
- `tests/test_itinerary_builder.py`
- `tests/test_demo_interactive.py`

### 文档与实验记录

- `experiments/cases/deepseek_live_dialogue_001.md`
- `docs/design/llm_extraction_prompt.md`
- `docs/design/pipeline.md`
- `docs/context/open_questions.md`
- `docs/project_overview.md`
- `AGENTS.md`
- `docs/progress/week4_interactive_demo_hardening_log.md`

本轮没有修改 `TravelState`、POI JSON、排序公式、POI 分数或历史实验原始结果。

## 三、实现内容

1. 普通回复上限由 200 字提高到 400 字，最终草案说明上限为 600 字；超长时优先在句号、问号、感叹号或换行处结束。
2. Step 8 只允许追问 `missing_slots` 中的字段；槽位为空但回复仍含问号时，自动降级为确定性模板。
3. Step 8 输入增加 POI 室内外、体力、拥挤、预算等级、停留时长、标签和描述等可信字段。
4. 回复出现输入中未提供的明显票价金额或设施关键词时，自动拒绝并降级，避免复现“门票约 400 元”“有观光车”等说法。
5. CLI 在槽位齐全后独立打印 Python 生成的当前行程草案，不把 LLM 自由文本当作确定性结果。
6. CLI 增加“生成最终行程”“确认行程”“就这样安排”等触发；该命令不调用 Step 2，也不增加状态轮次。
7. 对真实案例中的步行、安排过满、中间休息和网红打卡表达增加窄范围本地标准化；单独的“可以”只能确认现状，不能猜测新预算。
8. Step 7 可从 `implicit_needs` 或 `hard_constraints` 识别慢节奏和多休息点；普通 `dislikes` 不直接改变既有消融实验节奏基线。

## 四、关键设计决策

1. LLM 负责共情措辞，Python 负责独立展示地点顺序、建议停留时长、节奏和备注。
2. 当前不新增 `start_time`，所以“10点出发”不能进入确定性时间轴；终端必须明确该草案不含交通和精确时刻。
3. POI 数据没有实际票价，不以常识补充金额；用户只得到预算等级层面的解释。
4. POI 数据没有“网红程度”字段，当前只保存该偏好，不宣称能够精确过滤所有网红地点。
5. 原始在线输出永久保留，修复后结果另行追加，不能覆盖或伪装为同一次实验。

## 五、测试与验证

本轮新增 8 个回归测试，覆盖完整句截断、400/600 字限制、无依据票价降级、槽位齐全后禁止追问、最终模式、显式休息节奏、本地抽取标准化和最终命令不重复抽取。

最新全量测试实际结果：

```text
........................................................................ [ 75%]
.......................                                                  [100%]
95 passed in 0.62s
```

`scripts/demo_full_pipeline.py` 已重新运行并正常退出，原有 Step 3-7 链路未报错。

## 六、已知限制

1. 修复后尚未使用有效 DeepSeek 密钥重放七轮案例，因此不能声称在线问题已经全部消失。
2. Prompt 和有限后处理不能形式化证明 LLM 永不产生其他幻觉；答辩演示仍应保留确定性模板和固定 Demo。
3. 没有 `start_time`、实际费用、交通和实时开放字段，不能输出精确到小时的完整日程或总费用。
4. “网红打卡”只有用户偏好记录，当前 POI schema 没有直接对应的流行度字段。
5. 原始案例只有一名项目成员的一次运行，不代替 H2 至少 5 名参与者的用户实验。

## 七、下一步

1. 使用安全的新密钥按案例原七轮话语重放，再输入“生成最终行程”。
2. 将修复后完整终端输出追加到案例文件，并逐项填写八条验收标准的通过或失败。
3. 若仍有数据外事实，优先收紧 Step 8 为更短的共情开场，并完全使用确定性模板解释推荐。
4. 在线案例通过后停止扩展代码，完成人工合理性评分、H2 小样本实验、最终报告和答辩 PPT。
