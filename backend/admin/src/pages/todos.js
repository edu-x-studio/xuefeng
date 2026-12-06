// 今日待办：把地基/身份/源文件/军校/同步/资产缺口收口到一个入口
import { ref, computed } from "../vue.js";
import { api } from "../api.js";

export function useTodos() {
  const todoData = ref(null);
  const todosLoading = ref(false);
  const todoTab = ref("list");

  const todoItems = computed(() => (todoData.value || {}).items || []);
  const todoGroups = computed(() => (todoData.value || {}).groups || []);
  const todoSummary = computed(() => (todoData.value || {}).summary || { total: 0, critical: 0, warning: 0, info: 0 });
  const todoErrors = computed(() => (todoData.value || {}).errors || []);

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

  function todoTag(level) {
    return { error: "danger", warning: "warning", info: "info" }[level] || "info";
  }
  function todoLabel(level) {
    return { error: "阻断", warning: "待办", info: "说明" }[level] || "说明";
  }

  return {
    todoData, todosLoading, todoTab, todoItems, todoGroups, todoSummary, todoErrors,
    loadTodos, todoTag, todoLabel,
  };
}
