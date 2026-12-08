// 数据同步
import { ref, reactive, computed, onUnmounted, ElMessage } from "../vue.js";
import { api } from "../api.js";

export function useSync() {
  const sources = ref([]);
  const syncTargets = ref(["universities", "admission", "content"]);
  const syncForce = ref(false);
  const syncRefresh = ref(false);
  const syncing = ref(false);
  const lastSync = ref(null);
  const jobs = ref([]);
  const syncTargetsCatalog = ref({});
  const pipeTargets = computed(() =>
    Object.values(syncTargetsCatalog.value).filter((t) => t.kind === "pipeline"));

  /* ---------- UI-2B：异步作业 ---------- */
  // 后端只回状态与最终行数，没有逐行进度，所以这里不画百分比进度条——
  // 画一条永远卡在 0% 或直接跳到 100% 的条，比不画更误导。
  const activeJob = ref(null);
  const jobTick = ref(0);
  let pollTimer = null;

  const jobRunning = computed(() => !!(activeJob.value && activeJob.value.status === "running"));
  const jobElapsed = computed(() => {
    // jobTick 仅用于驱动重算，秒数由作业创建时间与当前时间差得出
    void jobTick.value;
    const j = activeJob.value;
    if (!j || !j.created_at) return 0;
    const end = j.finished_at ? new Date(j.finished_at).getTime() : Date.now();
    const start = new Date(j.created_at).getTime();
    return Math.max(0, Math.round((end - start) / 1000));
  });
  const jobDone = computed(() => !!(activeJob.value && activeJob.value.status !== "running"));

  function stopPolling() {
    if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
  }

  async function _pollOnce(jobId) {
    try {
      const j = await api(`/api/admin/jobs/${jobId}`);
      activeJob.value = j;
      if (j.status !== "running") {
        stopPolling();
        syncing.value = false;
        const ok = j.status === "success";
        lastSync.value = { ok, message: j.message || (ok ? "同步完成" : "同步失败") };
        if (ok) ElMessage.success(`作业 #${jobId} 完成`);
        else ElMessage.error(j.message || "同步失败");
        await Promise.all([loadSources(), loadJobs(), loadSyncTargets()]);
        if (_loadOverview) await _loadOverview();
      }
      return true;
    } catch (e) {
      // 单次失败不清作业：网络抖动后下一轮还能接上；连续失败由 _startTick 停表
      lastSync.value = { ok: false, message: `进度查询失败：${e.message}` };
      return false;
    }
  }

  function _startTick(jobId) {
    stopPolling();
    let misses = 0;
    pollTimer = setInterval(async () => {
      jobTick.value = Date.now();
      const ok = await _pollOnce(jobId);
      misses = ok ? 0 : misses + 1;
      if (misses >= 30) {  // 约 1 分钟连续失败就停表，避免无限重试刷请求
        stopPolling();
        syncing.value = false;
        lastSync.value = { ok: false, message: "进度查询连续失败，已停止轮询；请刷新页面查看同步历史" };
      }
    }, 2000);
  }

  async function runSyncAsync(only) {
    const targets = only || syncTargets.value;
    if (!targets.length) { ElMessage.warning("请至少选择一个同步目标"); return; }
    if (jobRunning.value) { ElMessage.warning("已有作业在跑，等它结束再发起"); return; }
    syncing.value = true;
    lastSync.value = null;
    try {
      const res = await api("/api/admin/sync/async", {
        method: "POST",
        body: JSON.stringify({ targets, force: syncForce.value, refresh: syncRefresh.value }),
      });
      activeJob.value = {
        id: res.job_id, status: res.status || "running",
        created_at: new Date().toISOString(), message: `目标：${targets.join("、")}`,
        total: 0, inserted: 0, updated: 0, skipped: 0,
      };
      ElMessage.info(`已提交后台作业 #${res.job_id}，可以离开本页`);
      _startTick(res.job_id);
      await loadJobs();
    } catch (e) {
      syncing.value = false;
      lastSync.value = { ok: false, message: e.message };
      ElMessage.error(e.message);
    }
  }

  function dismissJob() {
    stopPolling();
    syncing.value = false;
    activeJob.value = null;
  }

  // 离开页面/组件销毁必须停表，否则回来自动刷屏
  onUnmounted(stopPolling);

  async function loadSources() {
    const res = await api("/api/admin/sources");
    sources.value = res.files;
  }

  async function loadJobs() {
    const res = await api("/api/admin/jobs?limit=20");
    jobs.value = res.rows;
  }

  async function loadSyncTargets() {
    const res = await api("/api/admin/sync/targets");
    syncTargetsCatalog.value = res.targets || {};
  }

  async function runSync(only) {
    const targets = only || syncTargets.value;
    if (!targets.length) { ElMessage.warning("请至少选择一个同步目标"); return; }
    syncing.value = true;
    lastSync.value = null;
    try {
      const res = await api("/api/admin/sync", {
        method: "POST",
        body: JSON.stringify({ targets, force: syncForce.value, refresh: syncRefresh.value }),
      });
      lastSync.value = {
        ok: res.ok !== false,
        message: res.message || "同步完成",
      };
      if (res.ok === false) ElMessage.warning(res.message || "部分目标同步失败");
      else ElMessage.success("同步完成");
      await Promise.all([loadSources(), loadJobs(), loadSyncTargets()]);
      if (_loadOverview) await _loadOverview();
    } catch (e) {
      lastSync.value = { ok: false, message: e.message };
      ElMessage.error(e.message);
    } finally {
      syncing.value = false;
    }
  }

  let _loadOverview = null;
  function bindOverview(fn) { _loadOverview = fn; }

  return {
    sources, syncTargets, syncForce, syncRefresh, syncing, lastSync, jobs,
    syncTargetsCatalog, pipeTargets, loadSources, loadJobs, loadSyncTargets, runSync,
    // UI-2B
    activeJob, jobRunning, jobDone, jobElapsed, runSyncAsync, dismissJob,
    bindOverview,
  };
}
