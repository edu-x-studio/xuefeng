// 数据地基可见性（A0）：G0–G4 九类地基的真实覆盖
import { ref, computed } from "../vue.js";
import { api } from "../api.js";

export function useFoundation() {
  const foundation = ref(null);
  const foundationLoading = ref(false);
  const military = ref(null);
  const militaryLoading = ref(false);
  const coreFields = ref(null);
  const coreFieldsLoading = ref(false);

  const foundationItems = computed(() => (foundation.value || {}).items || []);
  const foundationOk = computed(() => {
    const f = foundation.value || {};
    return `${f.ok_count || 0} / ${f.total || 0}`;
  });
  const militaryRows = computed(() => (military.value || {}).military || []);

  // 把 coverage 数据拍平成若干「标签→值」对，供卡片展示；跳过复杂嵌套对象。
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
        const inner = Object.keys(v).length;
        out.push({ k, v: `${inner} 项` });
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

  async function loadMilitary() {
    militaryLoading.value = true;
    try {
      military.value = await api("/api/admin/military");
    } catch (e) { /* 未登录时静默 */ }
    finally { militaryLoading.value = false; }
  }

  async function loadCoreFields() {
    coreFieldsLoading.value = true;
    try {
      coreFields.value = await api("/api/admin/core-fields");
    } catch (e) { /* 未登录时静默 */ }
    finally { coreFieldsLoading.value = false; }
  }

  return {
    foundation, foundationLoading, foundationItems, foundationOk, foundationPairs, loadFoundation,
    military, militaryLoading, militaryRows, loadMilitary,
    coreFields, coreFieldsLoading, loadCoreFields,
  };
}
