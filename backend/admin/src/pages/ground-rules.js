// 地基口径管理（D4）：考试院/特招/批次/志愿数/省控线等口径的查看与维护
// 数据读写走权威表（authoritative_docs），并记 data_changes 审计。
import { ref, ElMessage } from "../vue.js";
import { api } from "../api.js";

export function useGroundRules() {
  const rules = ref([]);
  const rulesLoading = ref(false);
  const activeNs = ref("");
  const ruleDetail = ref(null);
  const ruleText = ref("");
  const ruleReason = ref("");
  const ruleBusy = ref(false);

  async function loadRules() {
    rulesLoading.value = true;
    try {
      const data = await api("/api/admin/ground-rules");
      rules.value = data.rows || [];
      if (!activeNs.value && rules.value.length) await openRule(rules.value[0].namespace);
    } catch (e) { /* 未登录时静默 */ }
    finally { rulesLoading.value = false; }
  }

  async function openRule(ns) {
    activeNs.value = ns;
    ruleDetail.value = null;
    ruleText.value = "";
    ruleReason.value = "";
    try {
      const data = await api(`/api/admin/ground-rules/${encodeURIComponent(ns)}`);
      ruleDetail.value = data;
      ruleText.value = JSON.stringify(data.payload, null, 2);
    } catch (e) { ElMessage.error(e.message); }
  }

  async function saveRule() {
    if (!activeNs.value) return;
    let payload;
    try {
      payload = JSON.parse(ruleText.value);
    } catch (e) {
      ElMessage.error("JSON 格式有误，请先修正");
      return;
    }
    ruleBusy.value = true;
    try {
      const r = await api(`/api/admin/ground-rules/${encodeURIComponent(activeNs.value)}`, {
        method: "POST",
        body: JSON.stringify({ payload, reason: ruleReason.value }),
      });
      if (r && r.ok) {
        ElMessage.success("已保存并写库（含审计轨迹）");
        await loadRules();
        await openRule(activeNs.value);
      } else {
        ElMessage.error((r && r.detail) || "保存失败");
      }
    } catch (e) { ElMessage.error(e.message); }
    finally { ruleBusy.value = false; }
  }

  return {
    rules, rulesLoading, activeNs, ruleDetail, ruleText, ruleReason, ruleBusy,
    loadRules, openRule, saveRule,
  };
}
