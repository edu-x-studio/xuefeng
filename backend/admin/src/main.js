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
    const page = ref("todos");   // 任务优先：默认落地「今日待办」
    const releaseTab = ref("versions");

    // 导航按「人的任务」分组：总览 / 数据入库 / 数据核验 / 系统管理。
    const navGroups = [
      {
        key: "overview", label: "总览", items: [
          { key: "dashboard", label: "数据看板", icon: "dashboard", title: "数据看板", desc: "院校、录取基线与查询流量的整体概览" },
          { key: "todos", label: "今日待办", icon: "list", title: "今日待办", desc: "所有缺口、异常与失败统一收口，点卡片直达处理入口" },
        ],
      },
      {
        key: "intake", label: "数据入库", items: [
          { key: "entity", label: "实体工作台", icon: "database", title: "实体工作台", desc: "配置驱动的统一对象管理：切换实体、检索、查看、编辑与溯源" },
          { key: "universities", label: "院校库", icon: "school", title: "全国院校库", desc: "教育部普通高校名单 2868 所，可检索与导出" },
          { key: "baselines", label: "录取基线", icon: "chart", title: "录取基线", desc: "31 省估算基线 + 11 省官方省控线覆盖，支持按年份浏览与单条修正" },
          { key: "school-lines", label: "投档线", icon: "upload", title: "院校投档线", desc: "上传投档表与官方原表，先预览匹配，再确认写库" },
          { key: "rank-sync", label: "一分一段", icon: "sync", title: "一分一段同步", desc: "按省同步考试院成绩分段统计，逐省逐年留痕" },
          { key: "release", label: "同步发布", icon: "database", title: "同步发布", desc: "数据源同步、版本发布、校验、审计与回滚" },
        ],
      },
      {
        key: "verify", label: "数据核验", items: [
          { key: "foundation-health", label: "地基体检", icon: "database", title: "地基体检", desc: "九类地基覆盖、采集进度与数据血统" },
          { key: "majors", label: "专业库", icon: "school", title: "专业口径库", desc: "212 专业的教育部官方代码、映射类型与待核补码" },
          { key: "ground-rules", label: "地基口径", icon: "database", title: "地基口径管理", desc: "考试院、特殊招生、批次、志愿数、省控线等口径的查看与维护" },
          { key: "identity", label: "院校身份", icon: "school", title: "院校身份", desc: "官网核心字段与公安、司法院校分组核验" },
          { key: "military-verify", label: "军校核验", icon: "database", title: "军校核验", desc: "三源证据矩阵、补链裁决与录取分核验" },
          { key: "official-assets", label: "官方资产", icon: "upload", title: "官方资产核验", desc: "考公、志愿数、就业与投档源四类官方数据的来源与存证" },
          { key: "source-archive", label: "源文件待办", icon: "upload", title: "源文件人工处理", desc: "可点考试院链接、下载原文件、抓取归档并回写处理状态" },
        ],
      },
      {
        key: "system", label: "系统管理", items: [
          { key: "events", label: "查询日志", icon: "list", title: "查询日志", desc: "匿名记录核验与检索调用，用于产品分析" },
          { key: "accounts", label: "账号审计", icon: "settings", title: "账号与登录审计", desc: "后台账号清单、角色与最近登录审计（成功/失败/锁定）" },
          { key: "settings", label: "系统设置", icon: "settings", title: "系统设置", desc: "账号安全与运行环境" },
        ],
      },
    ];
    const navItems = navGroups.flatMap((g) => g.items);
    const currentTitle = computed(() => (navItems.find((n) => n.key === page.value) || {}).title || "");
    const currentDesc = computed(() => (navItems.find((n) => n.key === page.value) || {}).desc || "");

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
    const warehouse = useWarehouse();
    const identity = useIdentity();
    const militaryVerify = useMilitaryVerify();
    const lineage = useLineage();
    const oa = useOfficialAssets();
    const events = useEvents();
    const accounts = useAccounts();
    const settings = useSettings();

    // 实体工作台：新范式试点（配置驱动，独立于旧 composable）
    const entityKey = ref("university");
    // 系统视图：健康 + 审计聚合
    const sys = useSystem();

    /* ---------- 通用方法 ---------- */
    async function refreshAll() {
      if (!token.value) return;
      loading.value = true;
      try {
        await Promise.all([dash.loadOverview(), dash.loadMeta(), settings.loadProfile()]);
        if (page.value === "todos") await Promise.all([todos.loadTodos(), sa.loadSourceArchive()]);
        if (page.value === "universities") await uni.loadUniversities(uni.uniPage.value);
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
        page.value = "entity";
        // EntityEditor 通过 watch(entityKey) 重新加载；预置筛选走组件 props（本批先置空）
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
        if (p === "universities" && !uni.uniRows.value.length) await uni.loadUniversities(1);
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
      currentTitle, currentDesc, doLogin, logout, onUserCommand, refreshAll, go, goTodo,
      exportCsv, fmtTime, jobTag, jobLabel, alignLabel, releaseTab, resolvePage,
      // 实体工作台 + 系统视图
      entityKey, ...sys,
      // 各页面
      ...dash, ...todos, ...uni, ...base, ...ver, ...sync,
      ...schoolLines, ...rankSync, ...officialIntake, ...acq, ...sa,
      ...foundationHealth, ...majors, ...groundRules, ...warehouse, ...identity, ...militaryVerify, ...lineage,
      ...oa, ...events, ...accounts, ...settings,
    };
  },
});

app.use(ElementPlus);
app.mount("#app");
