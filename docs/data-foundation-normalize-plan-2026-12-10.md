# 数据地基归一施工图（B0–B5，2026-12-10）

> 目标：把 53 个采集入口、9 个业务板块、3 套口径词表、3 种写入语义收敛成**一套注册表 + 一套契约 + 一套流程**，
> 先修地基（不碰数据语义），再逐业务对称化。
> 纪律沿用 P1：门禁先红 → 实现转绿 → 负向变异确认会红 → 一单一提交 → 未经批准不推送。

---

## 1. 采集工具全景（实测：53 个入口）

| 类别 | 数量 | 清单 | 写入语义 |
|---|---|---|---|
| 抓取/采集 | 4 + 31 | `scrape_rank_tables`、`collect_website_fields`、`discover_employment_reports`、`archive_employment_reports`；`rank_sync/provinces/*` 31 省适配器 | `--commit` 才写（3/4） |
| 导入落库 | 8 | `import_rank_tables`、`import_school_lines`、`import_official_table`、`import_province_batch`、`import_crawler_school_lines`、`import_control_lines`、`import_civil_positions`、`ingest_gaokao_advisor` | 默认写库，部分有 `--dry-run` |
| 构建静态源 | 7 | `build_universities_national`、`build_unified_universities`、`build_major_catalog`、`build_control_lines`、`build_volunteer_limits_official`、`build_school_graph`、`expand_majors` | **6 个无 argparse，直接执行即覆盖写** |
| 维护/导出 | 3 | `refresh_data_date`、`export_manual_template`、`export_school_line_seed` | `--dry-run` / 只读 |
| 管理端入口 | 8 | 校线 5（import / import-seed / import-official / import-official-file / import-pdf）+ 一分一段 1（`rank-tables/sync`）+ 通用同步 2（`/sync`、`/sync/async`） | 直写 + 台账 |

CLI 可启动性验证（`--help`，只读，指向临时库副本）：**16 个 rc=0，6 个无 argparse**。
「工具」与「脚本」混用，是归一的第一道坎。

---

## 2. 库内真值（`/tmp/xf_stat.db`，33 表，单跑全量后的干净状态）

| 板块 | 表 | 行数 | 年份 | 来源分布 |
|---|---|---|---|---|
| 一分一段 | `rank_segments` | 101492 | 2022–2026 | official 83843 / **third_party_text 17649** |
| 校线 | `school_lines` | 14019 | **只有 2025** | estimated_real 14019 |
| 录取基线 | `admission_baselines` | 280 | **只有 2026** | official 183 / estimated 97 |
| 院校主数据 | `universities` / `university_identities` | 2868 / 2893 | — | 无 `data_source` |
| 专业 | `majors` | 212 | — | 无 `data_source` |
| 就业路径 | `employment_paths` | 255 | — | estimated 255 |
| 就业报告 | `employment_reports` | 37 | — | official 37 |
| 公考 | `civil_service_stats` | 17 | 2022 / 2025 / 2026 / **2027** | official 4 / third_party_transcribed 13 |
| 军校 | `military_scores` | **0** | — | — |
| 原件留档 | `source_artifacts` | **0** | — | — |
| 学校图谱 | `school_graph_nodes` | 128 | — | 无 `data_source` |
| 权威副本 | `authoritative_docs` | 17 命名空间 | — | 带 sha256 |

另有 **23 个 JSON**、其中 6 个未进 `authoritative_docs`（`admission_official_2024`、`admission_real_baseline`、`admission_sample`、`civil_service.json`、`seed.meta`、`universities.json`、`universities_national`）。

---

## 3. 五处不对称（本次清点的核心结论）

### 3.1 存在形态不对称：一份数据三种活法

同一个板块可能同时存在于 **JSON 文件 / `authoritative_docs` 副本 / 结构化表**，三者之间没有一致性校验；
`volunteer_limits`、`university_websites`、`batch_taxonomy`、`province_admission_sources` 等 10 个资产**只有 JSON，库内无表**。
P1-W1 在一分一段上刚修过这个病（磁盘文件冒充已落库），其余板块未修。

### 3.2 口径词表不对称：两套 5 档，互不认账

| 出口 | 词表 | `third_party_text`（17649 行）落点 |
|---|---|---|
| `services/data_contract.py` | official / official_transcribed / derived / estimated / demo | `estimated`（正确） |
| `services/coverage.py`（W2） | official / estimated_real / third_party_transcribed / estimated / unknown | **`unknown`（误判）** |

同一个值在两个门禁里被判成不同档位，前端抽屉会把 17% 的一分一段显示成「来源未知」。

### 3.3 板块清单不对称：三份名单，覆盖面递减

