# Week 3 POI 数据加载模块日志

当前阶段准确命名：第三周最小原型实现

记录日期：2026-07-11

## 本轮目标

实现 POI 数据加载与校验工具，为后续 Step 5 硬过滤和 Step 6 可解释排序提供确定性、可测试的数据入口。

本轮不实现槽位检查、POI 过滤、排序、LLM 调用、前端或行程规划。

## 修改文件

- `backend/travel_recommender/services/__init__.py`
- `backend/travel_recommender/services/poi_loader.py`
- `tests/test_poi_loader.py`
- `docs/progress/week3_poi_loader_log.md`

## 实现内容

- 新增 `load_pois() -> list[dict[str, Any]]`，从 `data/pois/dalian_pois.json` 加载 20 个 POI。
- 使用服务文件相对于项目根目录的 `Path` 解析数据位置，不使用绝对路径。
- 校验必填字段、POI id、城市、停留时长、标量闭合枚举、tags、avoid_when、suitable_emotions 和五项 `[0, 1]` 分数。
- 校验失败时，`ValueError` 会包含 POI id 与字段名；数据文件缺失时抛出带路径信息的 `FileNotFoundError`。
- 新增 8 个测试，覆盖正常加载、必填字段、类别、分数、缺失文件、非法类别、越界分数和空字段。

## 路径决策

用户任务中给出的三层 `parent` 路径会定位到 `backend/data`，而实际 JSON 位于项目根目录的 `data/`。因此加载器使用 `Path(__file__).resolve().parents[3]` 定位项目根目录，再追加 `data/pois/dalian_pois.json`。这仍是相对路径解析，不依赖机器目录。

## 实际验证结果

- 直接加载校验：成功加载并验证 20 个 POI。
- 指定测试：`tests/test_poi_loader.py`，`8 passed in 0.36s`。
- 全量 pytest：`35 passed in 1.03s`。

测试运行环境说明：本机没有已安装的 Python/conda 环境，内置 Python 初始缺少 pytest。本轮仅将 pytest 临时安装到 `C:\tmp` 用于验证，没有修改项目的 `requirements.txt`、`environment.yml` 或其他依赖文件。

## 当前边界与下一步

- POI 已能被可靠加载和校验，但尚未根据 `TravelState` 进行过滤或排序。
- 下一步按已确认顺序实现 Step 4 `check_slots(state)`，再进入 Step 5 硬约束过滤。
