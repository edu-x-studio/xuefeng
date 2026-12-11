// 懂分帝 · 管理端控制台入口（Vue 3 + Element Plus，免构建，原生 ESM 模块化）
import { createApp, ref, reactive, computed, watch, onMounted, ElementPlus, ElMessage, ElMessageBox } from "./vue.js";
import { AppIcon, LineChart, DonutChart, BarList } from "./icons.js";
import { api } from "./api.js";
import { token, user, profile, permissions, logout, TOKEN_KEY, USER_KEY } from "./state.js";

import { useDashboard } from "./pages/dashboard.js";
import { useTodos } from "./pages/todos.js";
import { useUniversities } from "./pages/universities.js";
import { useBaselines } from "./pages/baselines.js";
import { useVersions } from "./pages/versions.js";
import { useApprovals } from "./pages/approvals.js";
import { useSync } from "./pages/sync.js";
import { useSchoolLines } from "./pages/school-lines.js";
import { useRankSync } from "./pages/rank-sync.js";
import { useOfficialIntake } from "./pages/official-intake.js";
import { useAcquisition } from "./pages/acquisition.js";
import { useSourceArchive } from "./pages/source-archive.js";
import { useFoundationHealth } from "./pages/foundation-health.js";
import { useMajors } from "./pages/majors.js";
import { useGroundRules } from "./pages/ground-rules.js";
import { useDictionary } from "./pages/dictionary.js";
import { useWarehouse } from "./pages/warehouse.js";
import { useIdentity } from "./pages/identity.js";
import { useMilitaryVerify } from "./pages/military-verify.js";
import { useLineage } from "./pages/lineage.js";
import { useOfficialAssets } from "./pages/official-assets.js";
import { useEvents } from "./pages/events.js";
import { useAccounts } from "./pages/accounts.js";
import { useSettings } from "./pages/settings.js";
import { EntityEditor } from "./components/EntityEditor.js";
import { useEntities } from "./composables/useEntities.js";
import { useSystem } from "./composables/useSystem.js";

