# 数据来源与置信度（Data Sources & Confidence）

本目录下的录取数据由多层叠加而成，下表逐省说明来源与置信度。

## 数据层级

| 文件 | 覆盖范围 | 性质 | 置信度 |
| --- | --- | --- | --- |
| `admission_official_2024.json` | **11 省**（河南/四川/山东/广东/江苏/河北/安徽/湖南/湖北/福建/重庆）的 **批次线**（普通一本/普通二本/专科）+ **6 省学校层级**（985/211 入门投档位次） | 2024 各省教育考试院 **官方省控线 + 官方一分一段表对应位次**；985/211 为各省发布的 **最低投档线及位次** | ✅ 高（官方口径） |
| `admission_real_baseline.json` | 全国 31 省全部批次（含 985/211 层级） | 由 `scripts/ingest_gaokao_advisor.py` 生成：批次档阈值锚定官方省控线（M13），(分数,位次) 配对由同年真实一分段表反查（M14）；985/211 层次保留模型位次门槛；无一分段表省份回退模型推算 | ✅ 高（官方锚定）/ ⚠️ 中（模型层次与兜底省） |
| `admission_sample.json` | 演示用 | 参数化样例 | ❌ 仅演示 |

**优先级**：官方覆盖层（批次线 11 省 + 985/211 入门位次 6 省）> 估算基线（985/211 其余省、其余 20 省）。

## 各批次置信度

- **普通一本 / 普通二本 / 专科（11 省）**：官方省控线分数 + 官方一分一段表位次，**高置信**。
  - 未合并批次省（河南/四川）：一本=本科一批线，二本=本科二批线，专科=专科批线。
  - 合并本科批的新高考省（广东/江苏/河北/安徽/湖南/湖北/福建/重庆）：**普通一本 ← 特殊类型招生控制线（特招线，≈原一本线）**，**普通二本 ← 本科批线**，专科=专科批线（口径统一，跨省可比）。
  - 综合改革省（山东）：普通一本 ← 普通类一段线，专科 ← 二段线。
- **985 / 211（6 省官方，其余 25 省估算）**：6 省（河南/广东/四川/山东/河北/江苏）的 985/211 入门投档位次取自各省发布的 **2024 最低投档线及位次**（普通类本科批），**高置信**，接口标注 `official`。其余 25 省（含新覆盖的安徽/湖南/湖北/福建/重庆）仍用 gaokao-advisor 院校层次参数推算，**中置信**，标注 `estimated`。
  - 阈值含义：该省该科类「普通类本科批」最低投档位次（不含预科班/边防军人子女/医护/艺术/定向/单列等特殊类型；中外合作、较高收费等面向所有考生、仅费用不同的路径保留）。普通类裸分门槛高于此值。
  - 985/211 入门位次（部分代表，含难度系数前）：
    - 河南 物理：985 575/44463（中国农业大学中外合作）、211 509/133259（西藏大学）
    - 广东 物理：985 589/29731（西北农林科技大学）、211 529/100604（西藏大学）
    - 四川 理科：985 576/44683（山东大学）、211 505/128623（成都中医药大学中外合作）
    - 山东 综合：985 578/40066（中国农业大学）、211 522/128405（宁夏大学）
    - 河北 物理：985 568/38490（西北农林科技大学）、211 514/101439（东北农业大学）
    - 江苏 物理：985 606/26287（西北农林科技大学）、211 551/79873（西藏大学）
  - 同层次内各校正取线差异较大（顶尖 985 与末位 985 可差数万分），本值为「入门底线」，具体以各校招生网/考试院为准。
- **艺术类 / 体育类**：官方仅公布文化控制线（见各省略），未纳入专业级推算；当前复用普通类批次线并标注 `estimated`。

## 逐省官方来源（2024）

