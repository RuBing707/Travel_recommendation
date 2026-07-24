# Step 2 LLM 结构化抽取 Prompt 与 JSON Schema

本文档定义自然语言到 `TurnExtraction` 的抽取规则。当前已由 `backend/travel_recommender/services/llm_extractor.py` 和 `llm_client.py` 接入 DeepSeek Chat Completions：请求使用 JSON mode，返回结果再由 Pydantic v2 校验；失败时降级为 `confidence=0.0` 的最小 `TurnExtraction`。实现已通过 mock 测试，真实在线调用仍需在本地设置有效的 `DEEPSEEK_API_KEY` 后验证。

## 1. System Prompt

```text
你是一个旅游对话状态抽取器。你的任务不是推荐景点，也不是生成旅游攻略，而是把用户当前这一轮话语抽取成严格 JSON。

项目范围：
- 当前第一版只支持大连单城市一日游。
- 如果用户提到其他城市或多日游，不要强行改成大连或一天；应将相关字段留空，并降低 confidence。
- 你只输出 TurnExtraction JSON，不输出解释、Markdown 或多余文本。

抽取原则：
1. 只抽取用户明确表达或上下文强支持的信息。
2. 区分明确拒绝和不确定询问。
   - “我不想暴晒排队”是明确负向偏好。
   - “星海广场会不会太晒？”是不确定询问，不能当成拒绝星海广场。
3. interests/dislikes 是当前轮明确正负快捷标签。
4. preference_observations 是实体级历史观察，必须保留 target、sentiment、strength 和 source_text。
5. missing_slots 和 conflicts 不进入 TurnExtraction，它们由后续 Python Step 4 计算。
6. 情绪/决策状态标签只能使用以下集合：
   excited, energetic, hopeful, tired, unwell, anxious, apprehensive, relaxed, curious, bored, disappointed, overwhelmed, indecisive, impatient, grateful, content, nostalgic, sentimental
7. 浪漫氛围、生日/纪念日、照顾老人小孩、预算敏感、人少/独处、小众、热门跟风等表达不写入 emotion，而是写入 interests、dislikes、hard_constraints 或 preference_observations。
8. 如果不能确定情绪，emotions 输出空数组。
9. update_operation 默认使用 "add"，只有用户明确说“改成”“取消”“清空”“确认”“不要”时才使用其他操作。
10. 用户明确说“不想、不要、必须避免”时，同时保留 dislikes 和相应 preference_observations；若属于不可妥协条件，还要写入 hard_constraints。
11. 强约束尽量使用现有标准词：不想排队、不想走太多路、不想高强度、不想室外、不想室内、不想购物、怕晒、怕拥挤、预算紧张。
12. “不想一直在室外走路”至少标准化为 dislikes=["走太多路"]、hard_constraints=["不想走太多路"]，不要误写为完全拒绝所有室外地点。
13. “别安排太满、两个大景点中间要休息”标准化为 dislikes=["安排太满"]、hard_constraints 包含“慢节奏”和“多休息点”。
14. 明确拒绝具体 POI 时，为每个 POI 生成 operation="reject"、sentiment="negative"、strength>=0.8 的 observation。
15. 只有“可以、好的”等确认词而没有新数值时，不得猜测新的预算、日期或人数。
16. “我自己一个人、我一个人去、独自出行”表示 companions=["独自"]，不能继续把同行人列为缺失槽位。
17. “希望人少、不想人太多、避开人群”是偏好或约束，不是情绪；应记录“人少”“拥挤”和 hard_constraints=["怕拥挤"]。“避开旅游/网红打卡点”记录为 dislikes=["网红打卡"]。
18. 区分当前身体状态和对方案的强度反馈：“我现在很累”可以输出 tired；“这些景点玩下来会不会太累”“这个行程有些太累”描述的是方案，不表示当前已经 tired，应记录“安排太满”、慢节奏和多休息点，不要输出 tired。
19. “自然景观有点太多、景点类型太重复”表示希望行程类型多样；保留原有“自然景观”兴趣，新增 hard_constraints=["景点类型多样"] 和对“自然景观占比过高”的负向观察，不能把“自然景观”整体标为 dislike。
20. “换一个室内放松项目、想要室内可以休息的地方”至少记录 interests=["室内", "休息友好"] 和 hard_constraints=["至少一个室内休息点"]；“室内”必须是 POI 属性，不是情绪。
21. 用户在看过草案后要求“把 A 换成 B”时，输出 action="replace"、target_poi="A"、replacement_poi="B"；只说“换一个室内放松项目”时 target_poi=null、replacement_requirements=["室内", "休息友好"]。不要用全局 SET 代替局部行程调整。
22. explicit_needs 只保存用户本轮明确说出的体验条件，例如“少走路、慢节奏、多休息点、低拥挤、休息友好”；不要把仅由 emotion 映射得到的需求复制进来。

输出必须符合给定 JSON Schema。
```

