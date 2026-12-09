# 数据全生命周期实施规划（2026-12-09）

> 目标：把「每种数据从哪来、怎么验、落到哪张表、算什么、从哪个接口出去、页面怎么用」
> 一条一条写死，变成可施工、可验收的清单。
>
> 读法：**先看第 2 节的板块表找到你要动的那块**，再看第 3 节的横切能力（版本/审计/存证），
> 最后按第 4 节的分批顺序施工。凡标「待核」的都是尚未验证的假设，不要当结论用。

---

## 0. 本轮前置：切库问题已修复（2026-12-09）

管理端「系统设置 → 数据库配置」从 SQLite 切到 PostgreSQL 时提示「已切换并完成初始化播种」，
实际新库一行数据都没有，重启后服务被钉在空库上。三条根因已分别修掉：

| 症状 | 根因 | 修法 |
| --- | --- | --- |
| 页面报成功、库里 0 行 | `ensure_seeded()` 把异常吞成 `{"error":...}`，`apply_config` 只把「抛异常」当失败 | 播种支持 `strict`；`apply_config` 分 `env_locked/connect/init/seed` 四阶段，任一失败回滚且**不落盘**；播种后院校数 0 也判失败 |
| PG 上播种直接抛 `StringDataRightTruncation` | `data_source="third_party_transcribed"`(23) 写进 `String(16)`，SQLite 不校验、PG 校验 | 三列扩容（16→32/32→128）+ 迁移 `m011` + 快照同步 |
| 部署态根本切不了 | 镜像只装 `requirements.lock`，其中没有任何数据库驱动 | `psycopg[binary]` 进运行时清单与锁文件 |
| 切换要 110 秒，网关先超时 | 逐行 `SELECT` + 逐行查权威表 + 逐条 `add` | 一次预取 + Core executemany + `code_map`，**110s → 17s** |
| 切换后校线全空 | `school_lines` 不在播种目标里 | 纳入 `TARGETS`，与其余目标同事务落库 |

实测（本地 PostgreSQL 16，全新库）：33 张表、院校 2893、基线 280、校线 14019、
一分一段 101492、公考 17；重启后 `source=admin-config`，`/api/health/ready` 200 且
`degraded=false`；校线 `university_code` 空值 0 条。

---

## 1. 全局口径铁律（所有板块共用，改任何板块前先读）

1. **唯一真源在 DB**：运行时只读 `authoritative_docs`（文档型）或行级表；
   `backend/data/*.json` 与 `shared/*.json` 只在**播种期**读一次。
   新增数据一律走「文件 → 播种 → 表」，不要在服务里再 `open()`。
2. **两个年份必须分开**：`year` = 生效年份（对外口径），`source_year` = 数据实际年份。
   跨年沿用要在 `carried` 上标出来，不许把旧年数据当今年。
3. **`data_source` 只有四档**：`official`（官方原表 + `source_url` + `artifact_sha256`）、
   `estimated_real`（真实抓取快照，非官方）、`third_party_transcribed`（第三方转录/二次统计）、
   `estimated`（规则推算）。第三第四档前端必须可见，不能与官方混排。
4. **不臆造**：查不到就返回空 + 前端「待核」，不编校名、不补分数（军校分数表就是照此留空的）。
5. **统计只有一个出口**：院校/身份/省份口径走 `services/university_stats.py`，
   省份字面量只在 `services/options.py`；查询实现只在 `services/university_pool.py`。
6. **方言可移植**：不写 SQLite 专有 SQL；`VARCHAR(n)` 的 n 必须装得下真实取值；
   批量写用 `db.database.bulk_insert_rows`（executemany），不要逐行 `session.add`。
7. **缓存纪律**：失效只能发生在提交后（`run_after_commit`），换库后必须 `cache.invalidate_all()`。

---

## 2. 逐板块清单

每块固定六行：**真源 → 校验 → 落库 → 计算 → 出口 → 缺口/验收**。

### 2.1 院校主数据（identity）

