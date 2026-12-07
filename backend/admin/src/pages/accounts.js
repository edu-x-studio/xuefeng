// 账号管理与登录审计：后台账号清单 + 最近登录（成功/失败/锁定）可视化
import { ref, computed } from "../vue.js";
import { api } from "../api.js";

export function useAccounts() {
  const accounts = ref(null);
  const accountsLoading = ref(false);
  const attempts = ref([]);
  const attemptsLoading = ref(false);

  const accountRows = computed(() => (accounts.value || {}).rows || []);
  const attemptRows = computed(() => (attempts.value || {}).rows || []);

  async function loadAccounts() {
    accountsLoading.value = true;
    try {
      accounts.value = await api("/api/admin/accounts");
    } catch (e) { /* 未登录/无权限时静默 */ }
    finally { accountsLoading.value = false; }
  }

  async function loadLoginAttempts() {
    attemptsLoading.value = true;
    try {
      attempts.value = await api("/api/admin/login-attempts?limit=50");
    } catch (e) { /* 未登录/无权限时静默 */ }
    finally { attemptsLoading.value = false; }
  }

  async function reload() {
    await Promise.all([loadAccounts(), loadLoginAttempts()]);
  }

  function roleTag(role) {
    return { admin: "danger", operator: "warning", data_officer: "success", auditor: "info" }[role] || "info";
  }
  // 四角色与 permissions.ROLES 对齐（施工图批次 5：角色名一致）
  function roleLabel(role) {
    return { admin: "超级管理员", operator: "运营", data_officer: "数据员", auditor: "只读审计" }[role] || role;
  }
  function attemptTag(row) {
    if (!row.success) return row.reason === "locked" ? "danger" : "warning";
    return "success";
  }
  function attemptLabel(row) {
    if (row.success) return "成功";
    return row.reason === "locked" ? "锁定" : (row.reason || "失败");
  }

  return {
    accounts, accountsLoading, accountRows, loadAccounts,
    attempts, attemptsLoading, attemptRows, loadLoginAttempts,
    reload, roleTag, roleLabel, attemptTag, attemptLabel,
  };
}
