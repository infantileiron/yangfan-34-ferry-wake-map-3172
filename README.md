# 镜渡船模·缩比尾波航态标样定位

将缩比船模尾波在标样图上定位，生成回放片段和补标队列。

镜渡船模水槽记录组 · 7 人，整理教学水槽的三类示范航态。试验员为每次船模航行登记俯拍尾波数据，记录员从固定标样录像挑近似水花片段，比对转向和推进过程。

- 波峰角单列无法区分不同状态，航态之间沿连续水波带渐变。
- 水槽镜头变更后，旧标样会被错当成可比校准。
- 标样卡只记录录像卷号，复看者需要拖动数分钟找合适的 6 秒。

**上游** 接收同一水槽和镜头下的波纹角、峰值、条纹间距、衰减、偏移和对称度，以及人工标注的航态、存档卷号和时间。

**下游** 回放员领取待看片与参考卷的六秒区间，仍缺标样的工况交给水槽记录员补采。

## 业务接口

| 模块 | 接口 |
|---|---|
| 尾波计量批 | `GET /api/datasets` 查询，`POST /api/datasets` 按内容哈希登记 CSV |
| 航态建图单 | `POST /api/runs` 提交异步计算，`GET /api/runs/{id}` 读取状态、结果和指标 |
| 标样定位 | `GET /api/domain/wake-reel/{run_id}` 提供下游结构化数据，`GET /api/runs/{id}/csv` 导出明细 |
| 回放片单 | `POST /api/runs/{id}/review` 复核签发，`GET /api/runs/{id}/handoff.csv` 导出已签发项目 |
| 审计 | `GET /api/audit` 读取导入、计算、签发、退回记录 |

## 模型与输入

**Isomap 测地距离降维与参考标样定位**

仅在标样上标准化六个尾波字段，建 7 近邻图，以最短路近似测地距离并投影到二维。若拟合图不连通，要求补采过渡航态。留出和待定位按已拟合的 Isomap 投影，匹配投影中最近标样。原始空间最近距离超过标样留一 P95 的指定倍数时拒绝匹配，异航态投影距离差不足 0.08 时交双标样复核。通过的标样返回起点及六秒回放范围。

| CSV 字段 | 含义 | 格式 |
|---|---|---|
| `sample_id` | 测次编号 | text |
| `split` | 用途 | 标样 / 留出 / 待定位 |
| `capture` | 本次拍摄片号 | text |
| `setup` | 水槽与镜头配置 | text |
| `state` | 人工航态 | 贴岸推行 / 中槽直航 / 弯槽调头 · 可空 |
| `clip` | 参考录像卷号 | text · 可空 |
| `clip_start_s` | 片段起点（秒） | 0–86400 · 可空 |
| `crest_angle_deg` | 波纹展开角（°） | 0–90 |
| `wave_mm` | 波峰（mm） | 0–70 |
| `spacing_mm` | 有符号条纹偏距（mm） | -100–120 |
| `decay_ratio` | 尾波衰减比 | 0–1 |
| `wake_offset_mm` | 尾波轴偏（mm） | -90–90 |
| `symmetry` | 左右波纹对称度 | 0–1 |

运行参数 `distance_multiplier` 默认 2，范围 1–4。相对于标样最近距离的留一 P95，待定位超过阈值就需要补标。

数据不足或输入口径不成立时，任务返回 `failed` 及诊断信息。演示使用固定种子；可用数据版本 SHA-256、运行参数与依赖版本复现。

## 启动

```bash
cp .env.example .env
docker compose up -d --build --wait
curl -fsS http://127.0.0.1:19523/healthz
```

API `http://127.0.0.1:19523`，OpenAPI 入口 `/docs`，数据库端口 `18023`（loopback）。
网关、FastAPI、计算 worker、MySQL 8、Redis 均由 Compose 管理。SQLAlchemy 负责持久化，scikit-learn/NumPy 与 SciPy 用于计算。

默认演示账号的邮箱为 `analyst@demo.local`、`reviewer@demo.local` 和 `viewer@demo.local`，统一密码 `Yangfan-demo-2026`。

| 角色 | 权限 |
|---|---|
| 分析员 `analyst` | 导入 CSV、提交计算、读取结果与导出 |
| 复核员 `reviewer` | 检查业务结果、签发或退回复核 |
| 观察员 `viewer` | 读取数据、计算、交接与审计 |

```bash
curl -fsS http://127.0.0.1:19523/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"analyst@demo.local","password":"Yangfan-demo-2026"}'
```

携带返回的 `token`，以 `Authorization: Bearer <token>` 访问业务接口。

## 演示班次

种子数据 `镜渡_J3缩比船模尾波_2026-11-29.csv` 的文件可从数据版本接口导出。

1. 13:20 试验员导出镜渡_J3缩比船模尾波_2026-11-29.csv。
2. 13:30 确认 72 条录像标样、30 条留出测次和 6 条待定位。
3. 13:35 以原始空间标样距离 P95 的 2 倍提交定位。
4. 13:42 检查留出航态命中率及近邻保持度。
5. 13:48 将 JD-P03 斜拍工况、JD-P04 跨轨迹观测排补标，JD-P06 找两个标样对比。
6. 14:00 签发 JD-P01 的参考录像片段，由回放员以半速逐次对照。

## 维护

- 在容器内重播 seed，执行 `docker compose exec -T backend python -m scripts.seed_demo`。同内容只登记一次。
- 本地开发可安装 `backend/requirements.txt`，进入 `backend/` 后为 API 与 worker 设置相同的数据库和 Redis 连接，再分别运行 `uvicorn src.main:app` 和 `python -m src.worker`。
- `backend/src/business` 存放数据生成、核心算法和业务交接，`models/routes/services` 管理存储、认证、任务和复核，`scripts/seed_demo.py` 与 `migrations` 负责初始化。
- `BACKEND_PORT`、`DB_PORT` 控制本机端口，`SEED_DEMO` 控制启动演示数据，`DB_PASSWORD` 和 `JWT_SECRET` 配置连接与签名。部署时使用独立签名密钥及数据库密码，并关闭演示数据。
- `Role`、`Stage`、`Decision` 位于 `src/constants/workflow.py`，用于 JWT、运行响应和复核接口。
- 停止本项目用 `docker compose down`，保留数据库与计算产物命名卷。

本项目采用 MIT 许可，详见 LICENSE。
