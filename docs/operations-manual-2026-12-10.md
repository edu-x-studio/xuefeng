# 操作手册（2026-12-10 版）

> 面向：部署者、运维、数据运营。
> 只写「怎么操作、出问题怎么判、判完怎么处置」，不解释内部设计；
> 设计细节见 `docs/deployment.md`、`docs/data-management.md`、
> `docs/data-lifecycle-plan-2026-12-09.md`、`docs/build-plan-P1-2026-12-10.md`。

---

## 0. 本版变更（升级必读）

| 变更 | 对你的影响 |
| --- | --- |
| 切库失败不再「假成功」 | 播种失败会回滚连接且**不写** `data/db_config.json`；失败按 `stage` 归类，页面提示里带错误与处置建议 |
| 三列 VARCHAR 扩容 + 迁移 `m011` | 老库启动自动升级；PG 上不再报 `value too long` |
| `psycopg[binary]` 进运行时依赖 | 镜像自带 PG 驱动，不用再进容器装 |
| 切库初始化从 110s 降到 **17s** | 页面等待约 20 秒，不再被网关掐断 |
| **校线纳入播种目标** | 首次启动自动补播 14019 行（约 5 秒）；老库升级后校线不再为空 |
| 播种批量写改为单条多值/executemany | 一分一段 101492 行约 23 秒 |

---

## 1. 启动

```bash
cd backend
python -m pip install -r requirements.lock
python -m uvicorn main:app --host 0.0.0.0 --port 8000
# 开发态：make dev（--reload）
```

- 管理端：`http://<host>:8000/admin`
- 接口文档：`http://<host>:8000/docs`
- 启动期按顺序做：读配置 → 建表 → 迁移 → 幂等播种 → 切换 content 权威源。
  迁移失败默认**拒绝启动**（fail-fast）；排障时可设 `XUEFENG_ALLOW_DEGRADED_DB=1` 带病启动。
- 初始管理员口令未改会打安全告警；用 `XUEFENG_ADMIN_PASSWORD` 或在页面改掉。

---

## 2. 每天该看什么（30 秒）

```bash
curl -s localhost:8000/api/health/live      # 进程活着（不查库）
curl -s localhost:8000/api/health/ready     # 库 + schema + 种子，异常返回 503
curl -s localhost:8000/api/health | head -40  # 完整快照：数据源、种子、各板块摘要
curl -s localhost:8000/metrics | tail -20     # Prometheus 指标
```

`/api/health/ready` 是唯一可信的「能不能对外服务」信号；503 时响应体里的 `checks.db`
会指明是连接、schema 版本还是种子行数的问题。

---

## 3. 数据库切换（管理端）

### 3.1 什么时候用页面切、什么时候必须用环境变量

| 场景 | 做法 |
| --- | --- |
| 单机、单进程（默认） | 页面「系统设置 → 数据库配置」 |
| 多副本 / 容器 / K8s | **只能**用环境变量；页面切换只改当前进程，会出现「一半副本读新库、一半读旧库」 |
| 已设 `XUEFENG_DATABASE_URL` | 页面会被 `env_locked` 明确拒绝（改环境变量后重启） |

`XUEFENG_DB_PATH` 只改 SQLite 文件位置，不锁页面切换。

### 3.2 操作步骤

1. 进入 `/admin` → 系统设置 → 数据库配置；
2. 选方言（SQLite / PostgreSQL / MySQL / MariaDB / SQL Server），填表单，或直接粘贴连接串；
   **口令留空＝沿用已保存口令**；
3. 先点**测试连接**（只探活，不写任何东西），拿到服务端版本与延迟；
4. 再点**保存并初始化**，勾选「初始化时播种数据」（新库必须勾）。

### 3.3 四阶段语义（失败会告诉你卡在哪）

接口返回体里的 `stage` 固定四类；页面 400 提示只显示「错误 + 处置建议」，
要拿完整 `stage` 看浏览器网络面板里的响应，或读服务日志。

| 阶段 | 含义 | 典型错误 | 处置 |
| --- | --- | --- | --- |
| `env_locked` | 环境变量已指定数据库 | 页面被拒 | 改环境变量 + 重启 |
| `connect` | 试连失败 | `could not connect` / `password authentication failed` / 库不存在 | 查网络、口令；PG 需先 `CREATE DATABASE` |
| `init` | 建表 / 迁移失败 | `permission denied for schema public` / 迁移异常 | 授权 `CREATE`；看返回的 `hint` |
| `seed` | 播种失败 | `value too long for type character varying(n)` / 播完院校数为 0 | 已回滚；按报错列名扩容并补迁移（见 §8.4） |