| 维度 | 内容 |
| --- | --- |
| 真源 | 教育部全国高等学校名单（`data/universities_national.json`）+ 军校/公安/合并别名（`data/unified_universities.json`） |
| 校验 | 名单条数 2868；身份表行数 2893（+22 军校 +2 聚合 VG +1 合并别名）；`in_national_list` 标记 2869（含合并别名） |
| 落库 | `university_identities`（2893，主键 code）、`universities`（旧表，兼容）、`elite_universities`（112 官方清单）、`authoritative_docs:unified_universities` |
| 计算 | `university_pool` 负责筛选，`university_stats` 负责计数；985/211 双口径：官方清单 112 / 对外 `is_985|is_211` 排除 VG = 115 |
| 出口 | `GET /api/universities`、`/api/stats/universities`、`/api/meta/options`；管理端 `identity` / `universities` 页 |
| 缺口/验收 | 验收：`identity-counts` 的 `elite=115`、`elite_official=112` 与看板同数；`degraded=true` 时前端标「旧表兜底」。**待补**：省份分布单列 `province_unknown`（军校无校址）需在页面上有说明 |

### 2.2 录取基线（admission_baselines）

| 维度 | 内容 |
| --- | --- |
| 真源 | `data/admission_real_baseline.json`（gaokao-advisor 重算）+ `data/admission_official_2024.json`（官方省控线/入门投档位次） |
| 校验 | 官方行必须有 `source_url`；官方覆盖同键时第三方行不入库；`min_rank` 为 0 的行不参与位次计算 |
| 落库 | `admission_baselines`（省×科类×批次×year，唯一键含 year）；版本元数据在 `data_versions` |
| 计算 | `services/admission.py` 按 `settings.data_active_year` 取当前生效版本；`carried` 行标记跨年沿用 |
| 出口 | `GET /api/admission/search`、`/api/admission/volunteer-limit`；管理端 `baselines` / `versions` |
| 缺口/验收 | 实测 2026：280 行（官方 183、沿用 22）。**待补**：`year` 维度的覆盖矩阵要能在管理端一屏看出「哪省哪科类缺」 |

### 2.3 省控线（年度罗盘）

| 维度 | 内容 |
| --- | --- |
| 真源 | 阳光高考逐年官方控制线主表 → `data/admission_control_lines_2022_2026.json`（31 省，2022–2026） |
| 校验 | 该表**没有位次**，`min_rank` 必须留空，禁止与位次口径混用 |
| 落库 | `authoritative_docs:control_lines`（文档型）；`foundation_kv` 存配套字典 |
| 计算 | `services/control_lines.py` 只按年查询，不进入实时冲稳保 |
| 出口 | `GET /api/admission/control-line-years`、`/api/admission/control-lines`；前端分包 `compass`（历年省控线） |
| 缺口/验收 | 验收：接口返回年份 2022–2026，且每省都有 `source_url` |

### 2.4 院校投档线（school_lines）—— 本轮重点

| 维度 | 内容 |
| --- | --- |
| 真源 | ① 自托管快照 `data/school_lines_estimated_real.json.gz`（14019 行，标 `estimated_real`）；② 官方原表：考试院 PDF/ZIP 上传（`/api/admin/school-lines/import-pdf`）或 `data/official/` 落地区 |
| 校验 | 官方行必须 `source_url`；校名要匹配到 2868 名单（`match_method` 记 exact/normalized/contains/fuzzy）；匹配不到用原写法存 `university_input` |
| 落库 | `school_lines`（年×省×科类×院校×专业组），`university_code` 补统一主键；官方原表字节存 `source_artifacts`（sha256 存证） |
| 计算 | `same_rank`（同分去向，位次区间查校线）、`verdict` 的冲稳保倍数、`major_groups`（按选科规则推导专业组） |
| 出口 | `GET /api/school-lines`、`/coverage`、`/api/same-rank/schools`；管理端 `school-lines` / `official-intake` / `official-assets` |
| 缺口/验收 | 已修：纳入播种目标（否则切库后全空）、批量写入（65s→4.8s）、`code_map` 补齐 `university_code`（实测 0 空值）。**待补**：官方行占比与逐省覆盖要在 `data-coverage` 里可见并可下钻 |

### 2.5 一分一段（rank_segments）

| 维度 | 内容 |
| --- | --- |
| 真源 | `data/rank_tables/<省>/<年>.json`（94 个文件，2022–2026，覆盖 30 省） |
| 校验 | 每行 `[score, seg_ben, cum_ben, seg_zhuan, cum_zhuan]`；`data_source` 区分 official / third_party_text |
| 落库 | `rank_segments`（年×省×科类×分数），实测 101492 行 |
| 计算 | `equiv_score`（分数→位次→等效分）、`same_rank`、`verdict` 的位次换算底座 |
| 出口 | `GET /api/rank-tables/*`、`/api/equiv/*`；管理端 `rank-sync` |
| 缺口/验收 | **待补 1**：`rank_sync` 目前无定时调度（`next_run` 字段不存在），依赖人工点「按省同步」。**待补 2**：同步失败要落 `sync_jobs` 并可重试 |

