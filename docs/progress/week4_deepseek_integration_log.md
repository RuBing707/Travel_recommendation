# 第四周 DeepSeek Step 2/8 接入日志

阶段名称：第四周最小 LLM 接入与答辩演示补全  
记录日期：2026-07-18  
实现范围：Step 2 NLU、Step 8 NLG、交互式 CLI 及失败降级

## 一、本轮目标

在不修改 Step 3-7 确定性逻辑的前提下，使用 DeepSeek Chat Completions 接入自然语言到 `TurnExtraction` 的结构化抽取，以及基于状态、排序理由和简单行程草案的共情回复生成，并提供可循环运行的命令行入口。

本轮没有实现前端、地图、天气、RAG、训练、微调或完整行程规划，也没有修改状态模型、状态更新规则、过滤规则、排序公式或 POI 数据。

## 二、新增文件

- `backend/travel_recommender/services/llm_client.py`：使用 `requests` 调用 DeepSeek，支持 JSON/文本响应、一次重试和统一异常。
- `backend/travel_recommender/services/llm_extractor.py`：构造带当前状态的 Step 2 prompt，用 Pydantic 校验返回结果，失败时返回最小 extraction。
- `backend/travel_recommender/services/llm_responder.py`：构造 Step 8 prompt，限制回复长度，失败时使用确定性模板。
- `scripts/demo_interactive.py`：循环串联 Step 2-8，支持 `退出` 和 `quit`。
- `tests/test_llm_client.py`：覆盖密钥、请求结构、JSON/文本解析和重试。
- `tests/test_llm_extractor.py`：覆盖状态上下文、原话保留、Pydantic 校验和降级。
- `tests/test_llm_responder.py`：覆盖情绪/理由上下文、模板降级和 200 字限制。
- `tests/test_demo_interactive.py`：覆盖无密钥退出和 mock 多轮循环。

## 三、修改文件

- `requirements.txt`：增加 `requests>=2.32,<3.0`。
- `docs/design/llm_extraction_prompt.md`：同步 Step 2 实现和验证边界。
- `docs/design/pipeline.md`：同步 Step 2/8、两个 demo 的不同职责和失败降级。
- `docs/project_overview.md`：同步第四周实现状态与测试基线。
- `AGENTS.md`：更新架构索引并增加密钥不得落盘的约束。

## 四、实现流程

交互脚本每轮按以下顺序运行：

```text
用户输入
→ DeepSeek JSON mode 抽取
→ TurnExtraction Pydantic 校验
→ update_state
→ check_slots
→ 日期已填时执行 filter_candidates / rank_candidates / build_itinerary
→ DeepSeek 生成共情回复
→ 失败时使用最小 extraction 或确定性回复模板
```

DeepSeek JSON mode 只能保证返回合法 JSON 对象，不能替代本地字段校验，因此完整 Schema 放入 prompt，最终仍由 `TurnExtraction.model_validate()` 决定是否接受。

## 五、关键设计决策

1. API key 每次调用时从 `DEEPSEEK_API_KEY` 读取，不在模块常量、测试或日志中保存。
2. 官方文档说明 `deepseek-chat` 将于 2026-07-24 停用，因此默认模型使用 `deepseek-v4-flash`；可用 `DEEPSEEK_MODEL` 环境变量覆盖。
3. `call_llm()` 在有 JSON 格式要求时返回 `dict`，普通回复时返回 `str`，满足 Step 2 和 Step 8 两种调用。
4. LLM 只负责理解与表达，不能修改 Python 已计算的排序、行程或状态规则。
5. 固定 demo 与在线 demo 并存：前者可复现且不依赖网络，后者用于展示真实自然语言交互。

## 六、测试与运行结果

第一次定向测试在收集阶段因当前 Codex 运行时未安装 `requests` 而停止；安装 `requirements.txt` 新依赖后重新运行。代码执行阶段发现并修正了模板变量名笔误。

新增测试实际结果：

```text
...............                                                          [100%]
15 passed in 0.48s
```

全量测试实际结果：

```text
........................................................................ [ 82%]
...............                                                          [100%]
87 passed in 0.65s
```

无密钥直接运行 `scripts/demo_interactive.py` 的实际输出为：

```text
请设置 DEEPSEEK_API_KEY 环境变量
```

mock 交互测试实际完成两轮输入，第二轮仍保留第一轮日期，兴趣和 `turn_count` 正确累积，随后输入“退出”结束。

## 七、已知限制

1. 本轮没有使用消息中暴露的密钥，也没有在当前环境执行真实收费 API 请求；真实抽取准确率、网络延迟、限流和回复质量尚未验证。
2. DeepSeek 官方说明 JSON mode 偶尔可能返回空内容；客户端会重试一次，仍失败则降级。
3. 当前 prompt 让 LLM 输出 `inferred_needs`，本轮没有新增 Python 情绪映射函数或改变既有模型。
4. `implicit_needs` 仍不能区分显式来源和旧情绪来源，旧需求清理问题没有在本轮处理。
5. Step 8 通过 prompt 和 200 字本地截断减少越界，但不能证明模型绝不会生成不可靠事实，正式演示前仍需人工抽查。

## 八、下一步

1. 在 DeepSeek 控制台作废已暴露密钥并生成新密钥，只在本地环境变量中设置。
2. 使用课程 demo 的三轮话语真实运行交互脚本，记录每轮抽取结果、延迟、降级次数和最终回复。
3. 特别检查“不确定询问不等于拒绝”、18 个情绪标签合法性以及跨轮状态保留。
4. 将真实在线结果与实现边界同步到课程报告和答辩材料；在完成实测前不得写成“LLM 稳定运行”。