- `coverage.DATASETS` = 3（一分一段 / 校线 / 录取基线）
- `client_sync.TARGETS` = 3（rank_table / school_lines / admission）
- `data_versions` 实际只有 1 个 dataset（admission，1 行）
- 实际有采集工具在跑的板块 ≥ 9

结果：**覆盖只看得见 3/9，版本只服务 1/9，同步只推 3/9**，专业/就业/公考/院校主数据在治理视野外。

### 3.4 治理字段不对称：时效四件套只剩一件

| 字段 | 拥有该列的表数 | 备注 |
|---|---|---|
| `updated_at` | 22 | 语义混杂（写入时间 vs 观测时间） |
| `source_url` | 10 | |
| `year` | 9 | |
| `data_source` | **6** | 院校主数据、专业、图谱没有 |
| `source_year` | **4** | |
| `carried` | 1 | 仅 `admission_baselines` |
| `observed_at` / `ingested_at` | **0** | 名义上的四件套，实际不存在 |

### 3.5 流程不对称：导入、审计、覆盖、对外四段只有校线闭合

校线：CLI 5 种入口 + 管理端 5 个端点 + 冲突预检 + `DataChange` 留痕 + 覆盖统计 + 溯源台账，闭环；
公考/就业/专业：只有 CLI 一个入口，无预检、无覆盖、无管理端、无版本。**「逐个业务对称」就是把这四段补齐到同一形状。**

---

## 4. 地基层设计：指标注册表（B0 的唯一交付）

新增 `backend/data/datasets.py`（纯声明，无 IO）：

```python
@dataclass(frozen=True)
class DatasetSpec:
    key: str                 # rank_segments / school_lines / majors ...
    label: str
    model: type[Base] | None # 无表的 JSON 资产为 None
    namespace: str | None    # authoritative_docs 命名空间
    year_field: str | None   # "year" / "source_year" / None
    source_field: str | None # "data_source" / None
    tiers: TierProfile       # 该板块合法的来源档位
    coverage: CoverageMode   # SLOTS / ROWS / NONE
    versioned: bool          # 是否进 data_versions
    importers: tuple[str, ...]   # 允许的导入入口（CLI / admin）
    gate: str                # 对应门禁测试名
```

派生能力（全部从注册表生成，禁止各自写死）：

1. `coverage.DATASETS` → `tuple(s.key for s in SPECS)`，矩阵按 `coverage` 模式分派
2. `client_sync.TARGETS` → 从 `importers ∩ admin` 生成
3. `data_versions` 的 dataset 白名单 → `versioned=True` 的子集
4. `freshness` 门禁 → `year_field == "source_year"` 的子集
5. 管理端导入页 → `importers` 含 admin 的板块
6. 前端常量 → 从 `/api/data-lineage` 的 `datasets` 读，不再手写

**B0 不改任何数据，只把「板块」变成可枚举、可校验的一等公民。**

---

## 5. 分六批施工

| 批次 | 范围 | 关键动作 | 门禁 |
|---|---|---|---|
| **B0 地基** | 注册表 + 词表归一 | `datasets.py`；`data_contract` 与 `coverage` 共用一套 tier 归一；`observed_at`/`ingested_at` 进基表 | 注册表覆盖所有 9 板块；两套词表口径等价性用例；缺字段即红 |
| **B1 院校主数据** | 2868 / 2893 / 112 与 115 | 主数据加 `data_source` + `source_year`；`university_identities` 与 `universities` 一致性校验 | 数量只从 `university_stats` 出；两表差集可解释 |
| **B2 一分一段** | 101492 行 | `third_party_text` 归一到 `third_party_transcribed`（**需你确认是否改历史值**）；31 省适配器统一 `AdapterResult` | 来源占比 `unknown=0`；每省每科类有 `source_url` |
| **B3 省控线与校线** | 280 / 14019 | 基线补 2022–2025 历史年份；校线补 2026（标记待采集）；两表共用 `BATCH_PRIORITY` | 覆盖矩阵 31 省 × 5 年可解释；跨批次冲突 0 |
| **B4 专业与就业** | 212 / 255 / 37 | `majors` 加 `data_source`；就业报告与 `source_artifacts` 打通（当前 0 行） | 专业条条有代码或 `needs_verification`；留档 sha256 可核 |
| **B5 公考 / 军校 / 志愿限制** | 17 / 0 / JSON | 公考 2027 年份语义标注；军校豁免写进注册表；`volunteer_limits` 落表 | `source_year` 新鲜度；无表资产清单清零 |

每批固定四步：**先红（门禁）→ 转绿（实现）→ 负向变异（确认会红）→ 文档 + 提交**。

---

## 6. 验收口径