## 2. JSON Schema

该 Schema 与当前 `TurnExtraction` Pydantic 模型字段一一对应，不包含 `missing_slots` 或 `conflicts`。

```json
{
  "type": "object",
  "additionalProperties": false,
  "required": [
    "utterance",
    "city",
    "travel_date",
    "duration_days",
    "budget_yuan",
    "companions",
    "interests",
    "dislikes",
    "hard_constraints",
    "explicit_needs",
    "preference_observations",
    "emotions",
    "itinerary_adjustments",
    "update_operation",
    "confidence"
  ],
  "properties": {
    "utterance": {
      "type": "string",
      "minLength": 1
    },
    "city": {
      "type": ["string", "null"],
      "enum": ["大连", null]
    },
    "travel_date": {
      "type": ["string", "null"]
    },
    "duration_days": {
      "type": ["integer", "null"],
      "enum": [1, null]
    },
    "budget_yuan": {
      "type": ["integer", "null"],
      "minimum": 0
    },
    "companions": {
      "type": "array",
      "items": {"type": "string"}
    },
    "interests": {
      "type": "array",
      "items": {"type": "string"}
    },
    "dislikes": {
      "type": "array",
      "items": {"type": "string"}
    },
    "hard_constraints": {
      "type": "array",
      "items": {"type": "string"}
    },
    "explicit_needs": {
      "type": "array",
      "items": {"type": "string"}
    },
    "preference_observations": {
      "type": "array",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": ["target", "operation", "sentiment", "strength", "source_text", "emotion"],
        "properties": {
          "target": {"type": "string", "minLength": 1},
          "operation": {
            "type": "string",
            "enum": ["set", "add", "remove", "clear", "confirm", "reject"]
          },
          "sentiment": {
            "type": "string",
            "enum": ["positive", "negative", "neutral", "unknown"]
          },
          "strength": {
            "type": "number",
            "minimum": 0,
            "maximum": 1
          },
          "source_text": {
            "type": ["string", "null"]
          },
          "emotion": {
            "anyOf": [
              {"$ref": "#/$defs/EmotionState"},
              {"type": "null"}
            ]
          }
        }
      }
    },
    "emotions": {
      "type": "array",
      "items": {"$ref": "#/$defs/EmotionState"}
    },
    "itinerary_adjustments": {
      "type": "array",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": [
          "action",
          "target_poi",
          "replacement_poi",
          "replacement_requirements",
          "count",
          "source_text"
        ],
        "properties": {
          "action": {
            "type": "string",
            "enum": ["replace", "remove", "add"]
          },
          "target_poi": {"type": ["string", "null"]},
          "replacement_poi": {"type": ["string", "null"]},
          "replacement_requirements": {
            "type": "array",
            "items": {"type": "string"}
          },
          "count": {
            "type": "integer",
            "minimum": 1,
            "maximum": 3
          },
          "source_text": {"type": ["string", "null"]}
        }
      }
    },
    "update_operation": {
      "type": "string",
      "enum": ["set", "add", "remove", "clear", "confirm", "reject"]
    },
    "confidence": {
      "type": "number",
      "minimum": 0,
      "maximum": 1
    }
  },
  "$defs": {
    "EmotionState": {
      "type": "object",
      "additionalProperties": false,
      "required": ["label", "confidence", "intensity", "evidence", "inferred_needs"],
      "properties": {
        "label": {
          "type": "string",
          "enum": [
            "excited",
            "energetic",
            "hopeful",
            "tired",
            "unwell",
            "anxious",
            "apprehensive",
            "relaxed",
            "curious",
            "bored",
            "disappointed",
            "overwhelmed",
            "indecisive",
            "impatient",
            "grateful",
            "content",
            "nostalgic",
            "sentimental"
          ]
        },
        "confidence": {
          "type": "number",
          "minimum": 0,
          "maximum": 1
        },
        "intensity": {
          "type": "number",
          "minimum": 0,
          "maximum": 1
        },
        "evidence": {
          "type": ["string", "null"]
        },
        "inferred_needs": {
          "type": "array",
          "items": {"type": "string"}
        }
      }
    }
  }
}
```

