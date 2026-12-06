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
  const police = ref(null);
  const policeLoading = ref(false);
  // M4c 军校录取分核验/补录
  const milScores = ref(null);
  const milScoresLoading = ref(false);
  const scoreForm = ref({ code: "MIL_NUDT", year: 2026, province: "", candidate_type: "生长军官学员",
    subject_combo: "", max_score: 0, avg_score: 0, min_score: 0, control_line: 0,
    source_url: "", artifact_sha256: "" });
  const scoreBusy = ref(false);
  // B4 数据血统详情（公开端点，同源可访问）
  const lineage = ref(null);
  const lineageLoading = ref(false);
  async function loadLineage() {
    lineageLoading.value = true;
    try {
      lineage.value = await api("/api/data-lineage");
    } catch (e) { /* 静默 */ }
    finally { lineageLoading.value = false; }
  }

  const foundationItems = computed(() => (foundation.value || {}).items || []);
  const foundationOk = computed(() => {
    const f = foundation.value || {};
    return `${f.ok_count || 0} / ${f.total || 0}`;
  });
  // 旧卡片用 legacy 行；证据矩阵用 v3 military 行
  const militaryRows = computed(() => (military.value || {}).military_legacy || (military.value || {}).military || []);
  const matrixRows = computed(() => (military.value || {}).military || []);
  const matrixSources = computed(() => (military.value || {}).sources || []);
  const matrixSummary = computed(() => (military.value || {}).summary || {});
  const policeGroups = computed(() => (police.value || {}).groups || []);

  // 证据矩阵操作：补链接 / 改裁决 winner / 触发源文件存证
  const milPatchForm = ref({ code: "", add_link: "", url: "", role: "S_WX", winner_source_id: "", reason: "" });
  const milPatchBusy = ref(false);
  const milDialogVisible = ref(false);
  async function patchMilitaryEvidence() {
    const f = milPatchForm.value;
    if (!f.code) return;
    const body = {};
    if (f.add_link) body.add_link = f.add_link;
    if (f.url) { body.url = f.url; body.role = f.role || "S_WX"; }
    if (f.winner_source_id) { body.winner_source_id = f.winner_source_id; body.reason = f.reason || ""; }
    if (!Object.keys(body).length) return;
    milPatchBusy.value = true;
    try {
      await api(`/api/admin/military/${encodeURIComponent(f.code)}/evidence`, {
        method: "POST", body: JSON.stringify(body),
      });
      milDialogVisible.value = false;
      await loadMilitary();
    } finally { milPatchBusy.value = false; }
  }
  async function archiveMilitary(code) {
    await api(`/api/admin/military/${encodeURIComponent(code)}/archive`, { method: "POST" });
  }
  function openMilPatch(code) {
    milPatchForm.value = { code, add_link: "", url: "", role: "S_WX", winner_source_id: "", reason: "" };
    milDialogVisible.value = true;
  }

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

  async function loadPolice() {
    policeLoading.value = true;
    try {
      police.value = await api("/api/admin/police");
    } catch (e) { /* 未登录时静默 */ }
    finally { policeLoading.value = false; }
  }

  async function loadMilScores() {
    milScoresLoading.value = true;
    try {
      milScores.value = await api("/api/admin/military/scores");
    } catch (e) { /* 未登录时静默 */ }
    finally { milScoresLoading.value = false; }
  }
  async function addMilScore() {
    const f = scoreForm.value;
    if (!f.source_url || !/^https?:\/\//.test(f.source_url)) return;
    scoreBusy.value = true;
    try {
      await api("/api/admin/military/scores", { method: "POST", body: JSON.stringify(f) });
      await loadMilScores();
    } finally { scoreBusy.value = false; }
  }

  return {
    foundation, foundationLoading, foundationItems, foundationOk, foundationPairs, loadFoundation,
    military, militaryLoading, militaryRows, matrixRows, matrixSources, matrixSummary, loadMilitary,
    milPatchForm, milPatchBusy, milDialogVisible, patchMilitaryEvidence, archiveMilitary, openMilPatch,
    coreFields, coreFieldsLoading, loadCoreFields,
    police, policeLoading, policeGroups, loadPolice,
    milScores, milScoresLoading, scoreForm, scoreBusy, loadMilScores, addMilScore,
    lineage, lineageLoading, loadLineage,
  };
}