| 省 | 科类 | 普通一本(score→rank) | 普通二本(score→rank) | 专科(score→rank) | 来源 |
| --- | --- | --- | --- | --- | --- |
| 河南 | 物理类 | 511→130195（本科一批） | 396→329573（本科二批） | 185→559544 | haeea.cn |
| 河南 | 历史类 | 521→25688 | 428→97632 | 185→349859 | 同上 |
| 四川 | 物理类 | 539→83354（本科一批） | 459→194087（本科二批） | 150→301825 | sceea.cn |
| 四川 | 历史类 | 529→20373 | 457→76813 | 150→201953 | 同上 |
| 广东 | 物理类 | 532→96443（特招线） | 442→253809（本科批） | 200→448804 | eea.gd.gov.cn |
| 广东 | 历史类 | 539→19042 | 428→96266 | 200→266436 | 同上 |
| 江苏 | 物理类 | 516→124308（特招线） | 462→187958（本科批） | 220→245739 | jseea.cn / zgjssw.gov.cn |
| 江苏 | 历史类 | 530→26805 | 478→50966 | 220→92399 | 同上 |
| 河北 | 物理类 | 484→148325（特招线） | 448→207066（本科批） | 200→382902 | hebeea.com.cn / sjz.gov.cn |
| 河北 | 历史类 | 506→34400 | 449→65868 | 200→236792 | 同上 |
| 安徽 | 物理类 | 514→107457（特招线） | 465→176157（本科批） | 200→313412 | ahzsks.cn / hefei.gov.cn |
| 安徽 | 历史类 | 512→25035 | 462→45528 | 200→135237 | 同上 |
| 湖南 | 物理类 | 481→111886（特招线） | 422→190233（本科批） | 200→311827 | hneeb.cn / hunan.gov.cn |
| 湖南 | 历史类 | 496→26522 | 438→55658 | 200→146629 | 同上 |
| 湖北 | 物理类 | 525→68678（特招线） | 437→140240（本科批） | 200→244295 | hbea.edu.cn / jyt.hubei.gov.cn |
| 湖北 | 历史类 | 530→13882 | 432→45225 | 200→123201 | 同上 |
| 福建 | 物理类 | 538→48419（特招线） | 449→111573（本科批） | 220→180382 | eeafj.cn |
| 福建 | 历史类 | 519→9401 | 431→26745 | 220→56844 | 同上 |
| 山东 | 综合 | 444→318935（一段线） | — | 150→666000（二段线） | sdzk.cn |
| 重庆 | 物理类 | 499→61400（特招线） | 427→97452（本科批） | 180→132325 | cqksy.cn |
| 重庆 | 历史类 | 506→13677 | 428→32498 | 180→68070 | 同上 |

> 山东为综合改革（"综合"），一段线=本科资格线、二段线=专科资格线、特控线 521(→131231) 未单独建层。
> 合并本科批的新高考省已统一口径：普通一本取**特殊类型招生控制线**（≈原一本线，用于强基/高校专项等），普通二本取**本科批线**，两档均为官方值，跨省可比。
> 校核修正：江苏专科批位次由原 220→66958（历史）/42620 更正为 220→245739（物理）/92399（历史），与本科批位次保持单调。

## 院校清单来源

| 文件 | 覆盖范围 | 来源 | 置信度 |
| --- | --- | --- | --- |
| `universities_national.json` | 全国普通高校 2868 所（本科 1308 + 专科 1560） | 教育部《全国普通高等学校名单》（截至 2024-06-20）官方 xls | ✅ 高（官方名单） |
| `universities.json` | 985/211 共 112 所（含 39 所 985） | 教育部「211 工程」官方名单 | ✅ 高（官方名单） |

> 军校（国防科技大学、海军/空军军医大学等）不列入教育部「普通高等学校」名单，故 `universities_national.json` 中 985 计 38；
> `universities.json`（985/211 权威清单）计 39 所 985、112 所 211，用于核验页按层次展示。清单不含逐年录取分数。

## 院校投档线：自托管种子与一键落库（S6）

