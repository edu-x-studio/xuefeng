# 管理端控制台 · 架构与开发约定

懂分帝数据运营控制台（`/admin`）。**免构建**：由 FastAPI 以静态文件直接托管（`main.py` 中 `app.mount("/admin", StaticFiles(...))`），不跑 webpack/vite，无 `.vue` 单文件组件、无 `npm run build`。

## 目录结构

```
admin/
├── index.html          # 应用外壳 + 全部 in-DOM 模板（v-if / v-model / el-* 指令）
├── styles.css          # 样式
├── vendor/             # 运行时依赖（本地托管，不依赖 CDN）
│   ├── vue.global.prod.js     # Vue 3 全局构建（含模板编译器）
│   ├── index.full.min.js      # Element Plus 全局 UMD
│   ├── index.css / css-vars.css
└── src/                # 业务逻辑（原生 ESM，无需打包）
        ├── main.js           # 入口：装配根 setup()，合并各页面组合函数并 mount
        ├── vue.js            # 桥接 vendor 全局：重导出 window.Vue / window.ElementPlus
        ├── state.js          # 全局认证态单例（token / user / profile / permissions）+ logout
        ├── api.js            # 统一请求封装（注入 Bearer、401/429/错误透传、文件上传）
        ├── icons.js          # ICONS 常量 + AppIcon / LineChart / DonutChart / BarList 组件
        └── pages/          # 按任务页面划分的组合函数（composable）
            ├── dashboard.js    # 数据看板
            ├── todos.js        # 今日待办（聚合缺口/异常/失败）
            ├── universities.js  # 院校库（含主管类别/公安身份筛选、官网列）
            ├── baselines.js     # 录取基线 + 单条修正
            ├── versions.js      # 版本发布（同步发布页 Tab）
            ├── sync.js          # 数据源同步（同步发布页 Tab）
            ├── school-lines.js  # 投档表上传、导入报告、离线种子落库
            ├── rank-sync.js     # 一分一段按省同步 + 同步台账
            ├── official-intake.js # 官方原表落库 + 溯源台账
            ├── acquisition.js   # 采集进度 + 数据体检（地基体检页 Tab）
            ├── foundation-health.js # 九类地基覆盖
            ├── identity.js      # 核心字段 + 公安/司法院校核验
            ├── military-verify.js # 军校三源证据矩阵 + 录取分核验
            ├── lineage.js       # 数据血统
            ├── official-assets.js # 官方资产核验 + PDF 导入
            ├── source-archive.js # 源文件存证 · 人工处理队列
            ├── accounts.js      # 后台账号（CRUD/启停/改角色/重置密码）+ 登录审计
            ├── events.js        # 查询日志
            └── settings.js      # 系统设置（改密 + 数据库配置）

    # 原 lines.js / foundation.js 已删除（G11-B7）：无任何 import，页面内容早已并入
    # school-lines.js / foundation-health.js，保留只会让「哪份代码在跑」说不清。
```

### 导航分组与页面归属

一级导航 **六组 17 项**（G11 起；旧文档写的「四组」是重构中间态）。`main.js` 中 `navGroups` 是唯一真源：

| 分组 key | 名称 | 入口 |
|---|---|---|
| `overview` | 总览 | 数据看板、今日待办 |
| `score-ops` | 录取数据 | 分数线工作台、投档线导入、源文件处理、同步发布 |
| `uni-major` | 院校与专业 | 院校管理、专业与就业 |
| `special` | 特殊招生 | 军校核验、院校身份核验 |
| `content` | 内容生产 | 图谱与词典、内容与来源 |
| `system` | 治理与系统 | 数据字典、地基体检、账号审计、查询日志、系统设置 |

**菜单裁剪**（G11-B1）：`navItems` / `visibleNavGroups` 均由 `navGroups` 派生，且先经
`menuAllowed(groupKey)` 过滤——`GROUP_MENU` 把分组映射到后端权限码（`overview`/`task`/`entity`/`system`），
`state.js` 的 `permissions.menus` 来自 `GET /api/admin/me`，含 `*` 表示全开。
**前端裁剪只是体验，不是防线**：每个写端点后端都有 `require_action(code)`，越权一律 403，`go()` 也做二次拦截。

旧 `page key` 通过 `PAGE_ALIASES` 兼容：