任一步失败：**连接回滚到切换前 + 配置不落盘**，服务继续在原库上跑。
成功：返回 `stats`（院校 / 基线 / 校线 / 表数）、`admin_carried`（管理员账号迁移数）、
`elapsed_ms`，并失效进程内全部缓存。

### 3.4 切换后的自检（务必做）

```bash
curl -s localhost:8000/api/health/ready            # 必须 200 且 degraded=false
curl -s localhost:8000/api/admin/db-config         # source=admin-config，active.dialect 为新库方言
curl -s "localhost:8000/api/school-lines/coverage" # total 应为 14019
curl -s "localhost:8000/api/universities?limit=1"  # total 应为 2893
```

然后**重启一次**再验一遍——重启后仍连新库才算切换成功（配置已落盘到
`backend/data/db_config.json`，权限 600，已 gitignore）。

### 3.5 恢复默认 SQLite

同一页面「恢复默认 SQLite」，走同样的四阶段；管理员账号同样自动搬迁。

---

## 4. 数据播种

- 触发时机：启动时自动；或管理端「数据同步」；或页面切库时勾选播种。
- 幂等：按数据文件签名判断（`settings.seed_sig:<target>`），**文件没变就跳过**。
- 强制重播某个目标：管理端「数据同步」勾选**强制**并只选该目标；或删掉对应 `seed_sig` 后重启。
- 目标清单（顺序有依赖，`authoritative` 必须最先）：
  `authoritative → universities → admission → school_lines → content → employment →
  civil_service → admin → identity → major_catalog → military → military_scores →
  foundation_kv → rank_segments → questions → content_source → …`

**升级到本版必做一次**：老库 `school_lines` 为 0 行，首次启动会自动补播（`seed_sig:school_lines`
不存在即触发）。验证：

```bash
curl -s localhost:8000/api/school-lines/coverage   # total=14019，years 只有 2025
```

播种失败看 `/api/health` 的 `seed` 段；启动期播种失败**不阻塞启动**（记 error），
页面切库时的播种失败**会回滚**——两者的严格度不同，别混。

---

## 5. 备份与恢复

### 5.1 SQLite（页面可用）

- 页面「备份」：WAL checkpoint + 在线一致性备份，落 `backend/backups/xuefeng-*.db`；
- 命令行：`python scripts/backup_db.py --dir /var/backups --keep 14 --gzip`；
- 校验：页面「校验」或下载后 `PRAGMA quick_check`；
- 恢复：先自动备份当前库 → 用切库流程指向备份文件 → 自检（见 §3.4）。

### 5.2 PostgreSQL / MySQL（页面**不可用**，必须命令行）

页面备份只认 `.db` / `.db.gz`，切到外部库后请用原生工具：

```bash
# PostgreSQL
pg_dump -Fc -h <host> -U <user> -d <db> -f /var/backups/xuefeng-$(date +%F).dump
pg_restore -h <host> -U <user> -d <newdb> --clean --if-exists /var/backups/xuefeng-2026-12-10.dump

# MySQL / MariaDB
mysqldump --single-transaction -h <host> -u <user> -p <db> | gzip > /var/backups/xuefeng-$(date +%F).sql.gz
```

恢复后必须跑一次 `/api/health/ready`；若报 schema 版本不符，让服务启动一次自动迁移。

---

## 6. 数据导入（校线 / 公考 / 专业）

1. **校线官方表**：管理端「投档线导入」→ 页签「官方原表」，上传考试院 PDF/ZIP；
   流程是**先预览匹配、再确认写库**，拒收行会逐条给原因；导入成功后 `source_artifacts`
   留字节存证（sha256），官方行必须带 `source_url`。
   > 冲突预检（同一专业组落在不同批次）尚未上线，见 `docs/build-plan-P1-2026-12-10.md` W3；
   > 在此之前，同一份表里出现重复组号会以「写库失败」形式暴露，不会静默丢数据。
2. **不要手改数据库**：一切变更走页面或 API，系统自动写 `data_changes`，可撤销。
3. 导入后必查：`/api/school-lines/coverage` 行数增加、`/api/data-lineage` 的
   `official` 计数上升、页面「数据溯源」的官方占比变化。

---

## 7. 账号与权限

- 管理员账号存 `admin_users`，PBKDF2 加盐；登录失败有窗口锁定（`XUEFENG_LOGIN_MAX_FAILS` 等）。
- 高风险动作（发布/回滚/切库）走双人复核（`approvals`），自己不能确认自己的申请。
- 切库时旧库的管理员账号会自动迁移到新库，登录态保持有效（返回 `admin_carried`）。
- `XUEFENG_DISABLE_ADMIN=1` 可整体关闭管理端（纯公开 API 部署）。

---

## 8. 故障排查

### 8.1 页面 200 但数据全空