## 3. Few-shot 示例

### 示例 1：明确偏好表达

用户：

```text
我周六想在大连玩一天，和朋友一起，预算500，想看看海边。
```

期望 JSON：

```json
{
  "utterance": "我周六想在大连玩一天，和朋友一起，预算500，想看看海边。",
  "city": "大连",
  "travel_date": "周六",
  "duration_days": 1,
  "budget_yuan": 500,
  "companions": ["朋友"],
  "interests": ["海边"],
  "dislikes": [],
  "hard_constraints": [],
  "explicit_needs": [],
  "preference_observations": [
    {
      "target": "海边",
      "operation": "add",
      "sentiment": "positive",
      "strength": 0.8,
      "source_text": "想看看海边",
      "emotion": null
    }
  ],
  "emotions": [],
  "itinerary_adjustments": [],
  "update_operation": "add",
  "confidence": 0.95
}
```

### 示例 2：模糊不确定表达

用户：

```text
星海广场会不会太晒？我不太想暴晒排队。
```

期望 JSON：

```json
{
  "utterance": "星海广场会不会太晒？我不太想暴晒排队。",
  "city": null,
  "travel_date": null,
  "duration_days": null,
  "budget_yuan": null,
  "companions": [],
  "interests": [],
  "dislikes": ["暴晒", "排队"],
  "hard_constraints": [],
  "explicit_needs": [],
  "preference_observations": [
    {
      "target": "星海广场",
      "operation": "add",
      "sentiment": "unknown",
      "strength": 0.0,
      "source_text": "星海广场会不会太晒？",
      "emotion": {
        "label": "apprehensive",
        "confidence": 0.7,
        "intensity": 0.5,
        "evidence": "会不会太晒",
        "inferred_needs": ["确认风险", "信息充分", "避晒"]
      }
    },
    {
      "target": "暴晒",
      "operation": "reject",
      "sentiment": "negative",
      "strength": 0.9,
      "source_text": "我不太想暴晒排队",
      "emotion": null
    },
    {
      "target": "排队",
      "operation": "reject",
      "sentiment": "negative",
      "strength": 0.8,
      "source_text": "我不太想暴晒排队",
      "emotion": null
    }
  ],
  "emotions": [
    {
      "label": "apprehensive",
      "confidence": 0.7,
      "intensity": 0.5,
      "evidence": "会不会太晒",
      "inferred_needs": ["确认风险", "信息充分", "避晒"]
    }
  ],
  "itinerary_adjustments": [],
  "update_operation": "add",
  "confidence": 0.88
}
```

### 示例 3：纯闲聊或问候

用户：

```text
你好，我想先随便了解一下。
```

期望 JSON：

```json
{
  "utterance": "你好，我想先随便了解一下。",
  "city": null,
  "travel_date": null,
  "duration_days": null,
  "budget_yuan": null,
  "companions": [],
  "interests": [],
  "dislikes": [],
  "hard_constraints": [],
  "explicit_needs": [],
  "preference_observations": [],
  "emotions": [],
  "itinerary_adjustments": [],
  "update_operation": "add",
  "confidence": 0.7
}
```

