// 懂分帝 · 管理端控制台入口（Vue 3 + Element Plus，免构建，原生 ESM 模块化）
import { createApp, ref, reactive, computed, watch, onMounted, ElementPlus, ElMessage, ElMessageBox } from "./vue.js";
import { AppIcon, LineChart, DonutChart, BarList } from "./icons.js";
import { api } from "./api.js";
import { token, user, profile, logout, TOKEN_KEY, USER_KEY } from "./state.js";

import { useDashboard } from "./pages/dashboard.js";
import { useTodos } from "./pages/todos.js";
import { useUniversities } from "./pages/universities.js";
import { useBaselines } from "./pages/baselines.js";
import { useVersions } from "./pages/versions.js";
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
import { useSystem } from "./composables/useSystem.js";

const app = createApp({
  components: { AppIcon, LineChart, DonutChart, BarList, EntityEditor },
  setup() {
    /* ---------- 全局共享态 ---------- */
    const loginForm = reactive({ username: "admin", password: "" });
    const loginLoading = ref(false);
    const loading = ref(false);
    const page = ref("entity");   // 默认落地「院校库」列表：打开即数据，不是卡片看板
    const releaseTab = ref("versions");
    const entityKey = ref("university");   // 当前对象（侧栏 entity:<key> 驱动）
    const entityPreset = ref(null);        // 待办卡片预置筛选

    // 导航三组（对齐确认原型）：总览（不动）/ 业务管理（对象库，8 组）/ 系统（不动）。
    // 旧作业入口（投档线/同步发布/地基体检等）保留在「系统管理·数据作业」子项，不丢功能、不独占主导航。
    const navGroups = [
      {
        key: "overview", label: "总览", items: [
          { key: "dashboard", label: "数据看板", icon: "dashboard", title: "数据看板", desc: "院校、录取基线与查询流量的整体概览" },
          { key: "todos", label: "今日待办", icon: "list", title: "今日待办", desc: "所有缺口、异常与失败统一收口，点卡片直达处理入口" },
        ],
      },
      {
        key: "admission", label: "院校与录取", items: [
          { key: "universities", label: "院校管理", icon: "school", title: "院校管理", desc: "一个实体源 + 5 身份视图 + 专属功能区 + 动态详情抽屉（含逐字段对象库入口）" },
          { key: "entity:school_line", label: "投档线库", icon: "database", title: "投档线库", desc: "按年份汇总的院校投档线与来源原表" },
          { key: "entity:control_line", label: "省控线库", icon: "chart", title: "省控线库", desc: "各省各年批次省控线，可检索与溯源" },
          { key: "entity:rank", label: "一分一段库", icon: "database", title: "一分一段库", desc: "逐省逐年的成绩分段统计" },
          { key: "entity:equiv", label: "等位分规则", icon: "database", title: "等位分规则", desc: "跨年换算曲线与口径" },
          { key: "entity:major_group", label: "院校专业组", icon: "database", title: "院校专业组", desc: "选科要求推导的专业组口径" },
          { key: "entity:volunteer", label: "志愿数上限", icon: "database", title: "志愿数上限", desc: "各省本专科批志愿配额与冲稳保分布" },
        ],
      },
      {
        key: "major", label: "专业与观点", items: [
          { key: "entity:major", label: "专业库", icon: "school", title: "专业库", desc: "212 专业的教育部官方代码与映射类型" },
          { key: "entity:opinion", label: "专业观点库", icon: "school", title: "专业观点库", desc: "观点方向、证据等级、复核到期与观点正文逐条核验" },
          { key: "entity:employment", label: "就业职业库", icon: "database", title: "就业职业库", desc: "专业→职业族→岗位的映射与证据" },
          { key: "entity:civil", label: "考公统计库", icon: "database", title: "考公统计库", desc: "国考招录大盘、分专业可报与易考排行" },
        ],
      },
      {
        key: "special", label: "特殊招生", items: [
          { key: "entity:military_claim", label: "军校证据库", icon: "database", title: "军校证据库", desc: "三源字段证据与官方声明，逐条补链核验" },
          { key: "entity:police", label: "公安院校库", icon: "school", title: "公安院校库", desc: "公安类与司法类院校联考口径" },
          { key: "entity:exam_authority", label: "考试院来源", icon: "database", title: "考试院来源", desc: "逐省官方机构与可抓取链接" },
        ],
      },
      {
        key: "graph", label: "图谱与内容", items: [
          { key: "entity:glossary", label: "专业图谱词典", icon: "database", title: "专业图谱词典", desc: "术语节点与关联边，列表+详情管理不画图" },
          { key: "entity:school_graph", label: "院校图谱口径", icon: "database", title: "院校图谱口径", desc: "层次分层与联盟口径，可核验" },
          { key: "entity:resource", label: "开源资源库", icon: "database", title: "开源资源库", desc: "外链许可与可访问性核验" },
          { key: "entity:content_source", label: "内容来源治理", icon: "database", title: "内容来源治理", desc: "编制日期、观点/数据依据与免责声明" },
          { key: "entity:diagnose", label: "八连问问卷", icon: "database", title: "八连问问卷", desc: "诊断题目、选项与影响口径" },
        ],
      },
      {
        key: "ops", label: "数据作业", items: [
          { key: "school-lines", label: "投档线导入", icon: "upload", title: "投档线导入", desc: "上传投档表与官方原表，先预览匹配再确认写库" },
          { key: "rank-sync", label: "一分一段同步", icon: "sync", title: "一分一段同步", desc: "按省同步考试院成绩分段统计" },
          { key: "source-archive", label: "源文件处理", icon: "upload", title: "源文件人工处理", desc: "考试院链接、原件抓取归档与回写" },
          { key: "release", label: "同步发布", icon: "database", title: "同步发布", desc: "数据源同步、版本发布、校验、审计与回滚" },
        ],
      },
      {
        key: "governance", label: "数据治理", items: [
          { key: "foundation-health", label: "地基体检", icon: "database", title: "地基体检", desc: "九类地基覆盖、采集进度与数据血统" },
          { key: "identity", label: "院校身份", icon: "school", title: "院校身份", desc: "官网核心字段与公安、司法院校分组核验" },
          { key: "military-verify", label: "军校核验", icon: "database", title: "军校核验", desc: "三源证据矩阵、补链裁决与录取分核验" },
          { key: "events", label: "查询日志", icon: "list", title: "查询日志", desc: "匿名记录核验与检索调用" },
        ],
      },
      {
        key: "system", label: "系统", items: [
          { key: "dictionary", label: "数据字典", icon: "database", title: "数据字典", desc: "枚举、常量、口径统一视图（6 类 26 项），代码常量只读、权威源项可编辑留审计" },
          { key: "accounts", label: "账号审计", icon: "settings", title: "账号与登录审计", desc: "账号清单、角色与最近登录审计" },
          { key: "settings", label: "系统设置", icon: "settings", title: "系统设置", desc: "账号安全、运行环境、健康与审计" },
        ],
      },
    ];
    const navItems = navGroups.flatMap((g) => g.items);
    const currentTitle = computed(() => page.value === "entity"
      ? ((navItems.find((n) => n.key === "entity:" + entityKey.value) || {}).title || "院校库")
      : ((navItems.find((n) => n.key === page.value) || {}).title || "院校库"));
    const currentDesc = computed(() => (navItems.find((n) => n.key === page.value) || {}).desc || "");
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
    const settings = useSettings();

    // 系统视图：健康 + 审计聚合
    const sys = useSystem();

    /* ---------- 通用方法 ---------- */
    async function refreshAll() {
      if (!token.value) return;
      loading.value = true;
      try {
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
      } catch (e) {
        ElMessage.error(e.message);
      } finally {
        loading.value = false;
      }
    }

    function go(key) {
      // 对象库入口：entity:<key> → 切统一编辑器并选中该对象（列表 + 行后操作）
      if (key.startsWith("entity:")) {
        entityKey.value = key.slice(7);
        entityPreset.value = null;
        page.value = "entity";
        window.scrollTo({ top: 0, behavior: "smooth" });
        return;
      }
      const real = resolvePage(key);
      if (key === "versions") releaseTab.value = "versions";
      if (key === "sync") releaseTab.value = "sync";
      if (key === "lines") schoolLines.intakeTab.value = "upload";
      if (key === "foundation") foundationHealth.foundationTab.value = "foundation";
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
      window.scrollTo({ top: 0, behavior: "smooth" });
    }

    function goTodo(item) {
      const action = item && item.action ? item.action : {};
      // 任务闭环：新待办带 entity → 打开统一编辑器筛选态
      if (action.entity) {
        entityKey.value = action.entity;
        entityPreset.value = action.filters || null;
        // drafts 模式：草稿待核在对象详情内，打开对象列表并预置筛选
        if (action.mode === "drafts") entityPreset.value = { status: "draft" };
        page.value = "entity";
        window.scrollTo({ top: 0, behavior: "smooth" });
        return;
      }
      const tab = action.tab || "";
      if (action.page === "source-archive" || tab === "files") {
        page.value = "todos";
        todos.todoTab.value = "files";
        sa.loadSourceArchive();
        window.scrollTo({ top: 0, behavior: "smooth" });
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
      window.scrollTo({ top: 0, behavior: "smooth" });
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

    // 工作台设计原则（批次 5）：与原型 home 区块一致，静态四行
    const designPrinciples = [
      { rule: "模块即完整工作台", how: "上方筛选列表 + 行操作，下方是本模块专属的导入、补录等动作" },
      { rule: "一个实体源", how: "院校/军校/公安同源（unified_universities，主键 code），身份是视图不是实体" },
      { rule: "枚举收编字典", how: "常量、口径统一进数据字典；代码常量只读标注，权威源项可编辑留审计" },
      { rule: "写操作必留痕", how: "草稿 → 审计 → 发布状态机；无端点的能力诚实标注待开放，不留假按钮" },
    ];

    function fmtTime(iso) {
      if (!iso) return "—";
      const d = new Date(iso);
      if (Number.isNaN(d.getTime())) return "—";
      const p = (n) => String(n).padStart(2, "0");
      return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
    }

    const jobTag = (s) => ({ success: "success", failed: "danger", running: "warning" }[s] || "info");
    const jobLabel = (s) => ({ success: "成功", failed: "失败", running: "进行中" }[s] || s);
    const alignLabel = (a) => ({ aligned: "观点×数据一致", caution: "需谨慎", conflict: "冲突/避坑" }[a] || a);

    /* ---------- 跨模块回调接线 ---------- */
    ver.bindOverview(dash.loadOverview);
    sync.bindOverview(dash.loadOverview);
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
        if (p === "ground-rules") await groundRules.loadRules();
        if (p === "dictionary") await dictionary.load();
        if (p === "identity") await Promise.all([identity.loadCoreFields(), identity.loadPolice()]);
        if (p === "military-verify") await Promise.all([militaryVerify.loadMilitary(), militaryVerify.loadMilScores()]);
        if (p === "official-assets") await oa.loadOfficialAssets();
        if (p === "source-archive") await sa.loadSourceArchive();
        if (p === "events") await events.loadEvents();
        if (p === "settings") await Promise.all([settings.loadProfile(), settings.loadDbConfig(), sys.loadAll()]);
        if (p === "accounts") await accounts.reload();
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
      if (token.value) await refreshAll();
    });

    return {
      // 全局共享
      token, user, profile, loginForm, loginLoading, loading, page, navItems, navGroups,
      currentTitle, currentDesc, activeNavKey, doLogin, logout, onUserCommand, refreshAll, go, goTodo,
      exportCsv, fmtTime, jobTag, jobLabel, alignLabel, releaseTab, resolvePage, notify, designPrinciples,
      // 实体工作台 + 系统视图
      entityKey, entityPreset, ...sys,
      // 各页面
      ...dash, ...todos, ...uni, ...base, ...ver, ...sync,
      ...schoolLines, ...rankSync, ...officialIntake, ...acq, ...sa,
      ...foundationHealth, ...majors, ...groundRules, ...dictionary, ...warehouse, ...identity, ...militaryVerify, ...lineage,
      ...oa, ...events, ...accounts, ...settings,
    };
  },
});

app.use(ElementPlus);
app.mount("#app");