`school_lines`（逐校投档线）原先只能靠 `scripts/import_crawler_school_lines.py` **现拉**上游
公开爬虫仓库 `1837620622/gaokao-admission-crawler`。那是第三方开源项目，**随时可能下架、
改名或被清空**——一旦如此，新机器 clone 本仓库后将无法重建任何校线数据。

S6 由此把数据收归仓库自带：

| 种子 | 来源 | `data_source` | 说明 |
| --- | --- | --- | --- |
| `school_lines_estimated_real.json.gz` | 由 `scripts/export_school_line_seed.py` 从已入库数据导出的**快照**（掌上高考 2025 真实抓取，14020 行 / 30 省） | `estimated_real` | 仓库自持副本，随仓库提交；上游下架也能重建 |
| `admission_official_2024.json` 的 `school_tier_lines` | 各省考试院公布的 985/211 入门投档（普通类本科批），6 省 / 2 科类 | `official` | 真实官方口径，落库时 `group_code` 用层次（985/211）占位 |
| `backend/data/official/*.json\|csv` | **运营投喂**的省考试院逐校投档原表（S7-A） | `official` | 目录随仓库提交但**不预置数据**；缺来源链接的行一律拒收 |

**一键落库**：管理端「院校投档线 → 一键落库」点一次即可，底层是
`POST /api/admin/school-lines/import-seed`（`dry_run=true` 先看可落库行数）。
两者都按 (年, 省, 科类, 院校, 专业组/层次) **幂等 upsert**：重复执行只改变化的行，不会重复插入。

- 新环境（无 `*.db`、无网络）：`python scripts/export_school_line_seed.py` 不需要跑，直接一键落库即可重建。
- 刷新流程：重新采集（爬虫导入）→ `export_school_line_seed.py` 导出 → 提交新的种子文件。
- 官方行标 `official` 后，`/api/health` 的 `school_lines.has_official` 由 false 转 true，
  前端「数据权威性」横幅会显示官方覆盖。

### S7-B 种子治理：压缩 + 校验和 + 一致性

- 仓库只提交 **gzip 副本**（14020 行 JSON 明文 7.2 MB → gzip 约 256 KB，缩小约 28 倍）；
  读取时按后缀自动解压，明文路径仅作回退且已 gitignore，不再入库。
- 导出同时写 `data/seed.meta.json`（文件 sha256 / 行数 / 体积 / 生成时间 / 是否压缩）；
  `verify_seed()` 在落库前比对校验和，种子被改动或损坏会直接报错，不会半截落库。
- 管理端「一键落库」状态卡展示体积、校验和前 16 位与**库 / 种子一致性**（不一致提示重新导出）。

### S7-A 官方逐校投档线落地区

`backend/data/official/` 是官方原表的投放目录（含 `README.md` 说明字段与拒收规则，
但**不含任何数据文件**——我们手上没有可核实的省考试院逐校原表，也不允许把抓取数据标成官方）。

- 一键落库会自动扫描该目录；也可经管理端「官方逐校投档线落库」上传 CSV/JSON。
- 强校验：校名匹配教育部名单、省份/年份/分数位次合法，且**每行必须带 `source_url`**，
  否则整行拒收并给出原因（宁可少落，也不乱标）。
- 来源域名不像考试院机构时**不阻断**，只在该行备注留痕并在报告里给 `provenance_warnings` 计数，
  最终判断权留给运营，但疑点留在数据里。
- `/api/health` 的 `school_lines.official_landing` 上报通道是否就绪、待落库与拒收行数。

### S8-A 官方原表解析落库 + 溯源台账

S7-A 只解决了「校验与落库」，S8-A 补齐**投喂闭环**：省考试院公布的投档情况表列名各省不同
（如广东「投档最低分 / 投档最低排位」），人工整理成专用 JSON 既慢又易错。