- `versions` / `sync` → `release`（同步发布页两个 Tab）
- `lines` → `school-lines`（投档线页；官方原表在第二个 Tab）
- `acquisition` / `foundation` → `foundation-health`（地基体检页三个 Tab）

输入类页面默认 `dry_run=true`，按钮统一为「预览」与「确认写库」。

### 今日待办（todos）

`GET /api/admin/todos` 只读聚合地基异常、官网待核、源文件队列、军校补链、军校分数偏差、
一分一段同步失败与官方资产缺来源；单源失败写入 `errors`，不影响其他待办展示。
前端「今日待办」页按 `action.page/tab` 跳到对应任务页，不新增写操作。

### 核验页拆分（原 foundation）

- `foundation-health`：九类地基、采集进度、数据血统
- `identity`：核心字段、公安/司法院校
- `military-verify`：军校名册、三源证据矩阵(v3)、录取分核验

军校证据矩阵操作（补链/改裁决/存证）经 `AUTH.put("military_registry", ...)` 写 **DB 的
`authoritative_docs` 表**（`data/*.json` 只是建库时的种子，运行期不再回写、不再作为读源）；
录取分补录同路径写 `military_scores`（无来源 URL 拒收）。

## 加载顺序（关键点）

`index.html` 底部：

```html
<script src="./vendor/vue.global.prod.js"></script>   <!-- 经典脚本，解析期立即执行 -->
<script src="./vendor/index.full.min.js"></script>
<script type="module" src="./src/main.js"></script>   <!-- 模块脚本，defer，解析后执行 -->
```

经典脚本先于模块脚本执行，故 `main.js` 运行时 `window.Vue` / `window.ElementPlus` 已就绪。
`src/vue.js` 在模块求值期直接解构这两个全局，因此**在任何浏览器环境下都能用**，无需打包器。

## 组合函数约定

每个页面是一个组合函数 `useXxx()`，内部用 `ref/reactive/computed` 声明状态与 `async` 方法，
返回 `{ ...state, ...methods }` 对象。`main.js` 在根 `setup()` 中调用所有组合函数，展开合并后
`return` 给模板——模板（仍在 `index.html`）无需改动。

新增页面步骤：
1. 在 `src/pages/` 新建 `xxx.js`，导出 `useXxx()`，返回本页全部 state/methods；
2. 在 `main.js` 中 `import` 并调用 `const xxx = useXxx()`，把 `...xxx` 加入根 `return`；
3. 在 `navGroups` 对应分组加一条导航项（必要时在 `PAGE_ALIASES` 加旧 key 兼容）；
4. 在 `index.html` 加对应 `<section v-if="page === 'xxx'">` 模板。

## 跨模块协作

- 全局认证态（token/user/profile）集中在 `state.js`，所有组合函数共享同一份响应式引用。
- 看板 `loadOverview` 在「发布/回滚/同步」后需刷新：`versions`/`sync` 通过 `bindOverview()`
  注入 `dashboard.loadOverview`，**避免组合函数之间直接互相 import** 造成耦合。
- 数据库切换（`settings.applyDb/resetDb`）后需整体刷新：`settings` 通过 `bindRefreshAll()`
  注入根 `refreshAll`。

## 测试

- 模板静态校验：`cd frontend && node tests/template.test.mjs` 会同时编译 `.vue` 组件与 `backend/admin/index.html`。
- 后台简化约束：`backend/tests/test_admin_simplicity.py`、`test_admin_page_split.py`、`test_admin_form_sanity.py`、`test_admin_todos.py`。
- 模块图校验：用最小 `window` shim 在 Node 里动态 `import('./src/main.js')`，
  验证导入路径、命名导出/导入全部对齐。
- 维护闭环门禁（G11，先红后绿）：`test_g11_b0_context_filter.py`（筛选真生效）、
  `test_g11_b0_permission_boundary.py`（角色越权 403）、`test_g11_b0_account_lifecycle.py`（账号增删改重置 + 停用即时失效）、
  `test_g11_b0_write_parity.py`（前端声明的可写能力 ⊆ 后端 dispatch 实现）、
  `test_g11_b0_no_placeholder.py`（静态扫描「@click 指向未定义方法」「只有 alert 的假按钮」「待开放」文案）、
  `test_g11_b3_entity_write.py`、`test_g11_b4_real_data.py`、`test_g11_b5_task_closure.py`、
  `test_g11_b5_async_jobs.py`、`test_g11_b6_backup_approval.py`、`test_g11_b7_cleanup.py`。
