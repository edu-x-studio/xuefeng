// 数据字典（施工图批次 1）：6 类 26 项枚举/常量统一视图。
// 值从权威源/源码常量实时读取；代码级常量只读展示（不留假编辑按钮），
// 有权威源 namespace 支撑的项复用 ground-rules 写入并记 data_changes 审计。
import { ref, computed, ElMessage, ElMessageBox } from "../vue.js";
import { api } from "../api.js";

export function useDictionary() {
  const groups = ref([]);          // 6 类
  const loading = ref(false);
  const activeGroup = ref("");     // 当前分类 key
  const totalItems = ref(0);

  const current = computed(() => groups.value.find((g) => g.group === activeGroup.value) || null);
  const currentItems = computed(() => (current.value && current.value.items) || []);

  async function load() {
    loading.value = true;
    try {
      const data = await api("/api/admin/dictionary");
      groups.value = data.groups || [];
      totalItems.value = data.total_items || 0;
      if (!activeGroup.value && groups.value.length) activeGroup.value = groups.value[0].group;
    } catch (e) { /* 未登录时静默 */ }
    finally { loading.value = false; }
  }

  function pick(key) { activeGroup.value = key; }

  // 编辑可编辑项：读该 namespace 的 ground-rule 文档，弹 JSON 编辑，保存走 POST + 审计。
  async function editItem(item) {
    if (!item.editable || !item.namespace) {
      ElMessage.info("该项为代码级常量/派生展示，只读；来源：" + (item.source || "—"));
      return;
    }
    let payload0 = {};
    try {
      const detail = await api(`/api/admin/ground-rules/${encodeURIComponent(item.namespace)}`);
      payload0 = detail.payload || {};
    } catch (e) {
      // 未落库（404）：允许从空文档开始首次写入；ground-rules POST 会建库
      if (!/404|尚未落库|未知/.test(e.message || "")) { ElMessage.error(e.message); return; }
    }
    let text;
    try { text = await ElMessageBox.prompt(
      `编辑「${item.name}」所属权威源 ${item.namespace}（JSON）。保存后写入权威库并留审计。`,
      "编辑字典项", {
        inputType: "textarea",
        inputValue: JSON.stringify(payload0, null, 2),
        inputPlaceholder: "JSON 文档",
        confirmButtonText: "确认写库", cancelButtonText: "取消",
      });
    } catch (_) { return; }
    let payload;
    try { payload = JSON.parse(text.value); }
    catch (e) { ElMessage.error("JSON 格式有误，未写入"); return; }
    try {
      const r = await api(`/api/admin/ground-rules/${encodeURIComponent(item.namespace)}`, {
        method: "POST",
        body: JSON.stringify({ payload, reason: `数据字典编辑：${item.key}` }),
      });
      if (r && r.ok) { ElMessage.success("已写入权威库并留审计"); await load(); }
      else ElMessage.error((r && r.detail) || "保存失败");
    } catch (e) { ElMessage.error(e.message); }
  }

  return { groups, loading, activeGroup, totalItems, current, currentItems, load, pick, editItem };
}