- `school_lines.parse_official_table()` 直接吃 **CSV / XLSX / JSON**，按 `HEADER_ALIASES`
  识别表头（已扩充「投档最低分」「投档最低排位」「院校专业组代码」等考试院常见写法），
  年份 / 省份 / 科类 / 批次 / 来源链接可由命令行或表单统一指定，无需逐行填。
- CLI：`scripts/import_official_table.py <表> --province 广东 --year 2024 --subject 物理类
  --source-url <考试院原表地址> [--dry-run | --commit] [--copy-to-landing]`。
  管理端「官方逐校投档线落库」上传走同一条链路。
- **溯源台账**：落库成功即往 `backend/data/official/sources.json` 写一条记录
  （文件名 / sha256 / 省 / 年 / 科类 / 来源链接 / 落库行数 / 拒收行数 / 操作人 / 时间），
  按文件名去重。管理端「官方溯源台账」表格可点开原表链接；`/api/health` 的
  `school_lines.official_sources` 上报文件数与覆盖省份。
  目的只有一个：**每行 `official` 数据都能追到「哪个文件、哪条链接」**。

### S8-B 证据门槛校准（按真实分布分层）

S7-C 的「≥10 条校线 / ≥5 所院校」是经验值。S8-B 用
`scripts/calibrate_evidence_gate.py` 把真实分布摆出来再定档：

| 档 | 条件 | 行为 |
| --- | --- | --- |
| `none` | < 3 条 或 < 2 所 | 样本近乎为零，**不下判断** |
| `thin` | 未达 full | 单侧降级为 `unverified`，但给出**方向性事实**（最易触及的院校 / 「没有可及 ≠ 都够不到」） |
| `full` | ≥ 10 条 且 ≥ 5 所 | 允许 `supported` / `refuted` |
| `refuted` 附加门槛 | ≥ 20 条 且 ≥ 10 所 | 「够不到任何院校」是**全称否定**，比「够得到某一所」需要更厚的样本 |

实测（14020 行 / 54 个省×科类组合）：校线条数 46–547、覆盖院校 46–96，**全部落在 `full`**
——说明门槛在当前数据下不触发，它只在稀疏导入（如官方试点只落几行）时起作用。
这正是保留它的理由：未来某个省只落了 3 行官方数据，也不能据此断言「你够不到任何院校」。
`/api/health` 的 `school_lines.evidence_gate` 上报各档命中数与阈值。

## 运行时落库说明

服务启动时由 `backend/db/seed.py` 将上述 JSON **幂等播种**到 SQLite（默认 `backend/data/xuefeng.db`，已 gitignore）：

| 表 | 来源文件 | 说明 |
| --- | --- | --- |
| `universities` | `universities_national.json` | 2868 所，含省/市/层次/性质/主管部门/标识码/985·211·双一流 |
| `elite_universities` | `universities.json` | 112 所权威清单（含军校与拆分校区），用于核验页按层次展示 |
| `admission_baselines` | `admission_real_baseline.json` + `admission_official_2024.json` | 每 (省, 科类, 批次) 一行；官方值覆盖估算值，保留 `data_source/line/school/year/source_url` |
| `majors` / `resources` | `shared/content.json` | 专业图谱与开源资源 |

- 播种以源文件 SHA-256 为签名，未变化则跳过；管理端「数据同步」可强制重灌（force）。
- 官方覆盖行在库中 `data_source='official'`（当前 48 行），其余为 `estimated`；接口逐层透出。
- 更换源文件（新增省份官方数据）后，重启服务或点一次同步即可生效，无需手工改库。
- 切换 PostgreSQL：设置 `XUEFENG_DATABASE_URL`，表结构由 SQLAlchemy 自动创建。

## 重要声明

所有数据仅供学习与研究参考，**正式填报请以考生所在省教育考试院公布的官方数据为准**。
官方覆盖层为 2024 年口径；新高考改革省份逐年微调，使用时应关注当年最新省控线。

## 官方数据主来源体系（P0/P1/P2，2026-10-24）