### 2.6 等效分 / 同分去向（计算层，无独立表）

| 维度 | 内容 |
| --- | --- |
| 真源 | `rank_segments` 为主，`data/score_tables.json`（可选覆盖层）与 `admission_official_2024.json` 兜底 |
| 计算 | `equiv_score`：分数 →(本年曲线) 位次 →(目标年曲线) 等效分；`same_rank`：位次 ±delta 查校线 |
| 出口 | `GET /api/equiv/curve`、`/convert`、`/api/same-rank/schools`、`/coverage` |
| 缺口/验收 | 验收：缺省数据的省必须返回「暂无」而不是空数组假装有；每行带 `data_source`/`source_year`/`source_url` |

### 2.7 专业目录与专业组

| 维度 | 内容 |
| --- | --- |
| 真源 | 教育部专业目录（`data/major_catalog.json`）+ 门类/大类分类（`shared/content.json` → 行级表 `majors`） |
| 校验 | 专业名去重；`code` 由管理端补齐（`POST /api/admin/majors/{name}/code`） |
| 落库 | `majors`（212）、`authoritative_docs:major_catalog` |
| 计算 | `major_groups`：选科要求（物理+化学 / 不限 / 历史）× 院校类别 → 组号 01/02…，全部标 `estimated` |
| 出口 | `GET /api/majors`、`/api/major-groups`、`/api/major-groups/universities`；管理端 `majors` / `dictionary` |
| 缺口/验收 | **待核**：专业组是规则推导，不是考试院原表——前端必须持续标注「估算」，且不能出现在「官方」筛选里 |

### 2.8 军校（military）

| 维度 | 内容 |
| --- | --- |
| 真源 | `data/military_registry.json`（院校与身份）、`data/military_scores.json`（分数，**当前为空**）、`data/military_registry.json::sources` |
| 校验 | 官方分必须 `source_url` + `artifact_sha256` 齐全（`data_contract.can_be_official`）；军校现役名必须在别名表**之前**精确归一，否则 `military` 标记丢失、政审提示不出现、会混进普通推荐池 |
| 落库 | `authoritative_docs:military_registry`、`military_scores`、`military_sources`、`military_claims`（人工核验轨迹） |
| 计算 | `military_graph`、`military_scores`；军校 `in_general_pool=False` |
| 出口 | `GET /api/military/graph`、`/api/military/scores`；管理端 `military-verify` |
| 缺口/验收 | 分数表**设计上留空**（官方逐校表多为图片/PDF，未转录不臆造），前端必须显示「待核」+ 逐校官网入口，这是合规选择不是缺陷 |

### 2.9 公安/司法（police）

| 维度 | 内容 |
| --- | --- |
| 真源 | `data/police_registry.json` |
| 落库 | `authoritative_docs:police_registry` |
| 计算 | `military_graph` 同源的图谱构建（police 分支）；司法类 `police_type=司法` |
| 出口 | `GET /api/police/graph`；管理端 `identity`（公安页签） |
| 缺口/验收 | 验收：更名旧名（天津/内蒙古警察学院等）能通过别名归一到现役名 |

### 2.10 公考（civil_service）

| 维度 | 内容 |
| --- | --- |
| 真源 | `data/civil_service_official.json`（国家公务员局公告数字，标 `official`）+ `data/civil_service.json`（第三方汇总，标 `third_party_transcribed`） |
| 校验 | 官方 summary 优先，第三方同键跳过；`ease` 是**岗位充裕度代理指标**，不是录取概率 |
| 落库 | `civil_service_stats`（考试×年×scope×key；scope = summary/major/position） |
| 计算 | `civil_service` 的 overview / by-major / ranking |
| 出口 | `GET /api/civil-service/*`；前端分包 `civilService`；管理端 `official-intake` |
| 缺口/验收 | 本轮修掉的列宽问题就在这里（`data_source` 23 字符装进 16）。**待补**：`positions`（逐岗）目前只有第三方转录，且 `ratio` 恒 0，页面不得展示「报录比」 |