- 角色化测试用 `tests/g11_helpers.py` 的 `role_headers(role)`：**必须真建库内账号**——
  G10 起角色以库为准（令牌里的 role 只是标识），改令牌不生效。

## 为什么这样设计

- **零部署心智**：后端一启动，控制台随 `/admin` 自动可用，无需独立前端构建与产物托管。
- **仍模块化**：通过原生 ESM 获得模块边界、可复用、可单测，规避「单文件 1000+ 行」的维护灾难。
- **取舍**：无 TS / 无 HMR / 逻辑无独立单测框架（模板与运行时强依赖浏览器 DOM）。
  若后台持续膨胀到多人长期并行开发，可平滑迁移到 Vite + SFC（产物仍由后端 `StaticFiles` 托管）。

---

## 三视图重构（批1–批3，2026-12）

> 依据 `xuefeng-admin-construction-plan.md`。核心：一个数据模型 + 三视图 + 权限审计横切；零新增数据库表。

### 新增统一实体 API（批1）

- `backend/services/entity_registry.py`：**静态配置**（dict，不入库）声明可管理实体的 loader/主键/操作/血统字段。
  新增实体 = 加一个 dict 条目，不建表、不改 DB。
- `backend/admin/src/registry/entities.js`：前端列/筛选/操作配置，跟代码版本管理。
- `backend/admin/src/components/EntityEditor.js`：**唯一 CRUD UI**，三态（filter/list/detail）；血统徽标统一；写操作二次确认。
- 统一端点：`GET /api/admin/entities`、`/entities/{key}`、`/entities/{key}/{id}`、
  `POST /entities/{key}/{id}`（编辑）、`/verify`（核验）、`GET /api/admin/health`。
- 写/核验仍分发到各实体原有 service（如 `MC.set_codes` / `MG.patch_evidence`），真源纪律与 `data_changes` 审计不变。
- 试点 5 实体：university / major / school_line / control_line / military_claim。

### 任务闭环（批2）

- 默认落地页由 `dashboard` 改为 `todos`（任务优先）。
- `admin_todos.py` 的 `action` 新增 `entity/mode/filters` 字段，同时保留旧 `page/tab/params`（`legacy_action` 兼容）。
- 有数据源的缺口（官网待核→university、军校证据→military_claim、专业补码→major）直达实体工作台。

### 可信底座（批3）

- `backend/services/permissions.py`：代码内硬编码角色权限矩阵（admin/operator/data_officer/auditor），**不建动态权限表**。
  统一写端点挂 `_entity_write_dep(action)`，后端校验；前端按角色裁剪菜单（体验）。
- `GET /api/admin/audit-actions`：复用 `data_changes` + `login_attempts` + 访问日志聚合，**零新表**。
- 健康页接 `observability.snapshot()`；逐条撤销沿用既有 `POST /changes/{id}/undo`。

### 设计纪律（防回潮）

1. 代码级配置（列定义、权限矩阵）**不存 DB**；
2. 抽象由真实重复驱动，加新对象 = 加配置，不写新页面；
3. 只读日志类对象不做 CRUD 化；
4. 状态机只服务于发布类数据（复用 `data_versions.status`），不泛化。

---

## 维护闭环（G11，2026-12）

> 依据 `prototypes/xuefeng-admin-maintenance-g11-construction-plan.md`。起因是一次只读体检：
> 后台「能看」但几处「能改」是假的（筛选不生效、按钮无事件、越权可写）。G11 只做一件事——
> **让每个看得见的能力都真的可用，且不可用的东西不显示**。B0 先写门禁（全红）→ B1~B7 逐批转绿。

### 权限：一个工厂，两种语义（B1）

`routers/admin_routes/_common.py` 的 `require_action(code, *, ready=False)`：

- `ready=False`（默认）= 原 `require_admin` 语义（**不**强制先改初始密码）；
- `ready=True` = 原 `require_admin_ready` 语义（初始密码未改则 403）。

两者按端点原有语义**逐一保留**，不做「顺手收紧」——B1 曾把 6 个原本宽松的端点误改成 `ready=True`，
直接打红既有测试（403「请先修改初始密码」）。这条教训写进门禁：权限矩阵改动必须全量回归，不能只看新用例。