1. `/api/health` 看 `seed.ok` 与各板块行数；
2. `db_config` 看 `active_url_source`——很可能连到了另一个空库；
3. 补播：删 `seed_sig` 或重启。

### 8.2 覆盖矩阵显示 0%，但库里有数据（**已知问题，P1 W1 修复中**）

当前 `data-coverage` 的一分一段覆盖读的是磁盘 `data/rank_tables/`，不是数据库。
临时处置：保留该目录（不要清空）；根本修复见施工图 W1。

### 8.3 切库后校线 / 一分一段为空

- 校线：确认版本已含 `school_lines` 播种目标（本版已含）；否则手工触发同步；
- 一分一段：确认 `rank_segments` 落在 `TARGETS`（已含），且不是「同步了但没落库」；
- `school_lines.university_code` 全空：说明是旧版本导入的，重播一次校线即可补齐。

### 8.4 PG / MySQL 报 `value too long for type character varying(n)`

SQLite 不校验列宽，PG/MySQL 校验。这是**列声明宽度小于真实取值**，不是数据脏：

1. 按报错定位「表.列」；
2. 改模型 `String(n)` → 足够宽（至少真实值长度 × 1.5）；
3. 加一条迁移（参照 `db/migrations/m011_string_widths.py`，按方言 ALTER）；
4. 跑 `python scripts/dump_schema.py` 更新快照；
5. 重跑切库。

### 8.5 MySQL 报 `1071 Specified key was too long; max key length is 3072 bytes`

MySQL 的索引键上限是 3072 字节（InnoDB DYNAMIC/COMPRESSED 行格式，utf8mb4 每字符 4 字节）。
SQLite 没有键长上限、PG 的 btree 也放得下同样的组合，**所以这个缺陷只会在切 MySQL 时暴露**，
表现为建表整批失败、切库回滚。

处置顺序：

1. 先算清楚是哪个键超限：`monthly: 列宽 × 4` 求和（数值列按 8 字节）；
   `tests/test_dialect_portability.py::test_mysql_index_keys_fit_innodb_limit` 会直接报出来；
2. **优先把宽列换成定长哈希**（如 `source_artifacts.dedupe_key = sha256(url + name)`），
   而不是缩小列宽——缩列宽等于给未来埋一次数据截断；
3. 迁移里改用 `CREATE UNIQUE INDEX ... (..., dedupe_key)`，并回填历史行；
4. 重跑切库。

### 8.6 主键冲突 `duplicate key value violates unique constraint`

历史数据搬迁时显式带 `id` 插入过，序列停在 1：

```sql
SELECT setval(pg_get_serial_sequence('<table>','id'),
              GREATEST(COALESCE((SELECT MAX(id) FROM <table>), 1), 1));
```

### 8.7 切库后页面仍是旧数据

- 单进程：切换成功会自动失效缓存，刷新即可；
- 多进程 / 多副本：只有收到请求的那台切换了，必须重启全部副本（或用环境变量统一改）。

### 8.8 500 与日志

后端日志按请求打印；`/metrics` 有请求计数与耗时。
管理端操作失败会在页面顶部 alert 显示 `detail`（含阶段与 hint），先读它再去翻日志。

**若看到 500 且 body 为空、日志里是 `UnicodeEncodeError: 'latin-1' codec can't encode...`**：
那是错误响应自身崩了，不是业务失败（历史 bug：中文提示写进了 HTTP header，而 header 只允许
US-ASCII）。本版已修（`services/errors.py::safe_headers` 会 percent-encode），
门禁 `tests/test_error_header_encoding.py`。旧版本遇到时，升级后重试即可看到真正原因。

---

## 9. 发布前检查（逐条跑，全绿才发）

```bash
cd backend
ruff check . && ruff format --check .
MYPY=$(which mypy) bash scripts/typecheck.sh
python -m pytest -q --basetemp=/tmp/xf_pt
python scripts/dump_schema.py && git diff --exit-code tests/snapshots/schema.json

cd ../frontend && npm test          # 8 个门禁：engine/plan/template/script/crossend/component/demo/data-contract
```

发布后 5 分钟观察：`/api/health/ready` 200、错误率、切库相关接口无 400/500。

---

## 10. 日常节奏（建议）

| 频率 | 动作 |
| --- | --- |
| 每天 | `/api/health/ready`；看板「数据健康」红项 |
| 每周 | 备份一次并**校验**（不只是生成）；看 `data_changes` 有无异常批量改动 |
| 每月 | 覆盖矩阵复核（哪省哪年缺、原因是否仍成立）；备份恢复演练一次 |
| 每季度 | 数据新鲜度复核：`source_year` 是否落后一年以上；依赖与镜像重建 |
| 每年 | 招生季前：官方投档表导入 → 版本 validate → publish → 抽样对账 |
