// 一分一段同步：按省同步考试院官方成绩分段统计 + 同步台账
import { ref, computed, ElMessage } from "../vue.js";
import { api } from "../api.js";

export function useRankSync() {
  const rankProvs = ref([]);
  const rankCounts = ref(null);
  const rankSyncing = ref("");
  const rankReport = ref(null);
  const rankReportText = computed(() => {
    const r = rankReport.value;
    if (!r) return "";
    const parts = (r.years || []).map((y) => (y.ok
      ? `${y.year}：${y.rows} 行（${Object.entries(y.subjects || {}).map(([k, v]) => `${k} ${v}`).join(" / ")}）`
      : `${y.year}：${y.error}`));
    if (r.db && r.db.length) {
      parts.push("写库：" + r.db.map((d) => (d.error ? `${d.year} 失败` : `${d.year} ${d.rows} 行`)).join(" / "));
    }
    return parts.join("；") || r.error || "";
  });

  function rankTagType(status) {
    return status === "ready" ? "success" : (status === "blocked" ? "danger" : "info");
  }
  function rankStatusLabel(status) {
    return { ready: "可同步", blocked: "受阻", planned: "待接" }[status] || status;
  }

  async function loadRankProvinces() {
    try {
      const data = await api("/api/admin/rank-tables/provinces");
      rankProvs.value = data.provinces || [];
      rankCounts.value = data.counts || null;
    } catch (_) { /* 未登录/无权限时静默 */ }
  }

  const rankSyncStatus = ref(null);
  const rankSyncStatusLoading = ref(false);
  async function loadRankSyncStatus() {
    rankSyncStatusLoading.value = true;
    try {
      rankSyncStatus.value = await api("/api/admin/rank-tables/sync-status");
    } catch (_) { /* 未登录/无权限时静默 */ }
    finally { rankSyncStatusLoading.value = false; }
  }

  const rankSyncRows = computed(() => {
    const s = rankSyncStatus.value || {};
    if (Array.isArray(s.rows)) return s.rows;
    if (s.provinces && typeof s.provinces === "object") {
      return Object.entries(s.provinces).map(([province, v]) => ({ province, ...(v || {}) }));
    }
    return [];
  });

  async function syncProvince(row) {
    rankSyncing.value = row.province;
    rankReport.value = null;
    try {
      const data = await api("/api/admin/rank-tables/sync", {
        method: "POST",
        body: JSON.stringify({ province: row.province, dry_run: false, write_db: true }),
      });
      rankReport.value = data;
      if (data.ok) ElMessage.success(`${row.province} 同步完成：${data.saved} 个年份`);
      else ElMessage.warning(`${row.province} 同步部分失败，见下方明细`);
      await Promise.all([loadRankProvinces(), loadRankSyncStatus()]);
    } catch (e) {
      ElMessage.error(e.message || "同步失败");
    } finally {
      rankSyncing.value = "";
    }
  }

  return {
    rankProvs, rankCounts, rankSyncing, rankReport, rankReportText,
    loadRankProvinces, syncProvince, rankTagType, rankStatusLabel,
    rankSyncStatus, rankSyncStatusLoading, rankSyncRows, loadRankSyncStatus,
  };
}
