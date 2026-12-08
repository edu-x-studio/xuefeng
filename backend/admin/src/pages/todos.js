// 今日待办：把地基/身份/源文件/军校/同步/资产缺口收口到一个入口
// UI-2A：补上「人对任务」的闭环——认领 / 完成 / 退回，状态由后端 task_state 回传
import { ref, computed, reactive, ElMessage } from "../vue.js";
import { api } from "../api.js";

export function useTodos() {
  const todoData = ref(null);
  const todosLoading = ref(false);
  const todoTab = ref("list");
  const todoFilter = ref("open"); // open=待处理 / done=已完成，避免已完成项占满主清单
  const todoBusy = ref("");       // 正在提交的 todo id，防连点

  const completeDialog = ref(false);
  const completeForm = reactive({ id: "", title: "", result: "" });
  const reopenDialog = ref(false);
  const reopenForm = reactive({ id: "", title: "", reason: "" });

  const todoItems = computed(() => (todoData.value || {}).items || []);
  const todoGroups = computed(() => (todoData.value || {}).groups || []);
  const todoSummary = computed(() => (todoData.value || {}).summary || { total: 0, critical: 0, warning: 0, info: 0 });
  const todoErrors = computed(() => (todoData.value || {}).errors || []);

  const stateOf = (t) => (t && t.task_state) || null;
  const isDone = (t) => (stateOf(t) || {}).status === "done";
  const isClaimed = (t) => (stateOf(t) || {}).status === "claimed";
  // 已完成的任务从主清单移出，只在「已完成」筛选里看
  const visibleTodoItems = computed(() =>
    todoItems.value.filter((t) => (todoFilter.value === "done" ? isDone(t) : !isDone(t))));
  const doneCount = computed(() => todoItems.value.filter(isDone).length);
  const openCount = computed(() => todoItems.value.length - doneCount.value);

  async function loadTodos() {
    todosLoading.value = true;
    try {
      todoData.value = await api("/api/admin/todos");
    } catch (e) {
      todoData.value = { ok: false, items: [], groups: [], summary: {}, errors: [{ source: "todos", error: e.message }] };
    } finally {
      todosLoading.value = false;
    }
  }

  /* ---------- 任务闭环（UI-2A） ---------- */
  async function _submit(todoId, path, body, okMsg) {
    if (todoBusy.value) return false;
    todoBusy.value = todoId;
    try {
      await api(`/api/admin/todos/${encodeURIComponent(todoId)}/${path}`, {
        method: "POST", body: JSON.stringify(body || {}),
      });
      ElMessage.success(okMsg);
      await loadTodos();
      if (_refreshOverview) await _refreshOverview();
      return true;
    } catch (e) {
      ElMessage.error(e.message);
      return false;
    } finally {
      todoBusy.value = "";
    }
  }

  function claimTodo(t) {
    // 认领人固定取登录态（assignee 留空由后端兜底为当前操作人），避免「代认领」
    return _submit(t.id, "claim", { assignee: "" }, "已认领，这条现在算你的");
  }

  function openComplete(t) {
    completeForm.id = t.id;
    completeForm.title = t.title;
    completeForm.result = "";
    completeDialog.value = true;
  }

  async function submitComplete() {
    if (!completeForm.result.trim()) { ElMessage.warning("请填写处理结果，否则等于没留痕"); return; }
    const ok = await _submit(completeForm.id, "complete", { result: completeForm.result.trim() }, "已标记完成");
    if (ok) completeDialog.value = false;
  }

  function openReopen(t) {
    reopenForm.id = t.id;
    reopenForm.title = t.title;
    reopenForm.reason = "";
    reopenDialog.value = true;
  }

  async function submitReopen() {
    if (!reopenForm.reason.trim()) { ElMessage.warning("请填写退回原因"); return; }
    const ok = await _submit(reopenForm.id, "reopen", { reason: reopenForm.reason.trim() }, "已退回");
    if (ok) reopenDialog.value = false;
  }

  let _refreshOverview = null;
  function bindOverview(fn) { _refreshOverview = fn; }

  function todoTag(level) {
    return { error: "danger", warning: "warning", info: "info" }[level] || "info";
  }
  function todoLabel(level) {
    return { error: "阻断", warning: "待办", info: "说明" }[level] || "说明";
  }
  function todoStateLabel(s) {
    return { open: "待认领", claimed: "处理中", done: "已完成", reopened: "已退回" }[s] || "待认领";
  }
  function todoStateTag(s) {
    return { open: "info", claimed: "warning", done: "success", reopened: "warning" }[s] || "info";
  }

  return {
    todoData, todosLoading, todoTab, todoFilter, todoBusy,
    todoItems, visibleTodoItems, todoGroups, todoSummary, todoErrors, doneCount, openCount,
    completeDialog, completeForm, reopenDialog, reopenForm,
    stateOf, isDone, isClaimed, todoStateLabel, todoStateTag,
    loadTodos, claimTodo, openComplete, submitComplete, openReopen, submitReopen, bindOverview,
    todoTag, todoLabel,
  };
}
