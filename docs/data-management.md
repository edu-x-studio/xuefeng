# 后端数据管理方案（Data Management v1）

> 目标：让「年份」成为系统的一等公民——多年数据可并存、可校验、可发布、可回滚，
> 年度更新不再是一次性覆盖式改库，而是一条有审批、有留痕、有回退的流水线。

---

## 1. 现状与问题

改造前 `admission_baselines` 的唯一键是 `(province, subject, tier)`：

| 问题 | 后果 |
| --- | --- |
| 年份只是普通字段，不是主键的一部分 | 2024/2025/2026 无法共存，年度更新只能覆盖 |
| 覆盖即生效 | 改错一个数就直接影响线上，无法回退 |
| 无草稿态 | 更新过程中处于「半成品」，对外同样可见 |
| 无审计 | 谁在什么时候把河南/物理类/一本从 13 万改到 15 万，不可追溯 |
| 官方线与估算线混在一起 | 无法回答「哪些行还是沿用往年的旧官方线」 |

## 2. 数据分层

```
L0 原始源 raw/       官方 xls / pdf / 网页快照 + 抓取时间 + 来源 URL      （只读存档，不参与服务）
   ↓ 解析脚本 scripts/ingest_*.py
L1 结构化 staging/   backend/data/*.json（人工核对后可 diff、可 review）
   ↓ 播种 db/seed.py（源文件 SHA-256 幂等）
L2 服务层 serving/   SQLite/PostgreSQL：admission_baselines（按 year 分版本）
   ↓ 版本发布 services/data_versions.py
对外 API             只读取「当前生效年份」settings.data_active_year
```

- **L0 必须留档**：任何官方数据先落 `backend/data/raw/<year>/`，命名 `来源_省份_批次_年份.ext`；
- **L1 是唯一需要 code review 的数据**：JSON 里必须带 `meta.year / meta.sources / meta.coverage`；
- **L2 不再手工改**：一切变更走「补丁 / 发布 / 回滚」API 或 CLI，自动留痕。

**播种目标清单**（`db/seeds/_common.py::TARGETS`）：`authoritative` → `universities` → `admission`
→ **`school_lines`** → **`control_lines`** → **`volunteer_limits`** → `content` → `employment`
→ `civil_service` → `admin` → `identity` → `major_catalog` → `military` → `military_scores`
→ `foundation_kv` → `rank_segments` → `questions` → `content_source` → `school_graph` → `glossary`。

> `school_lines` 自 2026-12-09 起纳入：切库/新库必须把 14019 行做市校线一起落库，
> 否则「切换成功、校线全空」，页面表现为查不到任何投档线。official 行仍只由运营
> 上传考试院原表落库（缺 `source_url` 一律拒收），不在自动播种范围内。
>
> `control_lines`（2026-12-10）把 `admission_control_lines_2022_2026.json` 的
> 2022–2025 官方省控线补进 `admission_baselines`：生效年 2026 由版本机制独占，
> 历史年份只补事实、不设 `min_rank`（不臆造）。播种后基线从 280 行（仅生效年）
> 变为 715 行（2022=96 / 2023=96 / 2024=82 / 2025=161 / 2026=280）。
> `admission_baselines` 的覆盖槽位因此达到 `155/155`（100%），不再有历史缺口。
>
> `volunteer_limits`（2026-12-10）落 `volunteer_limits` 表（30 行），来源恒为
> `third_party_transcribed`——志愿数上限来自考试院《填报须知》的转述汇总，
> 永不标 official。

### 2.1 覆盖矩阵的唯一真源

- `services/coverage.py` 是注册表（`db/datasets.py`）里所有 **slots 形态**板块覆盖事实的唯一出口，全部用 SQL 聚合，不把整表读进内存。
- **数据库有行才算覆盖**。`data/rank_tables/` 磁盘文件只用于管理端 `GET /api/admin/data-coverage/debug` 的 `collected_on_disk` 辅助字段，不能反向证明已落库。
- `GET /api/data-coverage` 新增 `datasets.{rank_segments,school_lines,admission_baselines}`，每格包含 `rows` / `subjects` / `batches` / `official_rows` / `official_pct` / `status` / `gap_reason`；旧 `matrix` 保留一个版本并在 `deprecated` 中登记，供前端渐进迁移。
- 槽位口径：`slots = len(years) × 31`，且每个板块严格满足 `covered + missing = slots`；年份取库中真实年份与 2022–2026 采集窗口的并集，空库也必须保留 2026 的零覆盖事实。
- 来源占比档位**唯一真源**是 `services/data_contract.py::DISPLAY_TIERS`（8 档）：
  `official` / `official_transcribed` / `estimated_real` / `third_party_transcribed` /
  `estimated` / `derived` / `demo` / `unknown`。`coverage.BREAKDOWN_TIERS` 直接引用它，
  服务层与前端都不许再写第二张档位表（`tests/test_dataset_registry.py` 用 AST 拦截）。