const app = createApp({
  components: { AppIcon, LineChart, DonutChart, BarList, EntityEditor },
  setup() {
    /* ---------- 全局共享态 ---------- */
    const loginForm = reactive({ username: "admin", password: "" });
    const loginLoading = ref(false);
    const loading = ref(false);
    const mainScroll = ref(null);  // 右侧内容滚动容器：切页只重置它，侧栏/顶栏保持不动
    // 切页回顶：只滚右侧容器，不再使用整页滚动（那样侧栏会一起跳）。
    function resetMainScroll() {
      const el = mainScroll.value;
      const box = el && el.$el ? el.$el : el;
      if (box && typeof box.scrollTo === 'function') box.scrollTo({ top: 0 });
      else if (box) box.scrollTop = 0;
    }
    const page = ref("todos");   // 默认落地「今日待办」：打开即知道今天该做什么
    const releaseTab = ref("versions");
    const entityKey = ref("university");   // 当前对象（侧栏 entity:<key> 驱动）
    const entityPreset = ref(null);        // 待办卡片预置筛选

    // 导航按业务模块组织（B13-R）：导航 = 业务域，数据库表只做工作台页内 Tab。
    // 原则：导航条目是业务名词（分数线工作台/专业与就业），不再是表名（等位分规则库）。
    const navGroups = [
      {
        key: "overview", label: "总览", items: [
          { key: "dashboard", label: "数据看板", icon: "dashboard", title: "数据看板", desc: "院校、录取基线与查询流量的整体概览" },
          { key: "todos", label: "今日待办", icon: "list", title: "今日待办", desc: "所有缺口、异常与失败统一收口，点卡片直达处理上下文" },
        ],
      },
      {
        key: "score-ops", label: "录取数据", items: [
          { key: "score", label: "分数线工作台", icon: "database", title: "分数线工作台", desc: "年份×省份业务上下文，投档线/省控线/一分一段/等位分/专业组/志愿数六类数据同页核对" },
          { key: "school-lines", label: "投档线导入", icon: "upload", title: "投档线导入", desc: "上传投档表与官方原表，先预览匹配再确认写库" },
          { key: "source-archive", label: "源文件处理", icon: "upload", title: "源文件处理", desc: "考试院链接、原件抓取归档与回写" },
          { key: "release", label: "同步发布", icon: "database", title: "同步发布", desc: "数据源同步、版本发布、校验、审计与回滚" },
        ],
      },
      {
        key: "uni-major", label: "院校与专业", items: [
          { key: "universities", label: "院校管理", icon: "school", title: "院校管理", desc: "全国院校名册，可按省份、类型、身份筛选" },
          { key: "majors-wb", label: "专业与就业", icon: "school", title: "专业与就业工作台", desc: "一个专业看全：专业库、观点、就业职业对接与考公统计" },
        ],
      },
      {
        key: "special", label: "特殊招生", items: [
          { key: "military-verify", label: "军校核验", icon: "database", title: "军校核验", desc: "三源证据矩阵、补链裁决与录取分核验" },
          { key: "identity", label: "院校身份核验", icon: "school", title: "院校身份核验", desc: "官网核心字段与公安、司法院校分组核验" },
        ],
      },
      {
        key: "content", label: "内容生产", items: [
          { key: "graph-wb", label: "图谱与词典", icon: "database", title: "图谱与词典", desc: "专业图谱词典与院校图谱口径，同页双 Tab" },
          { key: "content-wb", label: "内容与来源", icon: "database", title: "内容与来源", desc: "考试院来源、内容来源治理、八连问问卷与开源资源" },
        ],
      },
      {
        key: "system", label: "治理与系统", items: [
          { key: "dictionary", label: "数据字典", icon: "database", title: "数据字典", desc: "枚举、常量、口径统一视图（6 类 26 项），代码常量只读、权威源项可编辑留审计" },
          { key: "foundation-health", label: "地基体检", icon: "database", title: "地基体检", desc: "九类地基覆盖、采集进度与数据血统" },
          { key: "accounts", label: "账号审计", icon: "settings", title: "账号与登录审计", desc: "账号清单、角色与最近登录审计" },
          { key: "approvals", label: "复核审批", icon: "settings", title: "复核审批", desc: "发布与回滚需两人确认：提议人提交，第二人在这里通过后才执行" },
          { key: "events", label: "查询日志", icon: "list", title: "查询日志", desc: "匿名记录核验与检索调用" },
          { key: "settings", label: "系统设置", icon: "settings", title: "系统设置", desc: "账号安全、运行环境、健康与审计" },
        ],
      },
    ];

    /* ---------- 工作台配置（B13-R）：上下文字段白名单，防误过滤清空列表 ---------- */
    // 后端对不存在字段做精确匹配会返回空，因此每个 Tab 只接收其行内真实存在的维度。
    const SCORE_TABS = [
      { key: "school_line", label: "投档线", fields: ["year"], note: "按年聚合，无省维度" },
      { key: "control_line", label: "省控线", fields: ["year", "province"] },
      { key: "rank", label: "一分一段", fields: ["year"], note: "按年聚合省份数" },
      { key: "equiv", label: "等位分规则", fields: ["province"] },
      { key: "major_group", label: "院校专业组", fields: ["province"] },
      { key: "volunteer", label: "志愿数上限", fields: ["province"] },
    ];
    const MAJOR_TABS = [
      { key: "major", label: "专业库", fields: [] },
      { key: "opinion", label: "专业观点", fields: ["name"] },
      { key: "employment", label: "就业职业", fields: ["major"] },
      { key: "civil", label: "考公统计", fields: [], note: "按考试年度聚合，无专业维度" },
    ];
    const GRAPH_TABS = [
      { key: "glossary", label: "专业图谱词典", fields: [] },
      { key: "school_graph", label: "院校图谱口径", fields: [] },
    ];
    const CONTENT_TABS = [
      { key: "exam_authority", label: "考试院来源", fields: [] },
      { key: "content_source", label: "内容来源治理", fields: [] },
      { key: "diagnose", label: "八连问问卷", fields: [] },
      { key: "resource", label: "开源资源", fields: [] },
    ];
    const WORKBENCHES = { score: SCORE_TABS, "majors-wb": MAJOR_TABS, "graph-wb": GRAPH_TABS, "content-wb": CONTENT_TABS };
    // entity:<key> → 所属工作台 + Tab（旧入口/待办卡片直达的统一映射）
    const ENTITY_TAB_OWNER = {};
    for (const [pg, tabs] of Object.entries(WORKBENCHES)) {
      for (const t of tabs) ENTITY_TAB_OWNER[t.key] = { page: pg, tab: t.key };
    }
    ENTITY_TAB_OWNER["military_claim"] = { page: "military-verify", tab: "evidence" };
    ENTITY_TAB_OWNER["university"] = { page: "universities", tab: "" };
    // police：保留统一编辑器兜底页（公安注册表口径，特殊招生组直达）
    ENTITY_TAB_OWNER["police"] = { page: "entity", tab: "" };

    // 工作台状态：Tab 与业务上下文
    const scoreTab = ref("school_line");
    const scoreCtx = reactive({ year: "", province: "" });
    const majorsWbTab = ref("major");
    const majorName = ref("");
    const graphWbTab = ref("glossary");
    const contentWbTab = ref("exam_authority");

    // 按白名单换算当前 Tab 的预置筛选
    const scorePreset = computed(() => {
      const tab = SCORE_TABS.find((t) => t.key === scoreTab.value);
      const f = {};
      if (tab) for (const k of tab.fields) if (scoreCtx[k]) f[k] = scoreCtx[k];
      return f;
    });
    const majorPreset = computed(() => {
      const tab = MAJOR_TABS.find((t) => t.key === majorsWbTab.value);
      const f = {};
      if (tab && majorName.value) for (const k of tab.fields) f[k] = majorName.value;
      return f;
    });
    // 专业上下文下拉选项：从专业库实体取全量名称
    const majorOpts = useEntities();
    const majorNameOptions = computed(() => majorOpts.rows.value.map((r) => r.name).filter(Boolean));
    async function loadMajorOptions() {
      if (majorNameOptions.value.length) return;
      majorOpts.pageSize.value = 300;
      await majorOpts.load("major", 1);
    }
    function wbTabLabel(pageKey) {
      const tab = (WORKBENCHES[pageKey] || []).find((t) => t.key === {
        score: scoreTab.value, "majors-wb": majorsWbTab.value,
        "graph-wb": graphWbTab.value, "content-wb": contentWbTab.value,
      }[pageKey]);
      return tab ? tab.label : "";
    }
    // G11-B1：导航组 → 权限菜单码（后端 permissions.ROLES.menus 的口径）。
    // 菜单裁剪只是体验，安全边界在各端点的 require_action。
    const GROUP_MENU = {
      overview: "overview", "score-ops": "task", "uni-major": "entity",
      special: "entity", content: "entity", system: "system",
    };
    function menuAllowed(groupKey) {
      const menus = permissions.value.menus || ["*"];
      if (menus.includes("*")) return true;
      return menus.includes(GROUP_MENU[groupKey] || groupKey);
    }
    const visibleNavGroups = computed(() => navGroups.filter((g) => menuAllowed(g.key)));
    const navItems = computed(() => visibleNavGroups.value.flatMap((g) => g.items));
    // B13-R：工作台页标题自明身份 = 工作台名 · 当前 Tab，禁「实体工作台」复读
    const currentTitle = computed(() => {
      const key = activeNavKey.value;
      const item = navItems.value.find((n) => n.key === key);
      const baseTitle = item ? item.title : (page.value === "entity" ? "数据维护" : "院校库");
      const tab = wbTabLabel(page.value);
      return tab ? `${baseTitle} · ${tab}` : baseTitle;
    });
    const currentDesc = computed(() => (navItems.value.find((n) => n.key === activeNavKey.value) || {}).desc || "");
    // entity:<key> 高亮：page + 当前实体共同决定，保证侧栏选中态准确
    const activeNavKey = computed(() => page.value === "entity" ? `entity:${entityKey.value}` : page.value);

    // 旧入口别名：老代码/待办卡片仍可跳到新页面，不破坏既有链接。
    const PAGE_ALIASES = {
      versions: "release", sync: "release", lines: "school-lines",
      acquisition: "foundation-health", foundation: "foundation-health",
    };
    function resolvePage(key) {
      return PAGE_ALIASES[key] || key;
    }

    /* ---------- 组合各页面逻辑 ---------- */
    const dash = useDashboard();
    const todos = useTodos();
    const uni = useUniversities();
    const base = useBaselines();
    const ver = useVersions();
    const sync = useSync();
    const schoolLines = useSchoolLines();
    const rankSync = useRankSync();
    const officialIntake = useOfficialIntake();
    const acq = useAcquisition();
    const sa = useSourceArchive();
    const foundationHealth = useFoundationHealth();
    const majors = useMajors();
    const groundRules = useGroundRules();
    const dictionary = useDictionary();
    const warehouse = useWarehouse();
    const identity = useIdentity();
    const militaryVerify = useMilitaryVerify();
    const lineage = useLineage();
    const oa = useOfficialAssets();
    const events = useEvents();
    const accounts = useAccounts();
    const approvals = useApprovals();
    const settings = useSettings();

    // 系统视图：健康 + 审计聚合
    const sys = useSystem();

    /* ---------- 通用方法 ---------- */
    async function refreshAll() {
      if (!token.value) return;
      loading.value = true;
      try {
        // G11-B1：拉取角色权限用于菜单裁剪（与 loadProfile 并行，失败不阻塞页面）
        api("/api/admin/me").then((me) => {
          if (me && me.menus) permissions.value = { role: me.role || "", menus: me.menus, actions: me.actions || [] };
        }).catch(() => {});
        await Promise.all([dash.loadOverview(), dash.loadMeta(), settings.loadProfile()]);
        if (page.value === "todos") await Promise.all([todos.loadTodos(), sa.loadSourceArchive()]);
        if (page.value === "universities") { await uni.loadIdentityCounts(); await uni.loadUniversities(uni.uniPage.value); }
        if (page.value === "baselines") await base.loadBaselines();
        if (page.value === "release") await Promise.all([
          ver.loadVersions(), sync.loadSources(), sync.loadJobs(), sync.loadSyncTargets(),
          warehouse.loadWarehouse(),
        ]);
        if (page.value === "school-lines") {
          await Promise.all([schoolLines.loadLineCoverage(), schoolLines.loadSeedStatus(), rankSync.loadRankProvinces()]);
          if (schoolLines.intakeTab.value === "official") {
            await Promise.all([officialIntake.loadOfficialStatus(), officialIntake.loadOfficialSources()]);
          }
        }
        if (page.value === "rank-sync") await Promise.all([rankSync.loadRankProvinces(), rankSync.loadRankSyncStatus()]);
        if (page.value === "foundation-health") await Promise.all([foundationHealth.loadFoundation(), lineage.loadLineage(), acq.loadAcquisition()]);
        if (page.value === "majors") await majors.loadMajors();
        if (page.value === "ground-rules") await groundRules.loadRules();
        if (page.value === "dictionary") await dictionary.load();
        if (page.value === "identity") await Promise.all([identity.loadCoreFields(), identity.loadPolice()]);
        if (page.value === "military-verify") await Promise.all([militaryVerify.loadMilitary(), militaryVerify.loadMilScores()]);
        if (page.value === "official-assets") await oa.loadOfficialAssets();
        if (page.value === "source-archive") await sa.loadSourceArchive();
        if (page.value === "events") await events.loadEvents();
        if (page.value === "accounts") await accounts.reload();
        if (page.value === "approvals") await approvals.loadApprovals();
      } catch (e) {
        ElMessage.error(e.message);
      } finally {
        loading.value = false;
      }
    }

    // entity:<key> 统一落点：映射表命中的专属页/工作台直达，未收录的落统一编辑器兜底
    function openEntityHome(ek, preset, mode) {
      const owner = ENTITY_TAB_OWNER[ek];
      entityPreset.value = preset || null;
      if (owner && owner.page === "universities") {
        page.value = "universities";
      } else if (owner && owner.page === "military-verify") {
        militaryVerify.militaryTab.value = owner.tab || "evidence";
        page.value = "military-verify";
      } else if (owner && WORKBENCHES[owner.page]) {
        if (owner.page === "score") scoreTab.value = owner.tab;
        if (owner.page === "majors-wb") { majorsWbTab.value = owner.tab; loadMajorOptions(); }
        if (owner.page === "graph-wb") graphWbTab.value = owner.tab;
        if (owner.page === "content-wb") contentWbTab.value = owner.tab;
        page.value = owner.page;
      } else {
        entityKey.value = ek;
        if (mode === "drafts") entityPreset.value = { status: "draft" };
        page.value = "entity";
      }
      resetMainScroll();
    }

    function go(key) {
      // G11-B1：菜单裁剪的直达拦截（手改 URL / 待办卡片跳转也要受权限约束）
      const group = navGroups.find((g) => g.items.some((it) => it.key === key));
      if (group && !menuAllowed(group.key)) {
        ElMessage.warning("当前角色无权访问该模块");
        return;
      }
      // entity:<key> 旧入口：映射到所属工作台的对应 Tab（B13-R 收编），无归属则落统一编辑器兜底
      if (key.startsWith("entity:")) {
        openEntityHome(key.slice(7), null);
        return;
      }
      const real = resolvePage(key);
      if (key === "versions") releaseTab.value = "versions";
      if (key === "sync") releaseTab.value = "sync";
      if (key === "lines") schoolLines.intakeTab.value = "upload";
      if (key === "foundation") foundationHealth.foundationTab.value = "foundation";
      if (real === "majors-wb") loadMajorOptions();
      page.value = real;
      if (real === "todos") { todos.loadTodos(); sa.loadSourceArchive(); }
      if (real === "source-archive") sa.loadSourceArchive();
      if (real === "school-lines") { schoolLines.loadLineCoverage(); schoolLines.loadSeedStatus(); rankSync.loadRankProvinces(); }
      if (real === "rank-sync") { rankSync.loadRankProvinces(); rankSync.loadRankSyncStatus(); }
      if (real === "foundation-health") { foundationHealth.loadFoundation(); lineage.loadLineage(); acq.loadAcquisition(); }
      if (real === "majors") majors.loadMajors();
      if (real === "ground-rules") groundRules.loadRules();
      if (real === "dictionary") dictionary.load();
      if (real === "identity") { identity.loadCoreFields(); identity.loadPolice(); }
      if (real === "military-verify") { militaryVerify.loadMilitary(); militaryVerify.loadMilScores(); }
      if (real === "official-assets") oa.loadOfficialAssets();
      if (real === "accounts") accounts.reload();
      if (real === "approvals") approvals.loadApprovals();
      resetMainScroll();
    }

    function goTodo(item) {
      const action = item && item.action ? item.action : {};
      // 任务闭环：待办带 entity → 直达所属工作台对应 Tab（B13-R），无归属落统一编辑器
      if (action.entity) {
        openEntityHome(action.entity, action.filters || null, action.mode);
        return;
      }
      const tab = action.tab || "";
      if (action.page === "source-archive" || tab === "files") {
        page.value = "todos";
        todos.todoTab.value = "files";
        sa.loadSourceArchive();
        resetMainScroll();
        return;
      }
      let target = resolvePage(action.page || "todos");
      if (action.page === "majors" || tab === "majors") target = "majors";
      if (tab === "rank-sync") target = "rank-sync";
      if (tab === "core-fields") target = "identity";
      if (tab === "military" || tab === "mil-scores") {
        target = "military-verify";
        militaryVerify.militaryTab.value = tab === "mil-scores" ? "scores" : "evidence";
      }
      if (tab === "lineage" || tab === "acquisition" || tab === "foundation") {
        target = "foundation-health";
        foundationHealth.foundationTab.value = tab;
      }
      if (tab === "official") {
        target = "school-lines";
        schoolLines.intakeTab.value = "official";
      }
      if (target === "school-lines" && !tab) schoolLines.intakeTab.value = "upload";
      page.value = target;
      todos.todoTab.value = "list";
      resetMainScroll();
    }

    async function doLogin() {
      if (!loginForm.username || !loginForm.password) {
        ElMessage.warning("请输入账号与密码");
        return;
      }
      loginLoading.value = true;
      try {
        const res = await api("/api/admin/login", {
          method: "POST",
          body: JSON.stringify({ username: loginForm.username, password: loginForm.password }),
        });
        token.value = res.token;
        user.value = res.user;
        localStorage.setItem(TOKEN_KEY, res.token);
        localStorage.setItem(USER_KEY, JSON.stringify(res.user));
        ElMessage.success("登录成功");
        await refreshAll();
      } catch (e) {
        ElMessage.error(e.message);
      } finally {
        loginLoading.value = false;
      }
    }

    async function onUserCommand(cmd) {
      if (cmd === "settings") { page.value = "settings"; return; }
      if (cmd === "logout") {
        try {
          await ElMessageBox.confirm("确认退出当前登录？", "提示", { type: "warning" });
          logout();
        } catch (_) { /* 取消 */ }
      }
    }

    function exportCsv(kind) {
      window.open(`/api/admin/export/${kind}.csv?token=${encodeURIComponent(token.value)}`, "_blank");
    }

    // 模块功能区通用提示：无专用端点的动作诚实标注，不假装成功
    function notify(msg) { ElMessage.info(msg); }

    // 界面上只给文件名，绝对路径放 title 里——业务人员不需要看本机目录结构
    const baseName = (p) => String(p || "").split(/[\\/]/).pop() || "—";

    function fmtTime(iso) {      if (!iso) return "—";
      const d = new Date(iso);
      if (Number.isNaN(d.getTime())) return "—";
      const p = (n) => String(n).padStart(2, "0");
      return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
    }

    const jobTag = (s) => ({ success: "success", failed: "danger", running: "warning" }[s] || "info");
    const jobLabel = (s) => ({ success: "成功", failed: "失败", running: "进行中" }[s] || s);
    const alignLabel = (a) => ({ aligned: "观点×数据一致", caution: "需谨慎", conflict: "冲突/避坑" }[a] || a);

    // UI1：审计表把内部标识符换成业务说法，不给使用者看 dataset/action 原值
    const AUDIT_ACTION = {
      create: "新建", patch: "修改", draft: "存草稿", restore: "还原",
      rollback: "回滚", reset_password: "重置密码", claim: "认领", complete: "完成",
      reopen: "重新打开", prepare: "提交复核", confirm: "复核通过", reject: "退回",
    };
    const AUDIT_DATASET = {
      accounts: "后台账号", admission: "录取数据", approvals: "复核审批",
      majors: "专业库", content_sources: "内容来源", todo_tasks: "待办任务",
      "auth:exam_authorities": "考试院来源", "auth:major_catalog": "专业目录口径",
      "auth:volunteer_limits": "志愿数上限", "auth:volunteer_limits_official": "志愿数上限",
      "draft:school_line": "投档线草稿",
    };
    const auditActionLabel = (a) => AUDIT_ACTION[a] || a;
    const auditDatasetLabel = (d) => AUDIT_DATASET[d] || d;
    // 待办的「对象」是内部 todo_key，审计表里不能原样印出来
    const TODO_KEY_LABEL = {
      draft_relations: "草稿关系待确认",
      foundation_abnormal: "地基异常",
      major_code_pending: "待核官方专业代码",
      military_evidence: "军校证据待补",
      military_score_mismatch: "军校分数不一致",
      official_asset_source: "官方资产缺来源",
      rank_sync_failed: "一分一段同步失败",
      source_archive: "源文件待处理",
      warehouse_empty: "落库单元为空",
      website_queue: "院校官网待补",
    };
    const auditEntityLabel = (dataset, entity) =>
      (dataset === "todo_tasks" ? (TODO_KEY_LABEL[entity] || "待办任务") : (entity || "—"));

    /* ---------- 跨模块回调接线 ---------- */
    ver.bindOverview(dash.loadOverview);
    sync.bindOverview(dash.loadOverview);
    todos.bindOverview(dash.loadOverview);
    approvals.bindOverview(dash.loadOverview);
    settings.bindRefreshAll(refreshAll);

    /* ---------- 路由与 Tab 监听 ---------- */
    watch(page, async (p) => {
      if (!token.value) return;
      try {
        if (p === "todos") await Promise.all([todos.loadTodos(), sa.loadSourceArchive()]);
        if (p === "universities") {
          await uni.loadIdentityCounts();
          if (!uni.uniRows.value.length) await uni.loadUniversities(1);
        }
        if (p === "baselines" && !base.baseRows.value.length) await base.loadBaselines();
        if (p === "release") await Promise.all([
          ver.loadVersions(), sync.loadSources(), sync.loadJobs(), sync.loadSyncTargets(),
          warehouse.loadWarehouse(),
        ]);
        if (p === "school-lines") await Promise.all([schoolLines.loadLineCoverage(), schoolLines.loadSeedStatus(), rankSync.loadRankProvinces()]);
        if (p === "rank-sync") await Promise.all([rankSync.loadRankProvinces(), rankSync.loadRankSyncStatus()]);
        if (p === "foundation-health") await Promise.all([foundationHealth.loadFoundation(), lineage.loadLineage(), acq.loadAcquisition()]);
        if (p === "majors") await majors.loadMajors();
        if (p === "majors-wb") await loadMajorOptions();
        if (p === "ground-rules") await groundRules.loadRules();
        if (p === "dictionary") await dictionary.load();
        if (p === "identity") await Promise.all([identity.loadCoreFields(), identity.loadPolice()]);
        if (p === "military-verify") await Promise.all([militaryVerify.loadMilitary(), militaryVerify.loadMilScores()]);
        if (p === "official-assets") await oa.loadOfficialAssets();
        if (p === "source-archive") await sa.loadSourceArchive();
        if (p === "events") await events.loadEvents();
        if (p === "settings") await Promise.all([
          settings.loadProfile(), settings.loadDbConfig(), settings.loadBackups(), sys.loadAll(),
        ]);
        if (p === "accounts") await accounts.reload();
        if (p === "approvals") await approvals.loadApprovals();
      } catch (e) {
        ElMessage.error(e.message);
      }
    });

    watch(schoolLines.intakeTab, (t) => {
      if (t === "official") Promise.all([officialIntake.loadOfficialStatus(), officialIntake.loadOfficialSources()]);
    });
    watch(releaseTab, (t) => {
      if (!token.value) return;
      if (t === "versions") ver.loadVersions();
      if (t === "sync") Promise.all([sync.loadSources(), sync.loadJobs(), sync.loadSyncTargets()]);
    });
    watch(foundationHealth.foundationTab, (t) => {
      if (!token.value) return;
      if (t === "acquisition") acq.loadAcquisition();
      if (t === "lineage") lineage.loadLineage();
    });
    watch(militaryVerify.militaryTab, (t) => {
      if (!token.value) return;
      if (t === "scores") militaryVerify.loadMilScores();
      if (t === "evidence") militaryVerify.loadMilitary();
    });

    onMounted(async () => {
      // G11-B7：批量导入「去补院校」→ 跳院校管理并预填校名
      window.addEventListener('xuefeng-goto-university', (e) => {
        uni.uniFilters.q = (e.detail || '').trim();
        uni.uniFilters.identity = '';
        go('universities');
      });
      if (token.value) await refreshAll();
    });

    return {
      // 全局共享
      token, user, profile, permissions, loginForm, loginLoading, loading, page, navItems, navGroups, visibleNavGroups,
      mainScroll, resetMainScroll,
      currentTitle, currentDesc, activeNavKey, doLogin, logout, onUserCommand, refreshAll, go, goTodo,
      exportCsv, fmtTime, jobTag, jobLabel, alignLabel, auditActionLabel, auditDatasetLabel,
      auditEntityLabel, baseName,
      releaseTab, resolvePage, notify,
      // 实体工作台 + 系统视图
      entityKey, entityPreset, ...sys,
      // B13-R 工作台：配置与状态
      SCORE_TABS, MAJOR_TABS, GRAPH_TABS, CONTENT_TABS,
      scoreTab, scoreCtx, scorePreset,
      majorsWbTab, majorName, majorPreset, majorNameOptions,
      graphWbTab, contentWbTab, wbTabLabel,
      // 各页面
      ...dash, ...todos, ...uni, ...base, ...ver, ...sync,
      ...schoolLines, ...rankSync, ...officialIntake, ...acq, ...sa,
      ...approvals,
      ...foundationHealth, ...majors, ...groundRules, ...dictionary, ...warehouse, ...identity, ...militaryVerify, ...lineage,
      ...oa, ...events, ...accounts, ...settings,
    };
  },
});

app.use(ElementPlus);
app.mount("#app");