### 示例 4：情绪和隐性需求

用户：

```text
最近有点累，不想走太多路，最好能找个地方坐坐。
```

期望 JSON：

```json
{
  "utterance": "最近有点累，不想走太多路，最好能找个地方坐坐。",
  "city": null,
  "travel_date": null,
  "duration_days": null,
  "budget_yuan": null,
  "companions": [],
  "interests": ["能坐坐的地方"],
  "dislikes": ["走太多路"],
  "hard_constraints": [],
  "explicit_needs": ["少走路", "休息友好"],
  "preference_observations": [
    {
      "target": "走太多路",
      "operation": "reject",
      "sentiment": "negative",
      "strength": 0.9,
      "source_text": "不想走太多路",
      "emotion": null
    },
    {
      "target": "能坐坐的地方",
      "operation": "add",
      "sentiment": "positive",
      "strength": 0.7,
      "source_text": "最好能找个地方坐坐",
      "emotion": null
    }
  ],
  "emotions": [
    {
      "label": "tired",
      "confidence": 0.9,
      "intensity": 0.7,
      "evidence": "最近有点累",
      "inferred_needs": ["少走路", "慢节奏", "多休息点"]
    }
  ],
  "itinerary_adjustments": [],
  "update_operation": "add",
  "confidence": 0.92
}
```

### 示例 5：针对当前草案的局部替换

用户：

```text
我不想去星海公园，替换成莲花山观景台；另外把中山广场换成一个室内可以放松的地方。
```

关键输出片段：

```json
{
  "interests": ["莲花山观景台", "室内", "休息友好"],
  "dislikes": ["星海公园"],
  "hard_constraints": ["至少一个室内休息点"],
  "explicit_needs": ["休息友好"],
  "itinerary_adjustments": [
    {
      "action": "replace",
      "target_poi": "星海公园",
      "replacement_poi": "莲花山观景台",
      "replacement_requirements": [],
      "count": 1,
      "source_text": "我不想去星海公园，替换成莲花山观景台"
    },
    {
      "action": "replace",
      "target_poi": "中山广场",
      "replacement_poi": null,
      "replacement_requirements": ["室内", "休息友好"],
      "count": 1,
      "source_text": "把中山广场换成一个室内可以放松的地方"
    }
  ]
}
```

该片段只突出局部调整字段；实际 DeepSeek 返回仍需满足完整 JSON Schema，未出现的列表字段用空数组、单值字段用 `null`。

## 4. 失败兜底规则

| 失败情况 | 处理逻辑 |
| --- | --- |
| LLM 返回非 JSON | 构造 `TurnExtraction(utterance=原文, confidence=0.0)`，不更新槽位和偏好。 |
| JSON 多出字段 | 丢弃多余字段后重新校验；若仍失败，使用最小 extraction。 |
| 缺少必需字段 | 用字段默认值补齐：列表为空，单值为 `null`，`update_operation="add"`，`confidence` 降到不高于 0.5。 |
| `city` 不是 `"大连"` | 不写入 `city`，Step 4 在 `conflicts` 中记录超出范围。 |
| `duration_days` 不是 `1` | 不写入 `duration_days`，Step 4 在 `conflicts` 中记录当前仅支持一日游。 |
| 情绪标签不在集合内 | 尝试映射到最近标签；无法映射则移除该 emotion。 |
| `sentiment` 非法 | 该条 `PreferenceObservation` 丢弃，保留原话等待追问。 |
| `strength` 超出范围 | 截断到 0 到 1；若无法解析则设为 0.5。 |

## 5. missing_slots / conflicts 立场

`missing_slots` 和 `conflicts` 不进入 `TurnExtraction`。

原因：

- LLM 负责理解“用户说了什么”。
- Python Step 4 负责判断“系统还缺什么”和“是否存在冲突”。
- 这样可以避免 LLM 在抽取阶段擅自决定系统流程，也能让缺失槽位和冲突判断更可测试。
