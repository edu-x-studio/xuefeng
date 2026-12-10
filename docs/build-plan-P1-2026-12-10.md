# P1 施工图：口径与完整性（2026-12-10）

> 上游依据：`docs/data-lifecycle-plan-2026-12-09.md`（15 个板块六段式清单）。
> 本文只解决一件事：**把「口径」和「完整性」从口头约定变成可执行工单 + 可失败的门禁**。
>
> 读法：先看 §1 施工纪律（不按这个节奏做，后面全是返工），再看 §3 工单，
> 每单都能独立交付、独立提交、独立验收。§5 是本轮明确不碰的边界。

---

## 0. 一句话结论

上一轮（P0）修的是「能不能切库」。这一轮（P1）修的是「切完库之后，页面说的数字是不是真的」。

P1 有一个必须先做的地基工单（W1）：**当前覆盖矩阵读的是磁盘 JSON，不是数据库**。
容器化部署或换库之后，`data/rank_tables/` 目录不存在，页面会显示「一分一段覆盖率 0%」，
而库里明明有 101492 行——这是会直接误导决策的错误，优先于其它所有口径问题。

---

## 1. 施工纪律（每单强制，缺一项不算完成）

1. **门禁先红**：先写测试，跑出红色，再写实现。
2. **实现转绿**：只改到门禁变绿，不顺手重构无关代码。
3. **负向变异**：把实现改回错误写法（或删掉关键分支），确认测试**真的变红**；
   只判「源码里出现某关键词」的断言一律视为假守护，必须改判赋值/分支语句。
4. **一单一提交**：提交信息写「现象 → 根因 → 改法 → 验收数字」。
5. **不推送**：本地提交后等明确批准。
6. **文档同步**：改口径必须同步 `docs/data-management.md`；改切库/播种必须同步
   `docs/deployment.md` 与 `docs/operations-manual-2026-12-10.md`。

**完成定义（DoD）**：门禁绿 + 负向变异确认 + 真实 PostgreSQL 上走一遍相关接口 +
`ruff` / `mypy` / 全量 pytest 绿 + 文档已同步。

---

## 2. 现状基线（2026-12-10 实测，作为回归对照）

| 事实 | 数值 | 取数方式 |
| --- | --- | --- |
| 表数量 | 33 | `Base.metadata.sorted_tables` |
| 院校身份 | 2893（名单 2868 / 行标记 2869） | `university_identities` |
| 精英口径 | `elite_official=112` / `elite=115` | `identity-counts` |
| 录取基线 | 280（官方 183 + 跨年沿用 22） | `admission_baselines` |
| 院校投档线 | **14019，仅 2025 年，30 省（缺西藏），全部 `estimated_real`** | 种子文件实测 |
| 一分一段 | 101492 行，93 个「年×省」，2022–2026 | `rank_segments` 聚合 |
| 一分一段磁盘文件 | 93 个省级 JSON（2022:12 / 2023:20 / 2024:19 / 2025:24 / 2026:18） | `data/rank_tables/` |
| 公考 | 17 行（summary 4 / major 10 / position 3） | `civil_service_stats` |
| 就业 | 路径 255 / 报告 37（官方 23） | `employment_paths` / `employment_reports` |
| 切库耗时 | 17 秒（原 110 秒） | PG16 全新建库实测 |

两条**必须写进验收**的不对称事实：

- **校线只有 2025 年**：2026 年校线为 0 行。任何「按年对比」的页面必须显示「2026 待采集」，
  不能把 2025 当 2026 用（`year` 与 `source_year` 分开，见铁律第 2 条）。
- **默认库 `backend/data/xuefeng.db` 的 `school_lines` 是 0 行**：本版首次启动会自动补播
  （`seed_sig:school_lines` 不存在 → 触发），约 5 秒。这是升级动作，不是缺陷。

---

## 3. 工单

### W1 · 覆盖矩阵以数据库为唯一真源

**为什么现在做（证据）**

- `rank_sync._covered()`（`rank_sync/__init__.py:77-97`）遍历 `data/rank_tables/<年>/<省>.json`
  判定覆盖；