- `split_tier()` 的判定链：先过别名表得到规范 tier，只有 `estimated` 再按原始值细分
  （`estimated_real` / `third_party_*`）；别名表里没有的取值一律 `unknown`——
  `unknown` 的语义是「代码写了一个词表不认识的来源」，必须暴露，不能悄悄折进 estimated。
- `GET /api/data-lineage` 同时给 `school_lines.breakdown`、顶层 `breakdowns`（注册表里所有 `coverage` 非 `none` 的板块）与 `datasets`（每个板块的 `label` / `domain` / `mode` / `year_semantics` / `summary`）。
- 校线导入先过 `precheck_conflicts`：同键不同批次进 `conflicts`，同键同批重复进 `duplicates`；正式导入按 `options.BATCH_PRIORITY` 保留一条并写 `data_changes`，冲突键超过 50 整份拒绝。

### 2.1.1 板块注册表（`db/datasets.py`）

12 个数据板块在**一个冻结 dataclass 清单**里声明，不再各写一份：

```python
DatasetSpec(key, label, domain, model, namespace, year_field, source_field,
            coverage=ROWS,      # slots / rows / none
            versioned=False,    # 是否进 data_versions 状态机
            importers=(),       # "cli:xxx" / "admin:xxx" / "client:xxx"
            sync_key="",        # 客户端同步键
            freshness="",       # "gated" / "exempt:<原因>"
            year_semantics="", note="")
```

派生函数是覆盖/版本/同步/新鲜度/管理端导入/CLI 工具清单的**唯一来源**：
`matrix_keys()` / `breakdown_keys()` / `versioned_keys()` / `freshness_gated()` /
`freshness_exempt()` / `sync_targets()` / `admin_importable()` / `cli_tools()`。

- 新增数据表必须注册，否则 `test_every_data_table_is_registered` 直接红（`INFRA_TABLES` 只放 `data_versions` / `data_changes` / `sys_config` 等基建表）。
- `coverage.DATASETS`、`client_sync.TARGETS`、`test_freshness` 里的门禁清单全部改成从注册表读，删掉手写副本——两处漂移曾是「新板块不进覆盖率/不同步/不查新鲜度」的根因。

### 2.1.2 治理字段

| 字段 | 语义 | 落地范围 |
| --- | --- | --- |
| `data_source` | 来源档位（存的是 `DISPLAY_TIERS` 的原值） | 全部带来源语义的表，统一 `String(32)` |
| `observed_at` | 数据**观测**时点（官方发布日期），未知即 `NULL`，不臆造 | rank_segments / school_lines / admission_baselines / majors / employment_paths / civil_service_stats |
| `ingested_at` | 数据**入库**时点 | 同上 |
| `source_year` | 口径年（这份数据描述的是哪一年） | 与 `year_field` 分开存，见 §3 |

- 迁移 `m013_governance_columns` 负责加列 + 把 `data_source` 从 `String(16)` 扩到 32
  （`official_transcribed` / `third_party_transcribed` 装不下 16，MySQL 会直接报 1406）。
- 迁移 `m014_normalize_source_tier` 把存量 `data_source='third_party_text'`（17649 行）
  改写为 `third_party_transcribed`，并写一条 `data_changes`（`action=migrate`,
  `operator=migration:014`）留痕。旧拼写曾让同一份数据在 `data_contract` 判 estimated、
  在 `coverage` 判 unknown，两边口径分叉。
- 落库新值必须过 `DC.canonical_source()`（`STORE_ALIASES` 收口旧拼写），
  不许在各服务里自己维护别名表。


### 2.2 公考报录比口径