- 端点 → 权限码：读 `entity`、写 `edit`、核验 `verify`、发布/回滚 `publish`、同步 `sync`、
  数据库配置 `db_config`、账号 `account_manage`。
- `GET /api/admin/me` 返回 `role / menus / actions`，前端 `state.js` 的 `permissions` 只吃这一份。

### 上下文筛选真生效（B1）

`GET /api/admin/entities/{key}` 之前**丢掉除 q/page/page_size 外的所有 query 参数**（前端传了 year/province，后端没接）。
现在显式透传 `filters` 到 `ER.load(...)`，并加门禁：`?year=9999` 必须返回 `total == 0`
（只要还返回全量，就说明参数又被吞了）。

### 账号生命周期（B2）

- `services/accounts.py`：`list_accounts / create / update / reset_password`。
- 端点：`GET|POST /accounts`、`PATCH /accounts/{id}`、`POST /accounts/{id}/reset-password`（`account_manage`）。
- **停用即时失效**：`AdminUser.active`（migration `m008`），每个请求都查 `user.active`，
  不依赖令牌过期；令牌失效的第二条路是密码戳（`password_stamp` 参与签名）。
- **禁止自伤**：不能停用/降级自己（避免把最后一个 admin 锁在门外）。
- 重置密码后 `must_change_password=True`，与 CLI 应急脚本的区别见 `backend/scripts/README.md`。

### 实体写对齐（B3，含一次务实纠偏）

`entity_write.py` 新增两个分支：

- `volunteer`（志愿数上限）：写 **当前生效的 namespace**（`VL.is_official_source()` 决定
  `volunteer_limits_official` / `volunteer_limits`）。写错 namespace 会出现「返回 ok 但页面不变」——
  这是真源分裂的经典陷阱，B3 实测踩到过一次（写 112 读到 999）。
- `exam_authority`（考试院来源）：`AUTH.doc → 改省 → AUTH.put → EA.invalidate_cache()`。

**纠偏（与施工图不一致，据实记录）**：施工图原计划给 6 个实体加编辑，实测只有 2 个是真·逐条可写。
`school_line`（按年聚合视图）、`rank`、`equiv`、`major_group`、`university`（权威池）都不是「一行 = 一条记录」，
硬加编辑按钮会让用户不知道该改哪一行。故**只开放 exam_authority + volunteer，聚合视图保持只读**，
并由 `test_g11_b3_entity_write.py::test_aggregate_views_stay_readonly` 断言「尝试写 → 明确拒绝」，
理由写在测试 docstring 里——只读也是一种承诺，不能被下次重构悄悄推翻。

### 工作台去占位（B4）

`entity_registry.py` 里三处硬编码 `0` 换成真实聚合：`_rank_rows` 走 `RankSegment` 统计省份/段数、
`_equiv_rows` 走 `ES.available_years(p, "物理类")`、`_major_group_rows` 走 `MG._load()` 按省 Counter。
门禁 `test_g11_b4_real_data.py`：断言这些 Tab 的列里**不再出现全 0 占位**。

### 待办任务化 + 异步作业（B5）

- `TodoTask`（migration `m009`）：`todo_key` 唯一、`assignee/status/result/comment/due_at`。
  端点：`POST /todos/{key}/claim|complete|reopen|comment`（`edit`）。`GET /todos` 一次取全部
  `task_state`，避免 N+1。
- `POST /sync/async` → `services/jobs.py` 建 `SyncJob(kind="async:sync")` + 后台守护线程跑，
  返回 `job_id`；`GET /jobs/{job_id}` 查进度。**同步 `/sync` 保留**（既有测试与脚本依赖），
  双模式并行而不是替换。

### 备份与双人复核（B6）

- `services/backup.py` 复用 `scripts.backup_db.backup`（同一条备份路径，避免两套实现漂移）；
  `POST /backups`、`POST /backups/verify`（`PRAGMA quick_check`）、`GET /backups/download`
  （`_safe_path` 防目录穿越）。
- `Approval`（migration `m010`）：`POST /approvals/prepare` 建单 → 另一人 `POST /approvals/{id}/confirm` 执行。
  **禁止自确认**：`proposed_by == confirmed_by` 抛 409。执行侧只调 `DV.publish_year` / `DV.rollback`，
  不自造第二套发布逻辑。

### 清理（B7）

- 删除导航 `entity:police`（公安身份已是院校库的筛选条件，独立入口是重复），
  但**保留** `ENTITY_TAB_OWNER["police"]` 兜底，零功能丢失。