- `data_lineage.coverage()`（`services/data_lineage.py:171-198`）直接采信它；
- `rank_sync.status()`（同文件 175-200）把上次同步结果写进 `data/rank_tables/_sync_status.json`。

后果：库里有 101492 行、页面报 0%；换库/容器化后该目录不存在，覆盖矩阵**整体归零**；
反之文件在但没落库时，页面又谎报「已覆盖」。两种错都出现，只是方向相反。

**改法**

新增 `services/coverage.py`，作为覆盖事实的**唯一出口**（对齐 `university_stats` 的角色）：

```python
DATASETS = ("rank_segments", "school_lines", "admission_baselines")

def rank_coverage() -> dict[tuple[int, str], int]        # {(year, province): rows}
def school_line_coverage() -> dict[tuple[int, str], dict]  # 追加 schools/subjects
def baseline_coverage() -> dict[tuple, dict]             # (year, province, subject, batch)
def matrix(dataset: str) -> list[dict]                # 统一单元格 schema
def summary() -> dict                                 # 各板块覆盖槽位/百分比
```

全部用 SQL 聚合，**不把整表读进内存**：

```sql
SELECT year, province, COUNT(*) FROM rank_segments GROUP BY year, province;
SELECT year, province, COUNT(*), COUNT(DISTINCT university) FROM school_lines GROUP BY year, province;
```

统一单元格 schema（三个板块共用，前端一套渲染）：

```json
{
  "dataset": "school_lines",
  "year": 2025,
  "province": "河南",
  "rows": 811,
  "subjects": {"物理类": 400, "历史类": 300, "综合": 111},
  "official_rows": 0,
  "official_pct": 0.0,
  "status": "covered",
  "gap_reason": "",
  "source_url": "",
  "source_is_official": null
}
```

`gap_reason` 保留现有六档（`official_not_published` / `image_only_no_ocr` /
`site_unreachable` / `blocked` / `third_party_unavailable` / `source_not_published`），
但判定输入改为 **DB 事实 + 适配器注册表事实**，不再依赖磁盘文件。

磁盘文件降级为辅助字段 `collected_on_disk`（只用于区分「没采集」和「采了没落库」），
放在 `/api/admin/data-coverage/debug`，不进公开接口。

**出口改造**

`GET /api/data-coverage` 新增 `datasets.{rank_segments,school_lines,admission_baselines}`，
保留旧的 `matrix`（一分一段 + 省控线）一个版本用于前端渐进迁移，响应里加
`"deprecated": ["matrix"]` 提示。`services/data_lineage.coverage()` 改为组合 `coverage.matrix()`。

**门禁 `backend/tests/test_coverage_truth.py`（先红）**

1. 造 3 行 `rank_segments`，把 `data/rank_tables` 指向空目录 → 覆盖率必须仍为真；
2. 清空 `rank_segments` 但磁盘文件存在 → 必须为 false；
3. `slots == len(years) * 31`，且 `covered + missing == slots`（不允许漏格）；
4. 校线单元格必须带 `official_pct`，且 `official_rows <= rows`。

**负向变异**：把 `rank_coverage()` 改回读 `_covered()` → 用例 1 必须红；只判
「文件里有 rank_segments 字样」不算通过。

**验收**：真实 PG 上 `school_lines` 显示「2025 覆盖 30/31 省、2026 覆盖 0」；
一分一段显示 93 个「年×省」，与 `SELECT COUNT(*) FROM (SELECT DISTINCT year, province ...)` 一致。

**实施状态（2026-12-10：已完成）**

- 新增 `services/coverage.py`，三个板块统一 SQL 聚合；`data_lineage.coverage()` 旧 `matrix` 保留并标进 `deprecated`，新增 `datasets`。
- 新增受鉴权 `GET /api/admin/data-coverage/debug`，只有它返回 `collected_on_disk`；公开接口不含磁盘辅助字段。
- 门禁 `tests/test_coverage_truth.py` 6 条 + 旧覆盖回归 6 条全绿；负向变异把 `rank_coverage()` 改回 `_covered()` 后，「库有行、磁盘为空」用例确实变红，恢复后转绿。
- 真实 PG16 验收：一分一段 `93/155` 槽、`101492` 行；校线 `2025=30/31`、`2026=0`、`14019` 行；基线 `31/155` 槽、`280` 行（官方 `183`）。