- 数据库 `civil_service_stats.ratio` 只表示**官方公布**的报录比；逐岗官方通常不公布，仍存 0。
- 服务层对 `scope=position` 且 `applicants>0 && recruits>0` 的行输出 `ratio_derived`，并写入 `_derived_fields`，备注「按报名/招录人数估算，非官方报录比」。
- 前端只在 `ratio_derived` 存在时显示「竞争比（估算）」，不得把估算值写成「报录比」。

### 2.3 口径同源与新鲜度

- 院校规模/精英数只从 `services/university_stats.py` 与 `services/options.py` 取；前端只从 `constants/stats.ts` 取。业务代码里出现 2868/2893 数值常量即门禁失败；112/115 仅在精英语境下拦截。
- 所有带 `source_year` 的表必须纳入新鲜度门禁：`MAX(source_year) >= 当前年 - 1`。设计性留空的军校分数表、静态教育部名单必须写原因豁免，不能静默跳过。
- 门禁的两份清单由注册表派生：`freshness_gated()`（4 个）与 `freshness_exempt()`（2 个，每条带 `exempt:<原因>`）。新增带口径年的板块只要注册就会自动进检查；要豁免必须显式写原因，不写即红。

## 3. 年份的两个语义

同一行数据有两个年份，必须分开存：

| 字段 | 含义 | 例子 |
| --- | --- | --- |
| `year` | **版本年份**：这行属于哪个年度的数据集 | 2026 |
| `source_year` | **出处年份**：这个数值的真实发布年份 | 2024（沿用 2024 官方省控线） |
| `carried` | 是否沿用往年（`source_year < year` 自动置位） | True → 管理端标记「待更新」 |

这样管理端可以精确回答：*2026 版本里还有多少行用的是 2024 的官方线？*

## 4. 版本模型与生命周期

`data_versions` 表：一个 `(dataset, year)` 一条记录。

```
   clone/import          validate            publish
      ───────▶ draft ──────────▶ validated ──────────▶ published
                  ▲                                        │
                  │        补丁（revision+1）               │ 新版本发布
                  └────────────────────────────────────────┴──▶ archived
                                    rollback 可把任意历史版本重新置为 published
```

- `dataset`：`admission`（录取基线）/ `universities`（院校总表）/ `content`（专业与资源）；
- `status`：`draft` → `validated` → `published` → `archived`；
- `revision`：每次补丁自增，用于判断「发布后又被改过几次」；
- `checksum`：行内容 SHA-256 指纹，判断版本是否发生实质变化；
- `coverage`：该版本覆盖的省份列表；`check_result`：最近一次校验结论（JSON）。

**生效规则**：`settings.data_active_year` 指定当前对外生效年份，缺省取最新 `published` 版本。
业务读取（`repository.thresholds()`）一律带 `year` 条件，杜绝多年数据串味。

## 5. 年度更新 SOP

高考数据的自然节奏决定了更新时间线：

| 时间 | 数据 | 动作 |
| --- | --- | --- |
| 6 月下旬 | 各省控制分数线（批次线） | `new-year` 建草稿 → 回填 11 省官方批次线 |
| 6 月底 | 一分一段表 | 回填位次（985/211 入门位次优先） |
| 7–8 月 | 投档线陆续公布 | 分批 `patch`，每批后 `validate` |
| 8 月底 | 数据基本齐全 | `validate` → 无 error → `publish` |
| 全年 | 个别勘误 | `patch` + `reason`，发布后 `revision+1` |

命令流（等价于管理端按钮）：

```bash
# 1) 以 2026 为蓝本建 2027 草稿（沿用行自动标记 carried=True）
python scripts/manage_data.py new-year --from 2026 --to 2027 --operator alice

# 2) 查看待更新清单（按省份聚合的沿用行）
python scripts/manage_data.py pending 2027

# 3) 回填官方数据（逐条或脚本批量）
python scripts/manage_data.py patch --year 2027 --province 河南 --subject 物理类 \
    --tier 一本 --min-rank 130000 --min-score 540 \
    --source-url https://www.haeea.cn/... --operator alice

# 4) 校验（有 error 则退出码 1，CI 可直接卡住）
python scripts/manage_data.py validate 2027

# 5) 发布（旧版本自动归档，生效年份切换，缓存失效）
python scripts/manage_data.py publish 2027 --operator alice
```

### 5.1 自动化：GitHub Actions 年度更新工作流

`.github/workflows/data-annual.yml` 每年 **7 月 1 日 11:00（北京时间）**自动执行，也可手动触发：