- 删除无引用的 `pages/lines.js`、`pages/foundation.js`。
- 8 个 `notify(...)`/`alert(...)` 假按钮全部接通或删除；「待开放」文案清零。
- 新增 `GET /api/admin/entities/_meta`：实体 → 列/可写操作/权限码的**机器可读**单一来源，
  与前端 `ENTITY_UI` 由 `test_g11_b0_write_parity.py` 持续比对（防前后端漂移）。
  注：B0 门禁已守住一致性，故**未**让前端运行时拉取 `_meta`（收益递减 + 异步初始化更脆）。

### 界面可读性改造（G11-UI1）

背景：产品/运营/测试实测后反馈「像一坨屎，看都没法看」。根因不是功能缺失，而是**把架构说明书当界面正文**：
看板正中整块「设计原则 · 模块即完整工作台」、每个工作台顶上一句「配置驱动，新增实体无需写新页面」、
登录页印 `XUEFENG_ADMIN_USER`、审计表直接渲染 `auth:volunteer_limits_official` / `aggregate`。

- **主题**：`html.dark` 移除，`styles.css` 整体改为浅色（`--bg:#f4f6fa`，正文 14px，说明字 `#7b8798`）。
  Element Plus 走默认浅色，只覆盖主色与圆角。
- **落地页**：`page = ref("todos")`——打开即「今天要处理什么」，右侧配系统状态与快捷操作。
  院校库仍是默认对象（`entityKey = "university"`），一键可达。**这是产品决策变更**（B3 曾定为院校库），
  `test_task_closure.py` 的断言随之改名并写明理由。
- **文案清理**：删「设计原则」整块与 `designPrinciples` 数据；工作台副标题改「逐条查看与修改，改动自动留痕」；
  登录页只留「首次登录请立即修改密码」。
- **标识符不外露**：审计表加 `auditActionLabel` / `auditDatasetLabel`，登录原因加 `attemptReason`，
  实体表格血统加 `PROV_LABEL`（`official_transcribed → 官方转录`、`aggregate → 按年汇总`）。
  映射表 key 保留原值，只在渲染时翻译——**数据层不动**。
- **空列与密度**：院校库「官网」列仅当本页有数据时渲染（实测 2868 行全空，原先是整列「待核」）；
  合并「主管类别」进「主管部门」（值重复）、删「标识码 / 虚拟码」列（与院校 ID 重复）；
  四个工作台的 Tab 从「一排 el-button」改为 `el-tabs`，上下文筛选并入同一面板。
- **门禁**：`tests/test_g11_ui1_copy.py` 静态扫描 5 个 UI 文件，禁止开发者文案、环境变量名、
  内部标识符作为可见文本出现（映射 key 位置豁免）。**已做负向验证**：注入违规文案 → 2 红；还原 → 全绿。

**这条门禁管不到什么**：它只守「文案与标识符泄漏」，守不住布局、密度与视觉层次。
那部分只能靠固定 1440×900 截图给产品/运营复看——`test_admin_simplicity.py` 那类静态断言做不到。

### 点不到的能力补齐（G11-UI2）

背景：G11 交付了待办认领、异步作业、备份、双人复核四组接口，界面一个入口都没有。
G11 用「804 个测试通过」验收，测试全绿但运营点不到——**接口存在 ≠ 能力可用**。

| 能力 | 接线位置 | 关键实现 |
|---|---|---|
| 待办认领/完成/退回 | `pages/todos.js` + 待办页行内按钮 | 后端 `items[].task_state` 本来就有，前端此前没渲染；完成后移入「已完成」筛选 |
| 异步同步 | `pages/sync.js` `runSyncAsync` | `POST /sync/async` 拿 job_id，2 秒轮询 `/jobs/{id}`；**不画百分比**（后端没有逐行进度，画就是骗人） |
| 数据库备份 | `pages/settings.js` + 设置页「数据库备份」面板 | 清单/创建/校验/下载；下载走 `?token=`，不新开下载通道 |
| 双人复核 | `pages/approvals.js`（新页，治理与系统组） | 发布/回滚改走 `POST /approvals/prepare`；待我确认列表排除本人提交 |

**顺手修掉的三个既有缺陷**

