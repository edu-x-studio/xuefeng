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
    ├── main.js         # 入口：装配根 setup()，合并各页面组合函数并 mount
    ├── vue.js          # 桥接 vendor 全局：重导出 window.Vue / window.ElementPlus
    ├── state.js        # 全局认证态单例（token / user / profile）+ logout
    ├── api.js          # 统一请求封装（注入 Bearer、401/429/错误透传、文件上传）
    ├── icons.js        # ICONS 常量 + AppIcon / LineChart / DonutChart / BarList 组件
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
        ├── accounts.js      # 后台账号 + 登录审计
        ├── events.js        # 查询日志
        └── settings.js      # 系统设置（改密 + 数据库配置）

    # lines.js / foundation.js 保留为旧 key 兼容文件，不再由 main.js 加载
```

### 导航分组与页面归属

一级导航固定为四组：**总览 / 数据入库 / 数据核验 / 系统管理**。`main.js` 中 `navGroups` 是唯一真源，
`navItems` 由其展开；旧 `page key` 通过 `PAGE_ALIASES` 兼容：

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

军校证据矩阵操作（补链/改裁决/存证）写回 `data/military_registry.json` v3；
录取分补录写回 `data/military_scores.json`（无来源 URL 拒收）。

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
