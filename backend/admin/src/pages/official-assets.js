// 官方资产核验（A1）：考公/志愿数/就业/投档源四类官方数据的来源与规模
import { ref, computed } from "../vue.js";
import { api } from "../api.js";
import { ElMessage } from "../vue.js";

export function useOfficialAssets() {
  const officialAssets = ref(null);
  const officialAssetsLoading = ref(false);
  const oaBusy = ref(false);
  const oaReport = ref(null);
  // PDF 上传表单
  const oaForm = ref({ year: null, province: "", subject: "", batch: "本科批", source_url: "", source_org: "" });
  const oaFileName = ref("");

  const oaAssets = computed(() => (officialAssets.value || {}).assets || []);

  function oaTagType(a) {
    if (a.error) return "danger";
    return a.rows_with_source === a.rows && a.rows > 0 ? "success" : "warning";
  }

  async function loadOfficialAssets() {
    officialAssetsLoading.value = true;
    try {
      officialAssets.value = await api("/api/admin/official-assets");
    } catch (e) { /* 未登录时静默 */ }
    finally { officialAssetsLoading.value = false; }
  }

  function onOaFile(e) {
    const f = e && e.target && e.target.files && e.target.files[0];
    if (!f) return;
    oaForm.value.__file = f;
    oaFileName.value = f.name;
  }

  // 上传 PDF/ZIP：默认 dry_run 只预览；commit=true 才落库
  async function uploadOfficialPdf(commit = false) {
    const f = oaForm.value.__file;
    if (!f) { ElMessage.warning("请先选择 PDF/ZIP 文件"); return; }
    if (!oaForm.value.source_url) { ElMessage.warning("请填写考试院来源链接"); return; }
    oaBusy.value = true;
    oaReport.value = null;
    try {
      const fd = new FormData();
      fd.append("file", f);
      fd.append("year", String(oaForm.value.year || ""));
      fd.append("province", oaForm.value.province || "");
      fd.append("subject", oaForm.value.subject || "");
      fd.append("batch", oaForm.value.batch || "本科批");
      fd.append("source_url", oaForm.value.source_url || "");
      fd.append("source_org", oaForm.value.source_org || "");
      fd.append("dry_run", commit ? "false" : "true");
      const r = await api("/api/admin/school-lines/import-pdf", { method: "POST", body: fd });
      oaReport.value = r;
      ElMessage.success(commit
        ? `已落库：新增 ${r.inserted || 0} / 更新 ${r.updated || 0} 行`
        : `预览完成：可落库 ${r.accepted || 0} / 解析 ${r.parsed || 0} 行（未写库）`);
    } catch (e) { ElMessage.error(e.message); }
    finally { oaBusy.value = false; }
  }

  return {
    officialAssets, officialAssetsLoading, oaAssets, oaTagType,
    oaForm, oaFileName, oaBusy, oaReport, onOaFile, uploadOfficialPdf,
    loadOfficialAssets,
  };
}