产品对数据的第一要求是**可靠、真实、准确**，因此官方（`official`）必须是主来源。
本节是围绕这个目标的治理设施：

- **P0 年度采集台账**（`services/acquisition.py` + 管理端「采集台账」页）：
  31 省 × 年份 × 数据类（省控线/逐校投档/一分一段）矩阵，登记采集进度
  （`data/acquisition_ledger.json`，gitignore），同时给出**库内实测覆盖**
  （official 行数 / 一分一段落盘 / 省控线批次），防止台账与实际两张皮。
  采集窗口 = 每年 6 月底至 8 月上旬；操作指南见 `docs/data-acquisition.md`。
- **P1 批量投喂**：`scripts/import_official_table.py --landing-dir <目录>` 扫描
  整目录逐文件落库（JSON 自带 meta 优先，CSV 用命令行参数兜底）。
- **P2 准确性体系**（`services/data_quality.py`）：
  1. **位次交叉校验**：official 行 `min_score` 经当年一分一段表反查，与原表
     `min_rank` 偏差超 25% 即在备注留痕（不阻断落库）；
  2. **跨年突变检测**：同校同专业组相邻两年位次变化超 50% 列入复核清单；
  3. **原表留档**：落库成功后原表字节按 sha256 存入 `data/official/archive/`
     （gitignore）——考试院链接失效后仍可复核，真实性不依赖外链存活；
  4. **一键体检**：`GET /api/admin/data-quality` 汇总官方覆盖、溯源台账、
     落地区待办、交叉校验复检、跨年突变、种子一致性。
- **同键官方优先**（`map_for`）：同年同校 official 与 estimated_real 并存时，
  推荐取数以官方口径优先，且 `data_source` 透传真实来源（不再写死 `school_line`）。

---

## 第一波去第三方更新（P0–P2，2026-12-05）

### P0 数据契约统一
- 新增 `services/data_contract.py` 作为可信度口径**单一真源**：五档 tier
  （official / official_transcribed / derived / estimated / demo）。
- 纪律：`estimated_real` 及一切第三方别名**永不** is_fact / 永不标官方；
  `official_transcribed` 须带 `source_url` + `sha256` 才算官方转录。
- 前端 `theme.ts` 的 `credGrade` 与之逐字对齐；`data_lineage` / `data_quality`
  引用统一契约，`health_report.contract_check` 会揪出未归一的野值 data_source。

### P1 考公官方化
| 数据 | 来源 | 口径 |
| --- | --- | --- |
| `civil_service_official.json` summaries | 国家公务员局招录/过审公告（人民网/中青报可核验） | ✅ `official`，带可点链接 |
| `civil_service.json` by_major（按专业大类招录数） | 第三方基于官方职位表二次转录 | ⚠️ `third_party_transcribed`，**永不标官方** |
| `scripts/import_civil_positions.py` | 解析官方职位表 xlsx → 聚合 major 行标 official | 工具就绪；拿到真实官方 xlsx 即可替换第三方大类 |
| 易考度 ease | 项目自算岗位充裕度代理 | 🔧 `derived`，非真实录取概率 |

- **诚实边界**：官方从不发布「按专业大类招录数」汇总，只有总量与逐岗位职位表。
  故大类数字保持第三方转录并明示，绝不臆造为官方。
- **站点变更**：scs.gov.cn 主站 2025-08 下线，招考信息迁至中央组织部（12371.cn），
  专题站 gwy.cpta.com.cn 仍可查；official 链接以权威媒体可核验原文为准。

### P2 志愿数 + 院校名单官方化
- `volunteer_limits_official.json`：30 省志愿数上限，`source_url` 指向**本省考试院官网**
  （依据教育部 2025-12 公布的 31 省考试院网址清单，官方域名），`data_source=official`；
  **已去除 xinshinet.com 第三方来源**。冲/稳/保分布标记为 `derived`（算法建议，非官方规定）。
