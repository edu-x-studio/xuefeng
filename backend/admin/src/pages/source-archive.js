// 源文件存证 + 人工处理队列：把「图片型缺口」变成可执行待办
// —— 下载原文件 / 点考试院链接 / 抓取归档 / 回写处理状态
import { ref, computed } from "../vue.js";
import { api } from "../api.js";
import { ElMessage } from "../vue.js";
import { TOKEN_KEY } from "../state.js";

export function useSourceArchive() {
  const saItems = ref([]);
  const saSummary = ref(null);
  const saLoading = ref(false);
  const saProvince = ref("");
  const saStatus = ref("");
  const saYear = ref(null);
  const saBusy = ref(0); // 正在抓取的 id

  const saStatuses = computed(() => (saSummary.value || {}).statuses || {
    pending_manual: "待人工处理", in_review: "处理中", resolved: "已完成", discarded: "已弃用",
  });
  const saReasons = computed(() => (saSummary.value || {}).reasons || {});

  function saStatusLabel(s) { return saStatuses.value[s] || s; }
  function saReasonLabel(r) { return saReasons.value[r] || r; }
  function saTagType(s) {
    return { pending_manual: "warning", in_review: "primary", resolved: "success", discarded: "info" }[s] || "info";
  }

  async function loadSourceArchive() {
    saLoading.value = true;
    try {
      const [list, summary] = await Promise.all([
        api(`/api/admin/source-archive?province=${encodeURIComponent(saProvince.value)}`
          + `&status=${encodeURIComponent(saStatus.value)}`
          + (saYear.value ? `&year=${saYear.value}` : "")),
        api("/api/admin/source-archive/summary"),
      ]);
      saItems.value = list.items || [];
      saSummary.value = summary;
    } catch (e) { /* 未登录时静默 */ }
    finally { saLoading.value = false; }
  }

  async function scanSourceGaps() {
    saLoading.value = true;
    try {
      const r = await api("/api/admin/source-archive/scan", { method: "POST" });
      ElMessage.success(`扫描完成：新增 ${r.created} 条待办`);
      await loadSourceArchive();
    } catch (e) { ElMessage.error(e.message); }
    finally { saLoading.value = false; }
  }

  async function fetchArtifact(id) {
    saBusy.value = id;
    try {
      const r = await api(`/api/admin/source-archive/${id}/fetch`, { method: "POST" });
      ElMessage.success(`已归档 ${r.size_bytes} 字节，待人工处理`);
      await loadSourceArchive();
    } catch (e) { ElMessage.error(e.message); }
    finally { saBusy.value = 0; }
  }

  async function markArtifact(id, status) {
    try {
      await api(`/api/admin/source-archive/${id}/status`, {
        method: "POST", body: JSON.stringify({ status }),
      });
      ElMessage.success("状态已更新");
      await loadSourceArchive();
    } catch (e) { ElMessage.error(e.message); }
  }

  function openArtifactFile(id) {
    // 下载走 flexible 鉴权（URL 带 token）
    const t = localStorage.getItem(TOKEN_KEY) || "";
    window.open(`/api/admin/source-archive/${id}/file?token=${encodeURIComponent(t)}`, "_blank");
  }

  return {
    saItems, saSummary, saLoading, saProvince, saStatus, saYear, saBusy,
    saStatuses, saReasons, saStatusLabel, saReasonLabel, saTagType,
    loadSourceArchive, scanSourceGaps, fetchArtifact, markArtifact, openArtifactFile,
  };
}