### 2.11 就业（employment）

| 维度 | 内容 |
| --- | --- |
| 真源 | `data/employment_paths.json` + `data/employment_reports.json`（含官方就业质量报告 23 份） |
| 落库 | `employment_paths`（255）、`employment_reports`（37 份，其中官方 23）、`authoritative_docs:employment_*` |
| 计算 | `employment`：职业族/专业映射/路径 |
| 出口 | `GET /api/employment/jobs|families|majors|paths` |
| 缺口/验收 | 验收：官方报告必须带年份与来源链接；无报告的院校显示「暂无」而非均值填充 |

### 2.12 内容资产（content / questions / glossary / school_graph / resources）

| 维度 | 内容 |
| --- | --- |
| 真源 | `shared/content.json`、`shared/domain_glossary.json`、`shared/school_graph.json` |
| 落库 | `questions`(8)、`resources`(10)、`glossary_nodes`(27)/`glossary_edges`(32)、`school_graph_nodes`(128)、`content_sources`(7) |
| 计算 | `content`（bundle 组装）、`glossary`、`school_graph` |
| 出口 | `GET /api/content`、`/bundle`、`/api/resources`；前端分包 `graph`、`diagnose` |
| 缺口/验收 | `glossary_edges.relation` 本轮扩容到 128（该列既放短标签也放整句）；**待补**：`major_groups` 里残留未使用的 `_CONTENT_FILE` 常量，应清掉避免误导「还在读 JSON」 |

### 2.13 政策底表（批次/志愿限额/特殊招生/考试院）

| 维度 | 内容 |
| --- | --- |
| 真源 | `data/batch_taxonomy.json`、`volunteer_limits*.json`、`special_admission_types.json`、`exam_authorities.json`、`province_admission_sources.json` |
| 落库 | `foundation_kv`（14）+ `authoritative_docs:*` |
| 出口 | `GET /api/meta/options`、`/api/admission/volunteer-limit`、`/api/exam-authorities`；管理端 `ground-rules` |
| 缺口/验收 | 验收：每个省的政策链接可点且非域名首页（`exam_authorities` 已有官方域名校验） |

### 2.14 推荐与结论（计算层）

| 维度 | 内容 |
| --- | --- |
| 输入 | `admission_baselines`（门槛）+ `school_lines`（校线）+ `rank_segments`（位次）+ `university_identities`（身份）+ `major_groups` |
| 计算 | `verify`（能上哪档）、`verdict`（冲/稳/保：0.70–0.92 / 0.92–1.12 / 1.12–1.50 倍）、`recommend`（院校池） |
| 出口 | `POST /api/verify`、`POST /api/verify/batch`、`GET /api/verdict`、`/api/recommend/schools`；前端 `verdict` / `recommend` / `plan` / `verify` |
| 缺口/验收 | 验收（P0 已达成）：`facts` 门槛速览必须渲染、`bands[].key` 是英文 `reach/match/safe`（theme 侧归一后映射）、`band--*` 动态类有 CSS；演示数据必须与后端字段逐一对齐（`frontend/tests/data-contract.test.mjs`） |

### 2.15 治理与审计（横切）

| 表 | 职责 | 出口 |
| --- | --- | --- |
| `data_versions` | 数据集版本状态机：validate → publish → rollback | `/api/admin/versions/*` |
| `data_changes` | 逐字段变更留痕（旧值/新值/原因/操作人），支持撤销 | `/api/admin/changes`、`/changes/{id}/undo` |
| `draft_relations` | 草稿态关联（提交 → 确认/驳回） | `/api/admin/drafts/*` |
| `source_artifacts` | 原表字节存证（sha256 + 抓取时间 + 状态） | `/api/admin/source-archive/*` |
| `sync_jobs` | 同步作业（目标/状态/行数/耗时/操作人） | `/api/admin/jobs/{id}` |
| `todo_tasks` / `approvals` | 待办认领闭环 / 高风险双人复核（自确认禁止） | `/api/admin/todos`、`/approvals` |
| `settings` | 运行时键值（`auth_secret`、`seed_sig:*`） | 不对外 |

---

## 3. 横切能力与现状判据

