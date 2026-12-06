// 投档线导入：普通 CSV/XLSX 上传、导入报告、自托管种子一键落库
import { ref, reactive, computed, ElMessage } from "../vue.js";
import { api, apiUpload } from "../api.js";

export function useSchoolLines() {
  const intakeTab = ref("upload");

  const lineForm = reactive({
    year: new Date().getFullYear() - 1, province: "河南", subject: "物理类",
    source_url: "", mode: "merge", dry_run: true,
  });
  const lineFile = ref(null);
  const lineFileName = ref("");
  const lineReport = ref(null);
  const lineLoading = ref(false);
  const lineCoverage = ref(null);

  function onLineFileChange(file) {
    lineFile.value = file.raw || file;
    lineFileName.value = file.name || (file.raw && file.raw.name) || "";
    lineReport.value = null;
  }

  function clearLineFile() {
    lineFile.value = null;
    lineFileName.value = "";
    lineReport.value = null;
  }

  async function loadLineCoverage() {
    try {
      lineCoverage.value = await api("/api/admin/school-lines/coverage");
    } catch (_) { /* 未登录/无权限时静默 */ }
  }

  async function submitLines() {
    if (!lineFile.value) { ElMessage.warning("请先选择 CSV / XLSX 文件"); return; }
    lineLoading.value = true;
    try {
      const fd = new FormData();
      fd.append("file", lineFile.value, lineFileName.value || "upload.csv");
      fd.append("year", String(lineForm.year));
      fd.append("province", lineForm.province);
      fd.append("subject", lineForm.subject);
      fd.append("source_url", lineForm.source_url || "");
      fd.append("mode", lineForm.mode);
      fd.append("dry_run", lineForm.dry_run ? "true" : "false");
      const data = await apiUpload("/api/admin/school-lines/import", fd);
      lineReport.value = data;
      ElMessage.success(data.dry_run
        ? "预览完成，确认无误后点「确认写库」"
        : `已写库：新增 ${data.inserted} / 更新 ${data.updated} / 删除 ${data.deleted}`);
      if (!data.dry_run) await loadLineCoverage();
    } catch (e) {
      ElMessage.error(e.message);
    } finally {
      lineLoading.value = false;
    }
  }

  const seedStatus = ref(null);
  const seedReport = ref(null);
  const seedLoading = ref(false);
  const seedText = computed(() => {
    const r = seedReport.value;
    if (!r) return "";
    if (r.dry_run) {
      return `可落库 ${r.estimated.available} 行（真实抓取）+ ${r.official.available} 行（官方）`;
    }
    return `新增 ${r.inserted} / 更新 ${r.updated} / 未变 ${r.unchanged}`;
  });

  async function loadSeedStatus() {
    try {
      seedStatus.value = await api("/api/admin/school-lines/seed-status");
    } catch (_) { /* 未登录/无权限时静默 */ }
  }

  async function runSeedImport() {
    seedLoading.value = true;
    try {
      const data = await api("/api/admin/school-lines/import-seed", {
        method: "POST",
        body: JSON.stringify({ dry_run: false, include: ["estimated", "official"] }),
      });
      seedReport.value = data;
      ElMessage.success(`已写库：新增 ${data.inserted} / 更新 ${data.updated} / 未变 ${data.unchanged}`);
      await Promise.all([loadLineCoverage(), loadSeedStatus()]);
    } catch (e) {
      ElMessage.error(e.message || "落库失败");
    } finally {
      seedLoading.value = false;
    }
  }

  return {
    intakeTab,
    lineForm, lineFile, lineFileName, lineReport, lineLoading, lineCoverage,
    onLineFileChange, clearLineFile, submitLines, loadLineCoverage,
    seedStatus, seedReport, seedLoading, seedText, loadSeedStatus, runSeedImport,
  };
}