- 院校名单：`universities_national.json`（2868 所）与 `universities.json`（112 所 / 39 个 985）
  已是教育部官方名单，本次不改数据，新增契约测试锁定数量与来源标注。

### 第二波 P3 投档表官方化
- `province_admission_sources.json`：官方投档表源清单，每条带**可点考试院公告页** + 原表直链，
  只收 `*.gov.cn` 官方源，第三方转录一律不进清单。首条：广东 2024 本科批
  （eea.gd.gov.cn，历史/物理两 PDF，ZIP 打包，GBK 文件名）。
- `scripts/import_province_batch.py`：批量下载 → `services/province_admission_pdf.py` 用 pdfplumber
  解析官方 PDF 表格 → 水印清洗（不臆造，非法行拒收）→ 复用 `school_lines.import_official_table`
  强校验/幂等/溯源/留档。dry-run 先行，逐省隔离，可 `--source` 单省回滚。
- **实测落库**：广东 2024 本科批历史 1545 行 + 物理 3084 行 = **4629 行 official 校线**
  （原 18 行），全部带可点 `source_url`，原件 sha256 留档 `data/official/archive/`。
  军校/未匹配教育部名单的行按诚实边界拒收，不硬塞普通院校池。
- 数据库不随仓库提交；clone 后运行 `python scripts/import_province_batch.py --commit` 重建。

### 第二波 P4 一分一段补全 + 985/211 官方反查
- 河北 2026（eol 并排双科类表，物理 562 + 历史 532 行）、海南 2026（多轨表取全体考生轨
  546 行）真实落库；2026 覆盖 16 → 18 省，总行数 98656 → 101492。
- `services/elite_threshold.py`：985/211 门槛用 P3 官方投档行按院校层次反查（样本 ≥10 才启用），
  广东物理 985 门槛 29731 → 39859（38 所样本）、211 保持 100604（67 所样本），
  标 `official` + 「官方投档表反查」；无官方行的省回退 seed 值，可回滚。
- `equiv_score.py` 已确认优先用官方/第三方文本转录的一致曲线（`official_table`/`third_party_text`），
  不用稀疏省控线锚点外推；本次无需改动。
- **图片页省份**（福建/河南/四川/贵州/云南/天津/甘肃/山西 2026）按纪律不 OCR，显式登记
  KNOWN_GAPS；`source_archive.scan_gaps()` 将其登记为 `pending_manual`，每行挂**考试院官方链接**
  （G0 地基替换第三方镜像）供人工点击处理。浙江 2026 官网仅「二段线上」表（不含录取考生、
  位次系统性偏低），明确不取。

### 第三波 P5 就业质量报告逐校转录
- `employment_reports.json`：**23 所高校 / 37 条**《2024 届毕业生就业质量年度报告》官网原件转录，
  每条带可点 `source_url`（高校信息公开网 / 就业网 / 教育部国家大学生就业服务平台 ncss.cn），
  `data_source=official`。**含真正的「专业 → 行业 / 岗位」逐条数据**（湖北工程学院、华东师大传播学院、
  闽南师大计算机/数学学院等），及全校去向分布佐证。
- 新表 `employment_reports`（`db/models.py`）与通用推导 `employment_paths` 并存：
  `sync_employment` 内 `_sync_employment_reports` 按 (university, major, family) 幂等 upsert，
  无 source_url/evidence 跳过（不编造）。
- `services/employment.py`：`paths()/jobs_of()/majors_of()/families()` 合并官方行（事实层，在前）
  与推导行（派生层，在后），透传 `university/source_url/source_org`；图谱页按 `data_source`
  显示「官方报告」徽章 + 可点来源链接。报告未覆盖的专业继续用通用推导并标 `derived/estimated`。
- 数字照录报告原文、不做二次推算；抽检可点开核验。覆盖率诚实展示，不假装全国覆盖。

