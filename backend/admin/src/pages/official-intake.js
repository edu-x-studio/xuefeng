// 官方原表落库：考试院 CSV/JSON 原表，来源必填、校验不过整行拒收、逐文件留痕
import { ref, reactive, computed, ElMessage } from "../vue.js";
import { api, apiUpload } from "../api.js";

export function useOfficialIntake() {
  const officialStatus = ref(null);
  const officialSources = ref(null);
  const officialReport = ref(null);
  const officialLoading = ref(false);
  const officialFile = ref(null);
  const officialFileName = ref("");
  const officialForm = reactive({
    source_url: "", source_org: "", year: 2024,
    province: "", subject: "物理类", dry_run: true,
  });

  const officialSourceValid = computed(() => /^https?:\/\//.test(officialForm.source_url || ""));

  const officialText = computed(() => {
    const r = officialReport.value;
    if (!r) return "";
    const base = `可落库 ${r.accepted} 行 / 拒收 ${r.rejected} 行（共 ${r.total} 行）`;
    if (r.dry_run) return base;
    return `${base}；新增 ${r.inserted} / 更新 ${r.updated} / 未变 ${r.unchanged}`;
  });

  function onOfficialFileChange(file) {
    officialFile.value = file.raw || file;
    officialFileName.value = file.name || (file.raw && file.raw.name) || "";
    officialReport.value = null;
  }

  function clearOfficialFile() {
    officialFile.value = null;
    officialFileName.value = "";
    officialReport.value = null;
  }

  async function loadOfficialStatus() {
    try {
      officialStatus.value = await api("/api/admin/school-lines/official-status");
    } catch (_) { /* 未登录/无权限时静默 */ }
  }

  async function loadOfficialSources() {
    try {
      officialSources.value = await api("/api/admin/school-lines/official-sources");
    } catch (_) { /* 未登录/无权限时静默 */ }
  }

  async function submitOfficial() {
    if (!officialFile.value) { ElMessage.warning("请先选择 CSV / JSON 原表"); return; }
    if (!/^https?:\/\//.test(officialForm.source_url || "")) {
      ElMessage.warning("官方数据必须填写来源链接（省考试院原表地址）");
      return;
    }
    officialLoading.value = true;
    try {
      const fd = new FormData();
      fd.append("file", officialFile.value, officialFileName.value || "official.csv");
      fd.append("year", String(officialForm.year));
      fd.append("province", officialForm.province || "");
      fd.append("subject", officialForm.subject || "");
      fd.append("source_url", officialForm.source_url || "");
      fd.append("source_org", officialForm.source_org || "");
      fd.append("dry_run", officialForm.dry_run ? "true" : "false");
      const data = await apiUpload("/api/admin/school-lines/import-official-file", fd);
      officialReport.value = data;
      ElMessage.success(data.dry_run
        ? "预览完成；确认无误后点「确认写库」"
        : `已写库：新增 ${data.inserted} / 更新 ${data.updated}`);
      await Promise.all([loadOfficialStatus(), loadOfficialSources()]);
    } catch (e) {
      ElMessage.error(e.message);
    } finally {
      officialLoading.value = false;
    }
  }

  return {
    officialStatus, officialReport, officialLoading, officialForm, officialFileName,
    officialSourceValid, officialText, onOfficialFileChange, clearOfficialFile, submitOfficial,
    loadOfficialStatus, officialSources, loadOfficialSources,
  };
}