1. `pages/warehouse.js` 与 `pages/versions.js` 都导出 `statusLabel`，`main.js` 按顺序 spread，
   仓储那个在后 → 版本表状态一直显示 `published` 原文。已改名 `warehouseStatusLabel`，
   并由 `test_g11_ui2_wiring.py::test_no_duplicate_label_helpers` 上锁。
2. 设置页原文案「数据每周自动备份一次」——全仓没有任何定时任务（`services/` 与 `main.py` 零 scheduler）。
   改为实话：备份只能手动点。
3. 审计表「时间」列直接渲染 ISO 原文（带 6 位微秒）、「对象」列打印内部 `todo_key`（`website_queue`）；
   数据源列表打印本机绝对路径。均改为 `fmtTime` / `auditEntityLabel` / `baseName`（路径进 title）。

**双人复核的边界（UI-2 当时状态）**：只有一个账号时没人能复核，发布会被卡住。
该问题已在 UI-4 按产品决策修正，见下文。

### 看得懂的单条记录（G11-UI3）

**先说根因。** 用户反馈「多数查看、编辑等功能依旧未实现」，我原以为只是文案问题，
截图时才发现真正的 bug：详情抽屉与编辑弹窗写的是

```html
<el-drawer v-model="detailVisible.value">   <!-- 错 -->
<el-dialog v-model="editVisible.value">     <!-- 错 -->
```

`setup()` 返回的 ref 在模板里已自动解包，`detailVisible.value` 实际是
`undefined.value`——点击「查看/编辑」把 `detailVisible.value` 设为 true 是有效的，
但 `v-model` 读的永远是 undefined，抽屉/弹窗根本不会打开，也不报错。
`<import-wizard v-model="importVisible">` 没有加 `.value`，所以只有「批量导入」能弹出来。
**「按钮能点但没反应」的观感，全部来自这一处。**

即便弹窗能开，里面也仍是开发工具形态：详情直接打印 `row` 的原始键
（`school_code`、`official_transcribed`、`is_985: true`），关联行「查看」弹的是
`JSON.stringify(row)` 原文，编辑弹窗只有一个 `{}` 开头的 JSON 文本框。

这次改的是**呈现层**，数据层一行未动：

| 位置 | 改造 |
|---|---|
| `registry/fields.js`（新） | 19 个实体的字段中文名与展示顺序、关联表列名、枚举取值翻译、可写实体的编辑控件、只读实体的原因说明 |
| 详情抽屉 · 基本信息 | 按字段字典渲染中文名；`true/false` → 是/否；`official_transcribed` → 官方转录；ISO 时间截到分钟；长文本/JSON 用等宽块展开 |
| 详情抽屉 · 关联 Tab | 表头走中文名（后端多数关系不带 `cols`，按首行键兜底翻译）；单元格取值同样格式化；`field` 列存的是字段键名，展示前翻译成中文 |
| 关联行「查看」 | 由 JSON alert 改为描述列表弹窗 |
| 列表单元格 | 枚举值翻译（`mapping_type: standard` → 标准名称），不再把原文印在表格里 |
| 编辑弹窗 | 逐字段渲染 `el-input` / `el-input-number` / `el-switch` / `el-select` / 多行文本；提交时按控件类型归一（列表按行拆分、数字转 Number、JSON 先解析） |
| 只读实体 | 页首给一条说明「这份数据从哪来、要改去哪改」，不再只留一个点不动的按钮 |
| 实体切换下拉 | 删除。实体一直由侧栏导航与工作台 Tab 决定，这个下拉是重复的第二入口 |

**单一真源**：`services/entity_write.py::WRITABLE_FIELDS` 声明后端允许写的字段，
`fields.js::EDIT_SPEC` 声明前端控件，两者由 `tests/test_g11_ui3_fields.py` 双向校验——
多一个就是假控件（后端会忽略），少一个就是能力没露出来。同一文件还做三件事：

1. 真调 `ER.detail`，把每行字段、关联表列名（含无 `cols` 的兜底键）跟字段字典对账；
2. 断言 `v-model` 不得绑到 ref 的 `.value`——就是上面那个让弹窗永远打不开的写法；
3. 断言不可写实体都有只读说明，且编辑弹窗没有退回成 JSON 文本框。

负向验证做过：漏一个字段 / 加一个后端不接受的编辑字段 / 删一条只读说明 /
把「当前实体」写回模板 / 把 `v-model` 改回 `.value`，对应断言各自变红，还原后全绿。

