// 地基体检：九类地基覆盖 + 采集进度 + 数据血统入口
import { ref, computed } from "../vue.js";
import { api } from "../api.js";

export function useFoundationHealth() {
  const foundationTab = ref("foundation");
  const foundation = ref(null);
  const foundationLoading = ref(false);

  const foundationItems = computed(() => (foundation.value || {}).items || []);
  const foundationOk = computed(() => {
    const f = foundation.value || {};
    return `${f.ok_count || 0} / ${f.total || 0}`;
  });

  function foundationPairs(data) {
    if (!data || typeof data !== "object") return [];
    const skip = new Set(["items", "rows", "samples", "source", "note", "sources",
      "mirror_provinces", "non_general", "canonical", "fields", "contexts",
      "display", "grade_map", "data", "tiers", "fact_tiers", "compliant"]);
    const out = [];
    for (const [k, v] of Object.entries(data)) {
      if (skip.has(k) || v === null || v === undefined) continue;
      if (typeof v === "string" || typeof v === "number" || typeof v === "boolean") {
        out.push({ k, v: typeof v === "boolean" ? (v ? "是" : "否") : String(v) });
      } else if (Array.isArray(v)) {
        out.push({ k, v: `${v.length} 项` });
      } else if (typeof v === "object") {
        out.push({ k, v: `${Object.keys(v).length} 项` });
      }
    }
    return out.slice(0, 8);
  }

  async function loadFoundation() {
    foundationLoading.value = true;
    try {
      foundation.value = await api("/api/admin/foundation");
    } catch (e) { /* 未登录时静默 */ }
    finally { foundationLoading.value = false; }
  }

  return {
    foundationTab, foundation, foundationLoading, foundationItems, foundationOk,
    foundationPairs, loadFoundation,
  };
}
