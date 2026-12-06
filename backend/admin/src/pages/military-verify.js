// 军校核验：三源证据矩阵 + 录取分核验与补录
import { ref, computed } from "../vue.js";
import { api } from "../api.js";

export function useMilitaryVerify() {
  const militaryTab = ref("evidence");

  const military = ref(null);
  const militaryLoading = ref(false);
  const militaryRows = computed(() => (military.value || {}).military_legacy || (military.value || {}).military || []);
  const matrixRows = computed(() => (military.value || {}).military || []);
  const matrixSources = computed(() => (military.value || {}).sources || []);
  const matrixSummary = computed(() => (military.value || {}).summary || {});

  const milPatchForm = ref({ code: "", add_link: "", url: "", role: "S_WX", winner_source_id: "", reason: "" });
  const milPatchBusy = ref(false);
  const milDialogVisible = ref(false);

  async function loadMilitary() {
    militaryLoading.value = true;
    try {
      military.value = await api("/api/admin/military");
    } catch (e) { /* 未登录时静默 */ }
    finally { militaryLoading.value = false; }
  }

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

  const milScores = ref(null);
  const milScoresLoading = ref(false);
  const scoreForm = ref({
    code: "MIL_NUDT", year: new Date().getFullYear(), province: "", candidate_type: "生长军官学员",
    subject_combo: "", max_score: 0, avg_score: 0, min_score: 0, control_line: 0,
    source_url: "", artifact_sha256: "",
  });
  const scoreBusy = ref(false);
  const scoreSourceValid = computed(() => /^https?:\/\//.test(scoreForm.value.source_url || ""));
  const scoreProvinces = computed(() => ((milScores.value || {}).coverage || {}).provinces || []);
  const scoreCandidateTypes = computed(() => ((milScores.value || {}).coverage || {}).candidate_types || []);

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
    militaryTab,
    military, militaryLoading, militaryRows, matrixRows, matrixSources, matrixSummary, loadMilitary,
    milPatchForm, milPatchBusy, milDialogVisible, patchMilitaryEvidence, archiveMilitary, openMilPatch,
    milScores, milScoresLoading, scoreForm, scoreBusy, scoreSourceValid, scoreProvinces, scoreCandidateTypes,
    loadMilScores, addMilScore,
  };
}