1. 从静态数据源重建数据库（幂等播种）；
2. **以当前生效年份为蓝本创建下一年度草稿**（已存在则跳过）；
3. 跑 `validate`，把结论写进 Job Summary；
4. 导出「待更新清单 + 校验报告」为 Artifact；
5. 在仓库开（或追加评论到）`data-update` 标签的提醒 Issue，列出待回填省份与阻断项。

> 自动化只做「建草稿 + 校验 + 催办」，**不自动发布**——官方数据需要人工核对来源，
> 发布动作留给维护者（`workflow_dispatch` 时勾选 `publish` 才会在校验通过后自动发布）。

所有命令支持 `--json`（单行紧凑输出），方便 CI/脚本消费：

```bash
python scripts/manage_data.py status --json
python scripts/manage_data.py new-year --to 2027 --operator github-actions --json
python scripts/manage_data.py validate 2027 --json
python scripts/manage_data.py pending --year 2027 --json
```

## 5.2 同步编排（外部数据源管道）

`services/data_sync.py` 把「L0 外部源 → L1 静态 JSON → L2 数据库」串成可登记的同步任务，管理端「数据同步」页可直接点：

| 目标 | 类型 | 动作 |
| --- | --- | --- |
| `universities` / `admission` / `content` | seed | 仓库内静态 JSON 幂等播种进数据库 |
| `ingest_baseline` | pipeline | 跑 `scripts/ingest_gaokao_advisor.py`（勾选「拉取上游最新」时追加 `--sync`）重算 31 省基线 → 自动播种 `admission` |
| `build_universities` | pipeline | 跑 `scripts/build_universities_national.py` 抓教育部官方名单 → 自动播种 `universities` |

- 每个目标独立写一条 `sync_jobs`（状态 / 行数 / 耗时 / 操作人），pipeline 失败会记录脚本 stderr 末尾三行；
- pipeline 成功后连带播种的目标不会重复播种（避免两次写同一批数据）；
- 脚本超时 900s；联网失败不会污染已有数据（L1 文件未被改写）。

## 6. 单年/局部更新（补丁）

- **单条修正**：管理端基线表格直接改，或 `PATCH /api/admin/baselines/{id}`；
  body 支持 `min_score / min_rank / data_source / line / school / source_url / source_year / carried / reason`；
- **补录缺失行**：`POST /api/admin/baselines`（年份下已存在同键则拒绝，避免脏数据）；
- **批量导入**：改 L1 的 `admission_official_<year>.json` → 管理端点「同步数据源」重新播种；
  播种按 `year` 写入并刷新版本统计，**不会**误删其他年份；
- **撤销**：`POST /api/admin/changes/{id}/undo`，按审计记录把该字段还原（只支持字段级补丁）；
- 补丁后该行 `carried` 自动置 `False`（不再是「沿用往年」），`revision` +1。

## 7. 发布前校验规则

| 编号 | 规则 | 级别 |
| --- | --- | --- |
| R1 | 覆盖完整性：上一版本的每个 (省 × 科类 × 批次) 组合都必须存在 | error |
| R2 | 数值范围：`0 < 分数 ≤ 750`，`1 ≤ 位次 ≤ 3,000,000` | error |
| R3 | 层次单调性：沿 `985 → 211 → 一本 → 二本 → 专科`，位次递增、分数递减 | error |
| R4 | 官方行必须带 `source_url`（可追溯） | error |
| R5 | 同比波动：位次变化 > 40% 的行列出 | warning |
| R6 | 沿用占比：仍标记为「沿用往年」的行 > 50% | warning |

- 有 error 时 `publish` 默认拒绝，`--force` 可强制发布（会记入审计备注）；
- warning 不阻断发布，但会展示在管理端，提醒回填官方数据。

## 8. 发布、回滚与审计

- **发布**：校验通过 → 目标版本 `published` → 旧生效版本 `archived` → `data_active_year` 切换 → 缓存失效；
- **回滚**：`rollback <year>` 把任意还有数据的历史版本重新置为 `published`，秒级生效；
- **审计**：`data_changes` 记录 `clone / patch / create / publish / rollback / import`，
  含 `entity`（如 `河南/物理类/一本`）、`field`、`old_value`、`new_value`、`operator`、`reason`；
- 管理端「变更审计」页可按年份/数据集过滤，并支持按条 undo。

## 9. 自动化与调度