### 第三波 P6 派生层升级 + 第三方降级为校验（最终数据血统）
- **第三方默认只校验**：`scripts/import_crawler_school_lines.py` 默认 `--mode=validate-only`，
  只产出校验报告不写库；写库需 `--mode commit --allow-production` 双重显式授权并在报告标注。
  已落库 14023 行 `estimated_real`（掌上高考快照）保留但按 P0 契约永不标官方。
- **派生字段统一走契约**：`data_contract.mark_field_derived()` 给「混合对象里的派生字段」
  打 `_derived_fields` 标记而不降级顶层来源——`verdict.bands`（冲稳保位次倍数）、
  `civil_service.ease`（岗位充裕度代理）、`recommend.tiers/summary`（层次判定/排序）。
- `data_quality.third_party_validation_report()`：第三方快照/基线 14023 行标记为
  `role=validation_only`、`is_fact=False`，只与官方转录交叉校验（7 处告警），不展示为事实。
  `health_report()` 挂 `third_party_validation` + `contract_check`（unknown_sources 为空、合规）。
- **最终 data_source 口径**：五档 `official / official_transcribed / derived / estimated / demo`，
  全端归一无野值；`estimated_real / third_party_* / real / school_line` 一律归 `estimated`，
  前端 `credGrade` 对估算档恒不标官方。事实层（考试院/教育部/高校官网原件 + 官方转录）才显示官方徽章。

### 核心字段落库 F0–F6（官网 / 院校身份 / 公安对齐）
- **官网字段从占位兑现**：`unified_universities.json` 的 `website` 此前源头（`universities_national.json`）全为 null。F2 新建 `data/university_websites.json`，由 `scripts/collect_website_fields.py --commit` 采集：只登记**已从权威来源核实**的官网（教育部函/学校官网/省级考试院/权威招生汇总），取不到标 `pending_manual` 进 `source_archive` 人工队列，附可点官方链接；**不臆造、不填第三方站点**。L1 范围 = 军校22 + 公安36，已核实官网者带 `source_tier=official_transcribed` + sha256（来源 URL 指纹，非正文哈希）+ `verified_at`。
  - 已核实举例：中国人民公安大学 https://www.ppsuc.edu.cn（校官网）、中国人民警察大学 https://www.cppu.edu.cn（官网《智慧校园支撑体系》明示）、中国刑事警察学院 https://www.cipuc.edu.cn、南京警察学院 https://www.njpu.edu.cn（招生严正声明）、江苏警官学院 https://www.jspi.cn、海南警察学院 https://www.hipolice.edu.cn（教育部教发函〔2025〕303号 + 招生简章）、国防科技大学 https://www.nudt.edu.cn（本科招生网）。来源：扬子晚报 2025-06 各公安院校招办汇总 https://www.yzwb.net/news/jiangsu/wuxi/202506/t20250617_223297.html 。
- **公安/司法身份**：`data/police_registry.json`（F1，version 1），公安36 + 司法17，以教育部真实标识码为锚。公安属教育部普通高校名单（与军校 MIL_* 虚拟码根本不同）。更名旧名作 alias 不改教育部底表快照：天津警察学院（4112012723，教发函〔2025〕267号）、内蒙古警察学院（4115012797，教发函〔2025〕25号）、南京警察学院（原南京森林警察学院）、郑州警察学院（原铁道警察学院）。海南警察学院（4146014944）2025 新设、教育部名单底表未收录，以设置函新增。安徽公安职业学院（4134013847）已升格为安徽公安学院（4134014840），旧 code 标 `merged_alias` 不进普通池。公安消防部队高等专科学校 2018 消防改制后不标公安。来源：公安部等六部委《公安类普通高等院校和公安专业目录》https://www.mps.gov.cn/n2253534/n2253535/c5139061/content.html 。
- **主管类别**：`data_contract.SUPERVISOR_CATEGORIES` 规范取值（教育部/其他部委/地方/军校/公安部/司法部/其他），`supervisor_category()` 由 belong 文本映射；身份优先——公安院校一律「公安部」、司法类「司法部」、军校「军校」，避免「空军装备部高职」等文本误判。
- **契约与审计**：`data_contract.core_fields_contract()` 对外暴露字段口径与纪律；`data_quality.health_report().core_fields_check` 体检官网覆盖/公安司法身份/主管类别分布；`foundation` G1 暴露同款字段；管理端 `/api/admin/core-fields` 只读核验；公开端 `/api/police/graph` 公安图谱（公安类公安联考 / 司法类司法联考分开）。
- **纪律**：官网走五档契约、可点 http(s) 且带 official 来源才可标官方；官网是元数据不进推荐算法、不改可信度等级；军校/公安主键不变。