---

### W2 · 四档来源占比（每板块可见）

**现状**：`SL.source_counts()` 把整表拉进 Python 计数（`services/school_lines.py:829-858`），
只有校线一个板块有；基线、一分一段、公考没有统一出口；四档命名在各处不完全一致
（`data_contract.normalize()` 负责归一，但统计侧没跟）。

**改法**

- `services/coverage.py: source_breakdown(dataset)` 用 `GROUP BY data_source` 聚合，
  输出固定四档 + `unknown`：
  `{official, estimated_real, third_party_transcribed, estimated, unknown}`；
- 占比按**行数**算（不是按省份），空表返回 `0` 且 `pct` 全 0，不抛除零；
- `unknown` 必须单独暴露：出现第五种取值说明有写入点绕过了契约，这是信号不是噪声；
- `/api/data-lineage` 的 `school_lines` 段增加 `breakdown`，其它板块新增 `breakdowns` 字段。

**门禁**：`test_coverage_truth.py::test_source_breakdown_tiers`
—（a）四档 + unknown 之和等于总行数；（b）DB 写入一个非法档位（如 `"manual"`）时，
`unknown` 计数 +1 且接口不 500；（c）占比之和 100 ± 0.1。

**负向变异**：把 `unknown` 折叠进 `estimated` → 用例 (b) 必须红。

**验收**：校线 `official_pct = 0.0`（当前全 `estimated_real`）；一分一段按官方/第三方分档；
页面「数据溯源」页四档占比与 SQL 一致。

**实施状态（2026-12-10：已完成）**

- `coverage.source_breakdown(dataset)` 用 `GROUP BY data_source` 聚合，固定 `official / estimated_real / third_party_transcribed / estimated / unknown` 五键，未知取值单独进 `unknown_values`；空表返回 0 不除零。
- `SL.source_counts()` 不再把整表拉进 Python，改走聚合；`/api/data-lineage` 的 `school_lines.breakdown` 与顶层 `breakdowns` 同时提供三板块分布。
- 抽屉「来源分布」改为按固定档位渲染行数 + 占比，即使官方 0 行也显示；演示数据同步同结构。
- 门禁：后端 3 条（四档守恒 / 未知档不 500 / lineage 字段齐全）+ 前端契约 6 条；负向变异把 `unknown` 折进 `estimated` 后确实变红。

---

### W3 · 校线导入冲突预检（不再静默覆盖）

**现状**：唯一键 `uq_school_line_key` 是
`(year, province, subject, university, group_code)`，**不含 `batch`**（`db/models.py:77-81`）；
导入 upsert 按同一组键匹配（`services/school_lines.py` `_upsert` 的 `_work`），
官方 PDF 里同一个专业组若分属不同批次，会互相覆盖且不留痕；
同一批内出现同键重复时没有去重，会直接撞唯一约束（请求 500），而不是给出可读的冲突清单。

**改法**

现状已有 `import_official(rows, dry_run=True)`（`services/school_lines.py:1632`）给出
「可落库 / 拒收」明细，缺的是「同键不同批次」这一类。做法是在同一处补预检，不另起链路：

- 新增 `SL.precheck_conflicts(records) -> dict`：按键分组，组内 `batch` 不一致即冲突；
  返回 `{conflicts: [{key, batches: [], rows: [], sources: []}], summary: {total, conflicted}}`；
- `import_official` 与 `import_pdf_table` 的 dry-run 报告合并该结果（字段名 `conflicts`），
  正式导入时按 `services/options.py::BATCH_PRIORITY` 决定保留哪条，
  被覆盖的那条写 `data_changes`（保留旧值）；