| 层级 | 机制 | 说明 |
| --- | --- | --- |
| 数据校验 | CI：`pytest` + `python scripts/manage_data.py validate <当前年>` | 结构性问题进不了主干 |
| 年度提醒 | 定时任务（每年 6 月 20 日） | 生成「上一版本沿用行清单」，提醒回填 |
| 抓取 | `scripts/ingest_*.py`（半自动） | 官方站点结构多变，保留人工核对环节 |
| 兜底 | JSON 文件 | 数据库不可用时服务仍可读 `backend/data/*.json` |

## 10. 目录与文件规范

```
backend/data/
├── raw/<year>/                     # L0 原始件（只增不改）
├── admission_real_baseline.json    # L1 31 省推算基线（meta.year = 版本年份）
├── admission_official_<year>.json  # L1 官方覆盖层（meta.sources 必填）
├── universities_national.json      # L1 教育部全国高校名单
└── xuefeng.db                      # L2 服务库
```

新增年份的官方覆盖层按 `admission_official_<year>.json` 命名，
播种时以 `meta.year` 作为版本年份写入，旧年份文件保留可随时回滚。

## 11. 命令 / API 对照

| 操作 | CLI | API | 管理端 |
| --- | --- | --- | --- |
| 版本总览 | `status` | `GET /api/admin/versions` | 数据版本页 |
| 建新年度 | `new-year` | `POST /api/admin/versions/clone` | 「新建年度」 |
| 校验 | `validate` | `POST /api/admin/versions/{year}/validate` | 「校验」 |
| 发布 | `publish` | `POST /api/admin/versions/{year}/publish` | 「发布」 |
| 回滚 | `rollback` | `POST /api/admin/versions/{year}/rollback` | 「回滚」 |
| 待更新 | `pending` | `GET /api/admin/versions/{year}/pending` | 待更新清单 |
| 单条补丁 | `patch` | `PATCH /api/admin/baselines/{id}` | 表格内联编辑 |
| 变更审计 | `changes` | `GET /api/admin/changes` | 变更审计页 |
| 撤销 | — | `POST /api/admin/changes/{id}/undo` | 「撤销」 |

## 12. 院校投档线（D1）与版本机制的关系

院校投档线落在 `school_lines` 表（唯一键 `(year, 省, 科类, 院校, 专业组)`），与 `admission_baselines` 分工：

| 数据集 | 粒度 | 用途 |
| --- | --- | --- |
| `admission_baselines` | 省 × 科类 × 批次 | 冲/稳/保的**门槛**判定 |
| `school_lines` | 省 × 科类 × 院校（× 专业组） | 院校行的**真实最低分/位次** |

- 导入入口：`scripts/import_school_lines.py`（`--commit` 才写库）或管理端「校线导入」；
- 导入审计：写 `data_changes`（`dataset=school_lines`, `action=import`），可按行追溯旧值；
- **尚未纳入** `data_versions` 的草稿/发布状态机（属于后续工作）：目前导入即生效，
  因此建议先 dry-run 核对匹配报告，或先小范围导入、确认后再整省替换；
- 覆盖情况：`GET /api/school-lines/coverage`，或管理端「校线导入 → 导入覆盖」。

## 13. 演进路线

- [x] 板块注册表（`db/datasets.py`）：12 个数据板块一处声明，覆盖/版本/同步/新鲜度/导入清单全部派生；
- [x] 口径词表归一：`DISPLAY_TIERS` 8 档唯一真源，`third_party_text` 历史值已迁移；
- [x] 治理字段补齐：`data_source` / `observed_at` / `ingested_at` / `source_year` 进基表（迁移 m013）；
- [x] 历史年份省控线补齐：`admission_baselines` 280→715 行，覆盖 155/155 槽；
- [ ] 院校总表 / 内容数据集接入同一套版本机制（`versioned_keys()` 目前只有 1 个板块）；
- [ ] `school_lines` 纳入版本状态机（草稿 → 校验 → 发布），与省控线一起按年发布；
- [ ] 校线 2026 年份数据采集（目前只有 2025，且全部为 `estimated_real`）；
- [ ] 版本间差异报告：发布前可预览「相对上一年哪些行变了、变了多少」；
- [ ] 官方数据抓取自动化（先做省控线，投档线仍需人工核对）；
- [ ] 多人协作：草稿态下支持「提交审核」，审核通过才能发布。