### 后台管理全量对齐 B0–B5（2026-12）
- **裸奔端点收口**：`/api/admin/police`（公安核验并入地基页）、`/accounts`+`/login-attempts`（账号与登录审计页）、`/rank-tables/sync-status`（校线页同步台账）接入后台 UI；两个 CSV 导出本已通过 `exportCsv()` 对齐（静态扫描曾误判，已更正）。
- **字段断链修复**：`/api/admin/universities` 军校分支 `website` 不再写死空串，从统一院校池取已核实官网（国防科大 nudt.edu.cn 等 7 所）；普通分支按 code join 统一池补 `supervisor_category/is_police/police_type`；新增 `identity=police|justice` 与 `supervisor=<类别>` 筛选（对应权威站点"主管部门类别"维度），军校 22 / 公安 36 / 司法 17。
- **军校证据矩阵 v3**（`military_registry.json` version 2→3，脚本 `scripts/upgrade_military_registry_v3.py` 幂等升级，只重组 v2 已核实数据、不臆造）：源表 `sources[]` 三类角色（名单源 roster=阳光高考、政策源 policy=辽宁考试院报考指南、发布源 bulletin=军校招生公众号，公众号 URL 空 → `pending_manual` 不计入一致率）；逐校 `claims[]`（字段级出处）+ `resolution`（winner/reason）+ `links[]` + `evidence` + `evidence_complete`。三源 URL 全部取自 v2 `meta.cross_checks`，无 sha256 存证的字段只作参考、不冒充官方（`data_contract.can_be_official`）。`aliases` 取代旧 `alias`，消费端（build 脚本/military_graph）兼容两者。
  - 诚实口径：v2 本无逐校 bulletin（校官网/公众号）证据（仅国防科大有校官网链接，其余为阳光高考 schId 属 roster 或无链接），故 v3 升级后三源证据完整 1/22、待补 21，全部进人工队列，不伪造。
  - 新增管理端点：`/api/admin/military`（证据矩阵，兼容旧字段）、`POST /api/admin/military/{code}/evidence`（补链/补源 URL/改裁决，写回可审计）、`POST /api/admin/military/{code}/archive`（逐校链接走 `source_archive` 存证，`category=military` 唯一键承载 code）。
- **军校录取分**（`data/military_scores.json` + `services/military_scores.py`，对应用户权威站点截图"录取分数"页）：独立结构（考生类型=生长军官学员、选考科目组合、最高/平均/最低/特控线），不进 SchoolLine 普通批；初始为空——官方逐校分数表多为图片/PDF，需人工转录+sha256 存证后才标官方，未转录前显示"待核"并给逐校官网入口，不臆造分数。特控线用省考试院"特殊类型招生控制线"交叉校验（`admission_control_lines_2022_2026.json`），偏差>5 分告警。端点：公开 `/api/military/scores`、管理 `/api/admin/military/scores`（GET 核验 / POST 补录，无来源 URL 拒收）。
- **审计闭环**：`health_report().military_check`（registry 版本/证据完整率/待补/录取分）、地基 G3a 暴露 `military_evidence`、后台地基页加"数据血统"卡（`/api/data-lineage`）。
- **验收**：`tests/test_admin_alignment.py` 16 条（只读断言，不写真源）。
