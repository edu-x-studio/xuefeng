// 专业库管理（D3）：212 专业官方代码、映射类型、待核补码（写权威表 + 审计）
import { ref, computed, ElMessage } from "../vue.js";
import { api } from "../api.js";

export function useMajors() {
  const majorsData = ref(null);
  const majorsLoading = ref(false);
  const majorsOnlyPending = ref(false);
  const majorsKeyword = ref("");
  const codeDraft = ref({ name: "", codes: "", mapping_type: "", reason: "" });
  const codeBusy = ref(false);

  const majorsRows = computed(() => {
    let rows = (majorsData.value || {}).rows || [];
    if (majorsOnlyPending.value) rows = rows.filter((r) => r.needs_verification);
    const kw = (majorsKeyword.value || "").trim();
    if (kw) rows = rows.filter((r) => r.name.includes(kw) || (r.codes || []).some((c) => c.includes(kw)));
    return rows;
  });
  const majorsCoverage = computed(() => (majorsData.value || {}).coverage || {});
  const majorsPending = computed(() => majorsRows.value.filter((r) => r.needs_verification).length);

  const typeLabel = (t) => ({
    standard: "官方专业码", category: "专业类码", group: "合并多码",
    variant: "口径变体", special: "特殊招生", vocational: "高职待核", unmapped: "待核",
  }[t] || t || "—");

  async function loadMajors() {
    majorsLoading.value = true;
    try {
      majorsData.value = await api("/api/admin/majors");
    } catch (e) { /* 未登录时静默 */ }
    finally { majorsLoading.value = false; }
  }

  function openCode(row) {
    codeDraft.value = {
      name: row.name,
      codes: (row.codes || []).join(","),
      mapping_type: row.mapping_type || "",
      reason: "",
    };
  }

  async function patchMajorCode() {
    const d = codeDraft.value;
    if (!d.name) return;
    const codes = (d.codes || "").split(/[,，\s]+/).filter(Boolean);
    if (!codes.length && !d.needs_verification) {
      ElMessage.warning("请填写官方代码，或保持待核状态");
      return;
    }
    codeBusy.value = true;
    try {
      const r = await api(`/api/admin/majors/${encodeURIComponent(d.name)}/code`, {
        method: "POST",
        body: JSON.stringify({ codes, mapping_type: d.mapping_type, reason: d.reason }),
      });
      if (r && r.ok) {
        ElMessage.success(`已补码并写库：${d.name}`);
        codeDraft.value = { name: "", codes: "", mapping_type: "", reason: "" };
        await loadMajors();
      } else {
        ElMessage.error((r && r.detail) || "补码失败");
      }
    } catch (e) { ElMessage.error(e.message); }
    finally { codeBusy.value = false; }
  }

  return {
    majorsData, majorsLoading, majorsOnlyPending, majorsKeyword, codeDraft, codeBusy,
    majorsRows, majorsCoverage, majorsPending, typeLabel,
    loadMajors, openCode, patchMajorCode,
  };
}