- 一个数字只允许一个出口：`/api/data-lineage` 的 `datasets` 覆盖注册表全部 12 板块（实际落地 12，非方案稿里的 9），`unknown` 档为 0 或带原因
- 一个板块只允许一套流程：导入（CLI + 管理端）→ 留痕（`DataChange` / `source_artifacts`）→ 覆盖（注册表）→ 对外（契约）
- 一个字段只允许一种语义：`observed_at`（数据观测日）/ `ingested_at`（落库日）/ `source_year`（口径年）/ `carried`（沿用），四者互不替代
- 全量门禁维持：917 passed / 覆盖率 ≥ 84% / ruff + mypy 0 错

## 7. 边界

- 本图**只立规矩、不臆造数据**：B2 的历史值归一、B3 的 2026 校线补采都需要你确认口径与来源
- 本机无 MySQL 服务，方言侧只做静态 DDL 与键长算术

---

## 8. 实施状态（B0–B5 已落地，2026-12-10）

### 8.1 交付清单

| 批次 | 实际交付 | 关键文件 |
|---|---|---|
| **B0 地基** | 12 板块 `DatasetSpec` 注册表；`DISPLAY_TIERS` 8 档成为唯一词表；`coverage` / `client_sync` / `freshness` 三处手写清单删除，改注册表派生 | `backend/db/datasets.py`、`services/data_contract.py`、`services/coverage.py`、`services/client_sync.py`、`services/data_lineage.py` |
| **B1 院校主数据** | `university_identities` 加 `data_source` / `source_year`，2893 行全部带来源与口径年 | `db/models.py`、`db/seeds/identity.py`、`migrations/m013_governance_columns.py` |
| **B2 一分一段** | 存量 17649 行 `third_party_text` 改写为 `third_party_transcribed`，写 `data_changes` 留痕；落库新值统一过 `canonical_source()` | `migrations/m014_normalize_source_tier.py`、`services/rank_store.py`、`services/equiv_score.py`、11 个省适配器 + 19 个 JSON |
| **B3 省控线与校线** | 补 2022–2025 官方省控线（基线 280→715 行）；`admission_baselines` 覆盖达 155/155 | `db/seeds/core.py::sync_control_lines_history` |
| **B4 专业与就业** | `majors` 加 `data_source`（198 official / 14 estimated）、`observed_at` / `ingested_at`；专业目录播种写来源 | `db/seeds/content.py`、`migrations/m013` |
| **B5 公考 / 军校 / 志愿限制** | 新增 `volunteer_limits` 表（30 行，恒 `third_party_transcribed`）；军校分数在注册表里显式标 `freshness=exempt` 并写明原因 | `db/models.py::VolunteerLimit`、`db/seeds/content.py::sync_volunteer_limits` |

### 8.2 新库实测（`/tmp/xf_b0.db`，34 表）

| 板块 | 实测 |
|---|---|
| `admission_baselines` | 715 行：2022=96 / 2023=96 / 2024=82 / 2025=161 / 2026=280；official 618 / estimated 97 |
| `rank_segments` | official 83843 + third_party_transcribed 17649，**unknown = 0** |
| `university_identities` | 2893 行：static_official_moe 2869 + official 24，`source_year` 全部 2024 |
| `universities` | 2868 行，来源全 `static_official_moe` |
| `majors` | 212 行：official 198 / estimated 14 |
| `volunteer_limits` | 30 行 |
| 覆盖 | `admission_baselines` 155/155 槽（100%），历史年份不再有缺口 |

### 8.3 门禁

| 文件 | 条数 | 守什么 |
|---|---|---|
| `tests/test_dataset_registry.py` | 21 | 数据表必须注册；注册声明与模型一致（字段名/表名）；档位来自契约；AST 扫服务层禁止第二张档位表；派生清单非硬编码 |
| `tests/test_data_governance.py` | 11 | 院校/身份来源与口径年非空；2893−2868 差集可解释；无 `third_party_text`；rank unknown=0；基线 5 年齐全（每年 ≥60 行）；专业可核验或待核；志愿限制永不 official；军校豁免带原因 |
| `frontend/tests/data-contract.test.mjs` | 39 | demo 档位与 `DISPLAY_TIERS` 同序同值；demo 板块清单与 `SPECS` 同序同值；demo 档位占比板块与 `breakdown_keys()` 同序同值 |

三条前端断言均做过负向变异（改档位名 / 删板块 / 给无来源板块硬塞 `source_field`），确认会红后再恢复。

### 8.4 未做（明确留白）

- 校线 `school_lines` 只有 2025 年数据，2026 待采集（**不臆造**）；
- `observed_at` 允许为 `NULL`：官方发布日期未记录时保持空，不拿 `ingested_at` 顶替；
- 版本状态机仍只有 `admission_baselines` 一个板块接入（`versioned_keys()` 只 1 个），其余板块按「导入即生效 + `data_changes` 留痕」运行。

