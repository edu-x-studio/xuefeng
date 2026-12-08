// 复核审批（UI-2D）：发布/回滚这类不可逆操作必须两人完成
// 提议人在版本页点「提交复核发布」，第二人在本页确认后才真正执行。
import { ref, computed, ElMessage, ElMessageBox } from "../vue.js";
import { api } from "../api.js";
import { user } from "../state.js";

export function useApprovals() {
  const approvals = ref([]);
  const approvalsLoading = ref(false);
  const approvalTab = ref("todo");
  const approvalBusy = ref(0);

  const me = computed(() => (user.value || {}).username || "");
  const isSelf = (r) => !!r && r.proposed_by === me.value;

  // 待我确认：待处理且不是我自己提的——自己提的自己确认，等于没复核
  const todoApprovals = computed(() =>
    approvals.value.filter((r) => r.status === "pending" && !isSelf(r)));
  // 我提的：等别人确认，自己只能看
  const selfApprovals = computed(() =>
    approvals.value.filter((r) => r.status === "pending" && isSelf(r)));
  const historyApprovals = computed(() =>
    approvals.value.filter((r) => r.status !== "pending"));

  async function loadApprovals() {
    approvalsLoading.value = true;
    try {
      const r = await api("/api/admin/approvals?limit=100");
      approvals.value = r.rows || [];
    } catch (e) {
      ElMessage.error(e.message);
      approvals.value = [];
    } finally {
      approvalsLoading.value = false;
    }
  }

  async function confirmApproval(row) {
    try {
      await ElMessageBox.confirm(
        `${row.summary}。确认后立即执行，无法撤销，确定通过？`,
        "复核确认", { type: "warning" });
    } catch (_) { return; }
    approvalBusy.value = row.id;
    try {
      const r = await api(`/api/admin/approvals/${row.id}/confirm`, { method: "POST", body: "{}" });
      if (r.ok) ElMessage.success("已通过并执行");
      else ElMessage.error(`执行未成功：${(r.result && (r.result.error || r.result.message)) || "详见审批记录"}`);
      await loadApprovals();
      if (_refreshOverview) await _refreshOverview();
    } catch (e) {
      ElMessage.error(e.message);
    } finally {
      approvalBusy.value = 0;
    }
  }

  let _refreshOverview = null;
  function bindOverview(fn) { _refreshOverview = fn; }

  const approvalActionLabel = (a) => ({ publish: "发布", rollback: "回滚" }[a] || a);
  const approvalStatusLabel = (s) => ({ pending: "待确认", done: "已生效", rejected: "执行失败" }[s] || s);
  const approvalStatusTag = (s) => ({ pending: "warning", done: "success", rejected: "danger" }[s] || "info");

  return {
    approvals, approvalsLoading, approvalTab, approvalBusy, me,
    todoApprovals, selfApprovals, historyApprovals, isSelf,
    loadApprovals, confirmApproval, bindOverview,
    approvalActionLabel, approvalStatusLabel, approvalStatusTag,
  };
}
