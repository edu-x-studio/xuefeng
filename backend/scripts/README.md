# backend/scripts 清单与存废口径

> 依据 G11-B7。**先查表再动手**：本目录 35 个文件里只有 7 个由 CI 自动执行，其余是
> 「被代码调用」「人工运维」和「一次性历史脚本」三类。一次性脚本**保留不删**（产物已入库，
> 但需要追溯口径或重建数据时是唯一线索），**但不要在新流程里引用它们**。

## A. 流水线脚本（CI 自动执行，改坏会立刻红）

| 脚本 | 用途 | 谁在跑 |
|---|---|---|
| `manage_data.py` | 数据版本管理：`status / new-year / validate / publish / rollback / pending / changes / patch` | `.github/workflows/ci.yml`、`data-annual.yml` |
| `audit_data.py` | 数据完整度 × 时效性审计摘要 | `ci.yml`（每次推送） |
| `clean_test_tmp.py` | 清理测试产物（`.bk_tmp` / `__pycache__`） | `ci.yml` 后置（`if: always()`） |
| `dump_schema.py` | 生成 `tests/snapshots/schema.json` | `tests/test_schema_parity.py` 强制（schema 三步的最后一步） |
| `typecheck.sh` | mypy 严格检查，按 `mypy-baseline.txt` 递减豁免 | `ci.yml`、本地 `make check` |
| `freeze_deps.sh` | 冻结 `requirements.lock` | 改依赖时人工执行，产物由 CI/镜像共用 |
| `backup_db.py` | SQLite 备份（`--keep` 保留份数） | `services/backup.py` 内部复用（后台「备份恢复」同一条路径） |

## B. 被服务/测试直接调用的数据工具

这些脚本被 `services/*` 或 `tests/*` 以文件名/模块名引用，**改名会连锁红**。

| 脚本 | 调用方 |
|---|---|
| `ingest_gaokao_advisor.py` | `services/data_sync.py`（外部源管道）、`tests/test_admin.py`、README |
| `build_universities_national.py` | `services/data_sync.py`、README、`docs/data-management.md` |
| `import_school_lines.py` | `services/school_lines.py`、README、`docs/deployment.md` |
| `import_crawler_school_lines.py` | `services/school_lines.py`、`services/data_quality.py`、`tests/test_p6_demotion.py` |
| `import_official_table.py` | `import_civil_positions.py`、`docs/data-acquisition.md` |
| `import_control_lines.py` | `tests/test_control_lines.py` |
| `import_rank_tables.py` / `scrape_rank_tables.py` | `services/rank_tables.py`、`tests/test_rank_tables.py` |
| `import_province_batch.py` | `services/province_admission_pdf.py`、`tests/test_province_admission_batch.py` |
| `import_civil_positions.py` | `services/civil_service.py`、`tests/test_civil_official.py` |
| `export_manual_template.py` | `rank_sync/manual_import.py` |
| `calibrate_evidence_gate.py` | `services/verify.py`、`docs/domain-glossary.md` |
| `verify_baseline_calibration.py` | `ingest_gaokao_advisor.py` |
| `build_unified_universities.py` | `collect_website_fields.py` |
| `expand_majors.py` | `docs/roadmap-S5-2026-10-20.md`（S5 追溯） |

## C. 人工运维工具（无自动引用，但出事时必须能找到）

| 脚本 | 什么时候用 |
|---|---|
| `reset_admin_password.py` | **忘记后台密码 / 唯一管理员登不进**时的本地应急入口：不走 HTTP，直接改库（顺带清 `failed_attempts` 与 `locked_until`）。注意语义差异——本脚本置 `must_change_password=False`（视为维护者本人操作），而后台「账号审计 → 重置密码」置 `True` 并强制下次改密；老令牌因密码戳变化自动失效。能进后台时优先用页面。 |
| `seed_db.py` | 命令行播种/重灌，等价于后台「数据同步」（`--force` 忽略签名，`--targets` 选目标） |
| `refresh_data_date.py` | 维护者确认数据口径确有变更后刷新 `DATA_DATE`，**同时双写** `shared/` 与 `frontend/src/shared/` 两份 `content.json` |
| `export_school_line_seed.py` | 导出投档线种子文件（S6 离线种子落库的前置产物） |

## D. 一次性历史脚本（产物已固化，正常不再运行）

保留用于追溯与重建；**新流程不要依赖**。

| 脚本 | 一次性动作 | 产物 |
|---|---|---|
| `build_control_lines.py` | 转录 2022–2026 阳光高考省控线 | `data/admission_control_lines_2022_2026.json` |
| `build_major_catalog.py` | 构建专业口径主数据（212 专业 → 标准/大类/合并三型） | `data/major_catalog.json` |
| `build_school_graph.py` | 生成院校图谱静态数据 | `shared/school_graph.json` |
| `build_volunteer_limits_official.py` | 志愿数上限挂考试院官方入口 | `data/volunteer_limits_official.json` |
| `archive_employment_reports.py` | 就业报告原件 sha256 留档 | `data/employment_reports.json` 回写 + 存证库 |
| `discover_employment_reports.py` | 就业报告候选 URL 发现（只发现不转录） | 候选清单（人工核验） |
| `collect_website_fields.py` | 院校官网核心字段采集 | `data/university_websites.json` |
| `upgrade_military_registry_v3.py` | 军校注册表 v2 → v3（证据化） | `data/military_registry.json` |
| `upgrade_views_governance.py` | 专业观点补治理字段 + 去人格化 | `data/views_*.json` |

## 存废判据（给后续维护者）

1. **在 A 表里** → 改之前先想 CI 会不会红；改完本地跑 `make check`。
2. **在 B 表里** → 先改调用方，再改脚本；或保留入口文件、把逻辑搬进 `services/`。
3. **在 C 表里** → 别忘了它们存在。运维手册/告警文案里提到「怎么恢复」时应指向这里。
4. **在 D 表里** → 允许不再运行；但**不要删除**，也不要让新代码 import 它们。

判据本身不设门禁测试：脚本的「活/死」会随时间变化，硬编码清单只会变成新的假守护。
真正的护栏是 `tests/test_runtime_deps.py`（运行时依赖）与 CI 上四道 gate。