- 冲突数超过阈值（默认 50，配置在 options）→ 拒绝导入并返回清单，要求人工确认。

**门禁 `backend/tests/test_school_line_conflicts.py`**

1. 同键双 batch 的 2 条记录 → 预检返回 1 条冲突，`batches` 两个值都在；
2. `dry_run` 不得写库（前后行数不变）；
3. 正式导入冲突时 `data_changes` 至少 1 条，`old_value`/`new_value` 都能读回。

**负向变异**：删掉冲突检测分支 → 用例 1 必须红（原来会返回 `conflicts=[]` 且静默覆盖）。

**验收**：14019 行种子重播 → 冲突 0（实测无重复键，见 §2）；
补充：这份种子 `group_code` 无空值、`batch` 有 8 种取值，是天然的回归样本。

**实施状态（2026-12-10：已完成）**

- `SL.precheck_conflicts(records)` 按唯一键分组，返回 `conflicts`（同键跨批次）、`duplicates`（同键同批重复）与 `summary`；`import_official` / `import_pdf_table` 的 dry-run 报告直接带这些字段。
- 正式导入按 `services/options.py::BATCH_PRIORITY` 每键保留一条，被丢弃行写 `data_changes`（`old_value` 含被丢批次与分数，`new_value` 含保留值），同时解决同批重复导致的唯一约束 500。
- 冲突键超过 `SCHOOL_LINE_CONFLICT_LIMIT`（默认 50）整份拒绝并返回清单。
- 门禁 `tests/test_school_line_conflicts.py` 4 条；负向变异关掉冲突分支后，预检立刻报 0 冲突并变红。

---

### W4 · 公考「报录比」口径：算得出，但要标清是估算

**现状**：`positions` 行播种时 `ratio` 硬编码 0（`db/seeds/scores.py` 的 position 分支），
但数据里 `applicants=6470 / recruits=1` 是真实存在的（国考最热岗），
服务 `_row()` 原样输出 `ratio: 0`（`services/civil_service.py:39`）→ 页面只能不显示，信息白白丢掉。

**改法（不改数据库语义）**

- DB 的 `ratio` 列语义收紧为「**官方公布**的报录比」，逐岗仍存 0；
- 服务层对 `scope == "position"` 且 `applicants > 0 and recruits > 0` 的行，输出
  `ratio_derived = round(applicants / recruits)`，并用现成的
  `DC.mark_field_derived(out, ["ratio_derived"], note="按报名结束前一小时口径估算，非官方报录比")`；
- 前端只在 `ratio_derived` 存在时显示「竞争比（估算）」，文案不得写「报录比」；
- `summary` 的官方 `ratio` 原样保留（那是国家公务员局公布数字）。

**门禁**：`frontend/tests/data-contract.test.mjs` 增断言（判字段读取，不判关键词）+
后端 `test_civil_service.py` 增一例：ratio=0 且 applicants>0 时必须出现 `ratio_derived`，
且 `derived_fields` 里含该字段。

**负向变异**：删掉 `mark_field_derived` 调用 → 前端「必须标注估算」断言红。

**验收**：`/api/civil-service/ranking?scope=position` 3 行都带 `ratio_derived`，
页面显示「6470:1（估算）」，不再出现裸「报录比」。

**实施状态（2026-12-10：已完成）**

- `_row()` 对 `scope=position` 且 `applicants>0 && recruits>0` 输出 `ratio_derived`，与 `ease` 一起进 `_derived_fields`，备注明确「非官方报录比」；官方 `ratio` 原样保留。
- 考公「易考排行」新增「专业大类 / 热门岗位」切换；只有 `ratio_derived` 存在时显示「竞争比（估算）6470:1」，总览官方数字仍称「报录比」。
- 门禁：后端 1 条 + 前端 4 条；负向变异删掉派生标记后，`_derived_fields` 断言立即红。

---

### W5 · 口径同源 + 新鲜度门禁

**现状**：2868 / 2893 / 112 / 115 四个数字散落在 `university_stats`、管理端 `data.py`、
前端文案里；`source_year` 过期没有任何拦截（2025 校线在 2027 年还能当现役数据用）。

