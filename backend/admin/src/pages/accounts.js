// 账号管理与登录审计：账号生命周期（G11-B2）+ 最近登录（成功/失败/锁定）
import { ref, reactive, computed } from "../vue.js";
import { api } from "../api.js";
import { ElMessage, ElMessageBox } from "../vue.js";

export function useAccounts() {
  const accounts = ref(null);
  const accountsLoading = ref(false);
  const attempts = ref([]);
  const attemptsLoading = ref(false);
  const showCreate = ref(false);
  const creating = ref(false);
  const createForm = reactive({ username: "", password: "", role: "operator" });
  const ROLE_OPTIONS = [
    { value: "admin", label: "超级管理员" },
    { value: "data_officer", label: "数据员" },
    { value: "operator", label: "运营" },
    { value: "auditor", label: "只读审计" },
  ];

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

  async function createAccount() {
    if (!createForm.username || createForm.password.length < 8) {
      ElMessage.warning("账号不能为空，密码至少 8 位");
      return;
    }
    creating.value = true;
    try {
      await api("/api/admin/accounts", { method: "POST", body: JSON.stringify({
        username: createForm.username, password: createForm.password, role: createForm.role,
      }) });
      ElMessage.success("账号已创建，首次登录需修改密码");
      showCreate.value = false;
      createForm.username = ""; createForm.password = "";
      await loadAccounts();
    } catch (e) { ElMessage.error(e.message); }
    finally { creating.value = false; }
  }

  async function toggleActive(row) {
    const action = row.active ? "停用" : "启用";
    try {
      await ElMessageBox.confirm(`确认${action}账号「${row.username}」？${row.active ? "停用后其存量登录令牌立即失效。" : ""}`, "提示", { type: "warning" });
    } catch (e) { return; }
    try {
      await api(`/api/admin/accounts/${row.id}`, { method: "PATCH", body: JSON.stringify({ active: !row.active }) });
      ElMessage.success(`已${action}`);
      await loadAccounts();
    } catch (e) { ElMessage.error(e.message); }
  }

  async function changeRole(row) {
    let role;
    try {
      const { value } = await ElMessageBox.prompt(
        `输入新角色（admin / data_officer / operator / auditor）`, `修改「${row.username}」角色`,
        { inputValue: row.role, confirmButtonText: "确定", cancelButtonText: "取消" },
      );
      role = (value || "").trim();
    } catch (e) { return; }
    if (!["admin", "data_officer", "operator", "auditor"].includes(role)) {
      ElMessage.warning("角色名不合法"); return;
    }
    try {
      await api(`/api/admin/accounts/${row.id}`, { method: "PATCH", body: JSON.stringify({ role }) });
      ElMessage.success("角色已更新"); await loadAccounts();
    } catch (e) { ElMessage.error(e.message); }
  }

  async function resetPassword(row) {
    let pwd;
    try {
      const { value } = await ElMessageBox.prompt(
        "输入新密码（至少 8 位），该账号旧令牌立即失效并被强制改密", `重置「${row.username}」密码`,
        { inputType: "password", confirmButtonText: "确定", cancelButtonText: "取消" },
      );
      pwd = value || "";
    } catch (e) { return; }
    if (pwd.length < 8) { ElMessage.warning("密码至少 8 位"); return; }
    try {
      await api(`/api/admin/accounts/${row.id}/reset-password`, { method: "POST", body: JSON.stringify({ password: pwd }) });
      ElMessage.success("密码已重置"); await loadAccounts();
    } catch (e) { ElMessage.error(e.message); }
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
  // UI1：登录原因也翻成中文，不把 bad_credentials 这类内部值印在界面上
  const ATTEMPT_REASON = {
    ok: "正常", bad_credentials: "账号或密码错误", locked: "失败次数过多已锁定",
    rate_limited: "请求过于频繁", inactive: "账号已停用", token_expired: "登录已过期",
  };
  function attemptLabel(row) {
    if (row.success) return "成功";
    return ATTEMPT_REASON[row.reason] || "失败";
  }
  function attemptReason(row) {
    if (row.success) return "—";
    return ATTEMPT_REASON[row.reason] || row.reason || "—";
  }

  return {
    accounts, accountsLoading, accountRows, loadAccounts,
    attempts, attemptsLoading, attemptRows, loadLoginAttempts,
    reload, roleTag, roleLabel, attemptTag, attemptLabel, attemptReason,
    showCreate, creating, createForm, ROLE_OPTIONS,
    createAccount, toggleActive, changeRole, resetPassword,
  };
}