**顺带修的**：`frontend/tests/template.test.mjs` 原先只编译 `.vue` 与 `index.html`，
`admin/src/**/*.js` 里的内联模板从来没过编译器——这次把组件模板也纳进编译（30 → 32 项），
当场抓到一个 `v-for` 里的复合表达式在字符串模板下编译不过（已改为 `relCols(rel)` 方法调用）。


### 发布边界收口与实体元数据单一真源（G11-UI4）

产品决策：旧直连发布/回滚封死；管理员在版本页弹框确认后直接发布，无需复核；
其他角色仍走双人复核。实体动作不再由前端维护第二份配置。

- `POST /versions/{year}/publish|rollback` 保留路由但统一返回 `410 Gone`，
  目的是让旧脚本得到明确错误，而不是静默绕过治理。
- 新增 `POST /versions/{year}/publish-direct`，仅 `admin` 角色可用；
  `data_officer` 虽有 `publish` 权限点也会收到 `403`。
- `pages/versions.js` 按 `user.role` 分流：管理员弹框后直发，其他角色提交
  `/approvals/prepare`。回滚仍统一走复核。
- `registry/entities.js` 删除全部 `actions`；`useEntities` 运行时加载
  `/entities/_meta`，`EntityEditor` 用后端 `actions` 决定按钮是否显示。
- `/entities/_meta` 补充 `domains` / `domain_label`，前端实体发现只依赖该端点。

门禁：`test_g11_ui2_wiring.py` 锁定“管理员直发分支存在、旧端点不出现在界面”；
`test_g11_b0_permission_boundary.py` 锁定数据员不能直发；
`test_g11_b0_write_parity.py` 锁定前端不得再声明 actions，且必须运行时消费 `_meta`。
三项均做了负向变异验证（删角色守卫 / 把直发分支改为死代码 / 重新加入前端 actions），
各自变红后还原。

### 院校主数据统一（S13）

问题：同一产品对外两套院校数。看板 2868 / 985 38，院校浏览器 2893 / 985 39，公开接口 2868，
前端四页写死 2868。根因不是显示误差，是**学校事实源有 5 条读取路径**：旧表 `universities`、
身份表 `university_identities`、`universities_national.json`、`unified_universities.json`、内容快照。

结论与口径（决策 D1–D5，见 `docs/roadmap-S13-2026-12-09.md`）：

- 身份文档是唯一运行时真源。2893 = 名单 2868 + 军校 22 + 聚合条目 2 + 合并别名 1。
- 对外给两个数：`national_count=2868`、`total=2893`；页面文案写「2868 所普通高校（另含 22 所军校）」。
- 院校 `id` 统一为 `code`（破坏性：旧接口为整型自增），`UniversityOut.id` 改为 `str | int`。
- 聚合条目（中国地质大学/中国石油大学）`in_general_pool=False`：只参与检索与详情，
  不进推荐池，否则与其北京/武汉、北京/华东分校同名重复。
- 军校不按校址统计，省份单列 `province_unknown`，不硬回填。

落地：

| 模块 | 职责 |
|---|---|
| `services/university_stats.py` | 唯一统计出口（summary / by_province / by_level / by_identity），缓存随文档标识失效 |
| `services/university_pool.py` | 唯一查询实现（筛选/计数/条目结构），公开接口与管理端共用 |
| `services/options.py` | 静态资源目录：省份只在这里定义一次，年份拆 data_years / ingest_years |
| `routers/public/meta.py` | `GET /api/stats/universities`、`GET /api/meta/options` |

管理端 `list_universities` 从四个分支（军校/985211/全部/旧表）收敛为一次 `pool.query`，
消除了 `count_benke=total / count_zhuanke=0` 的假计数。校线匹配索引与专业组院校池
也改读身份文档，院校改名后不必等进程重启（`school_lines.invalidate_cache` 同步清索引）。

门禁：`test_s13_university_stats.py`（分项可加和、名单数取 meta 而非行标记）、
`test_s13_dashboard_parity.py`（看板/健康/档位分布同数）、`test_s13_pool_parity.py`
（公开与管理端同数、id 为 code、池排除军校与聚合条目）、`test_s13_json_bypass.py`
（服务层不得再读院校 JSON）、`test_s13_stats_endpoint.py`、`test_s13_options.py`
（AST 锁省份唯一 + 前端常量一致）。六批各做一次负向变异，均变红后还原。