**改法**

- `tests/test_metric_single_source.py`：扫描 `services/`、`routers/`、`frontend/src/`，
  除白名单（`services/university_stats.py`、`services/options.py`）外，
  出现 `2868` / `2893` / `112` / `115` 作为**字面量赋值或比较**即失败；
- `tests/test_freshness.py`：对每个板块取 `MAX(source_year)`，
  断言 `>= 当前年 - 1`；军校分数表（设计性留空）、`control_lines`（历史年份表）走显式豁免清单，
  豁免必须写原因字符串。

**负向变异**：在任一路由写 `if n == 2868` → 门禁红；把校线 `source_year` 改成 2023 → 新鲜度红。

**验收**：`python -m pytest tests/test_metric_single_source.py tests/test_freshness.py -q` 绿，
且两条门禁在故意改坏时都红过。

**实施状态（2026-12-10：已完成）**

- `tests/test_metric_single_source.py`：AST 扫 `services/` / `routers/`，2868/2893 任何数值常量即失败；112/115 仅在 elite/985/211/身份语境下拦截；前端扫 `.ts`/`.vue`，白名单仅 `university_stats.py` / `options.py` / `constants/stats.ts`，并带扫描器自检（注释与志愿数不误伤）。
- `tests/test_freshness.py`：动态发现所有带 `source_year` 的模型，必须进 4 个受管板块或带原因的豁免表；每个板块 `MAX(source_year) >= 当前年 - 1`。
- 负向变异：公开路由写死 `== 2868` → 口径门禁红；测试库把录取基线 `source_year` 全改 2023 → 新鲜度红（用例输出 `2023 < 2025`）。两处均已恢复。

---

## 4. 顺序与依赖

| 顺序 | 工单 | 依赖 | 说明 |
| --- | --- | --- | --- |
| 1 | W1 覆盖真源化 | 无 | 地基；W2 复用它的聚合层，W5 复用它的槽位定义 |
| 2 | W2 四档占比 | W1 | 同一模块，一次提交内可合并验收 |
| 3 | W3 导入冲突预检 | 无 | 与 W1/W2 并行安全；只动导入链路 |
| 4 | W4 公考 ratio | 无 | 独立，前后端各一处，适合穿插做 |
| 5 | W5 口径/新鲜度门禁 | W1（槽位口径） | 最后做，避免前四单反复触红 |

**升级动作（必须在 W1 上线后立刻做一次）**：对现有库强制重播一次，让 `school_lines`
从 0 行变 14019 行（删 `settings.seed_sig:school_lines` 或直接重启，见操作手册 §4）。

---

## 5. 本轮不碰（边界）

1. **演示模式与博雅夜主题**：仍等方案确认，不在 P1。
2. **定时调度 / 备份多方言**：属 P2；`rank_sync` 状态入库（`_sync_status.json` → `sync_jobs`）
   一并放 P2，因为调度器要先有「上次跑到哪」的可靠记录。
3. **军校分数表填充**：官方逐校表多为图片/PDF，未转录不臆造；保持「待核」+ 官网入口。
4. **移动端布局**：P3。
5. **迁移重写**：本轮只可能加一条 `m012`（若 W3 决定把 `batch` 并入唯一键），先不做，
   等 W3 的冲突报告出来用数据说话。

---

## 6. 风险登记

| 风险 | 触发条件 | 处置 |
| --- | --- | --- |
| W1 口径变化导致前端空白 | 旧 `matrix` 字段被删 | 保留一个版本 + `deprecated` 标记，前端按 `datasets` 优先读 |
| W3 冲突阈值误伤正常导入 | 官方 PDF 本身批次多 | 阈值可配置；dry-run 先看清单再决定 |
| W5 门禁误报 | 教学文案里出现 2868 | 白名单按文件粒度，不按行；文案走 `university_stats` 取数 |
| 覆盖矩阵聚合慢 | 无索引扫描大表 | `rank_segments` 依赖 `(year, province)` 索引；必要时加覆盖索引 |