| 能力 | 现状 | 判据 |
| --- | --- | --- |
| 版本发布 | 有（按年 validate/publish/rollback，支持 clone） | 发布前阻断项为 0；回滚可回到任一历史版本 |
| 变更审计 | 有（`data_changes` + undo） | 任何写操作都能查到「谁、何时、改了什么、为什么」 |
| 来源存证 | 有（`source_artifacts` + sha256） | 官方行必须能追到字节；外链失效不影响真实性 |
| 数据血统/覆盖 | 有（`/api/data-lineage`、`/api/data-coverage`） | 每个板块都能回答「哪省哪年缺、缺多少、为什么缺」 |
| 降级 | 有（`degraded` + `scopeNote`） | 旧表兜底 / 离线估算 / 在线权威 三态必须区分显示 |
| 缓存 | 有（`cache.invalidate_all()` + `run_after_commit`） | 写后立即可见；切库后无旧值残留 |
| 方言可移植 | 本轮补齐（列宽/驱动/序列/批量写） | `tests/test_dialect_portability.py` 全绿；真实 PG 切换 17s |
| 备份 | **仅 SQLite** | 切 PG 后必须用 `pg_dump`，页面已提示，但没有托管备份入口 |

---

## 4. 分批施工顺序

每批都必须「门禁先红 → 实现 → 转绿 → 负向变异 → 提交」，一批一提交。

### P0（已完成，2026-12-09）
切库正确性 + 完整性 + 性能 + 可移植性门禁（见第 0 节）。

### P1 · 口径与完整性（下一批，按板块推进）
1. **覆盖矩阵**：`data-coverage` 输出「板块 × 省 × 年」的缺失清单，管理端一屏可下钻（校线/一分一段/基线三块优先）。
2. **官方占比**：每个板块给出 `official / estimated_real / third_party / estimated` 四档行数与占比，页面必须可见。
3. **公考口径**：`positions` 的 `ratio` 恒 0，页面禁用「报录比」文案；`ease` 明确标为「岗位充裕度代理」。
4. **校线去重**：`(year, province, subject, university, group_code)` 唯一性校验 + 冲突报告（含 `batch` 差异）。

### P2 · 自动化与调度
1. **定时同步**：`rank_sync` 增加 `next_run`/`last_run` 与调度入口（当前只能人工点）。
2. **同步失败重试**：失败落 `sync_jobs` 并可一键重跑；连续失败进待办。
3. **备份多方言**：PG/MySQL 走各自原生备份（`pg_dump`/`mysqldump`），页面区分「SQLite 快照」与「外部库原生备份」。

### P3 · 运营闭环
1. 待办「留言」语义定案（`todo_tasks.comment` 单字段覆盖 vs append-only 事件流）。
2. 异步作业多实例语义（后台线程只在单进程内有效，多副本需外部队列或 DB 轮询）。
3. 移动端布局与信息密度复看（固定尺寸截图回归）。

---

## 5. 门禁清单

**已有（本轮新增/加强）**

- `tests/test_dialect_portability.py`：播种失败必须失败、值宽必须装得下、驱动必须随镜像、校线必须进播种目标（四条都做过负向变异，确认能真实转红）。
- `tests/test_schema_parity.py`：模型 ↔ 快照 ↔ 老库升级三向一致（列宽变更必须同步 `m011` 与快照）。
- `tests/test_migrations.py`：版本号连续无断号（改为按 `STEPS` 推导，不再写死 1..10）。
- `frontend/tests/data-contract.test.mjs`：前端演示数据与后端字段逐一对齐。

**待补**

- 运行期 JSON 直读点普查（方法：对 `services/*` 做 AST 扫描，找「从 router 可达且含 `open()/json.load`」的函数，输出白名单）。
- 口径一致性门禁：`national_count=2868` / `total=2893` / `elite_official=112` / `elite=115` 四处数字必须同源，任何一处硬编码即红。
- 数据新鲜度门禁：每个板块的 `source_year` 不得早于「当前年 − 1」，过期即进待办。

---

## 6. 本轮遗留（未改，需拍板）

1. **演示模式**（`isDemo/setDemo` + `demoData.ts` 652 行）与**博雅夜主题**：仍在，等方案确认。
2. 上轮标注的三项「疑似需人工确认」：待办 `warehouse` 跳转映射、看板 `critical` 是否含已完成、部分 `el-dialog` 复用未清 `model`。
3. `backend/.coverage` 仍被 git 跟踪，每轮要手动 `git checkout`，建议进 `.gitignore`。
