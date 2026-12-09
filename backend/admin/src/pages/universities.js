// 院校库
import { ref, reactive, computed } from "../vue.js";
import { api } from "../api.js";
import { ElMessage } from "../vue.js";

export function useUniversities() {
  const uniFilters = reactive({ q: "", province: "", level: "", tier: "", nature: "", identity: "", supervisor: "" });
  // B1：与 data_contract.SUPERVISOR_CATEGORIES 对齐的主管类别；公安身份走 identity 下拉。
  const supervisorOptions = ["教育部", "其他部委", "地方", "军校", "公安部", "司法部", "其他"];
  const identityOptions = [
    { value: "", label: "全部院校" },
    { value: "military", label: "军校" },
    { value: "police", label: "公安院校" },
    { value: "justice", label: "司法院校" },
    { value: "elite", label: "985/211" },
  ];
  // 原型身份视图 5 档 tab（与 identityOptions 对应；all 用空串）
  // T1：985·211 档与看板 KPI 同口径（115），官方精英清单 112 由 identityNote 解释，
  // 不再让同一个屏幕出现「tab 112 / 看板 115」两套数。
  const identityViews = [
    { key: "all", label: "全部", count: 0 },
    { key: "military", label: "军校", count: 0 },
    { key: "police", label: "公安", count: 0 },
    { key: "justice", label: "司法", count: 0 },
    { key: "elite", label: "985·211", count: 0 },
  ];
  const activeIdentity = ref("all");
  const identityNote = ref("");
  const uniRows = ref([]);
  const uniTotal = ref(0);
  const uniPage = ref(1);
  const uniPages = ref(1);
  const uniPageSize = 20;
  const uniLoading = ref(false);
  // UI1：当页没有任何官网时隐藏该列，避免整列「待核」占位
  const uniHasWebsite = computed(() => uniRows.value.some((r) => r && r.website));

  // 详情抽屉：按后端 relations 动态出页签（普通 4 / 军校 6 / 公安司法 5）
  const detailOpen = ref(false);
  const detail = ref(null);
  const detailLoading = ref(false);
  const detailTab = ref("base");

  async function loadIdentityCounts() {
    try {
      const d = await api("/api/admin/universities/identity-counts");
      identityViews.forEach((v) => { v.count = d[v.key] || 0; });
      identityNote.value = d.note || "";
    } catch (e) { /* 静默 */ }
  }

  function switchIdentity(v) {
    activeIdentity.value = v;
    uniFilters.identity = v === "all" ? "" : v;
    return loadUniversities(1);  // 切换身份重置页码到 1（施工图约束）
  }

  async function openDetail(code) {
    detailOpen.value = true;
    detailLoading.value = true;
    detail.value = null;
    detailTab.value = "base";
    try {
      const d = await api(`/api/admin/entities/university/${encodeURIComponent(code)}`);
      detail.value = d;
      const rels = Object.keys(d.relations || {});
      if (rels.length) detailTab.value = rels[0];
    } catch (e) { ElMessage.error(e.message); }
    finally { detailLoading.value = false; }
  }

  function closeDetail() { detailOpen.value = false; detail.value = null; }

  // 模块功能区动作分派：有真实端点的接端点并留审计；无专用端点者明确标注待开放，
  // 绝不假装成功（施工图 §3.4 纪律：不留假按钮）。
  function moduleAction(key) {
    // 军校录取分：只读权威表，当前无官方转录分 → 明确空态，不臆造
    if (key === "mil_score") {
      ElMessage.info("军校录取分当前无官方转录分，显示待核；官方原表需人工转录并经 sha256 存证后方可标官方。绝不臆造分数。");
      return;
    }
    // 有真实写端点但需指定具体院校/证据的动作，先引导选中对象
    const needsRow = ["mil_evidence", "mil_archive", "mil_alias", "police_alias", "website_check"];
    if (needsRow.includes(key)) {
      ElMessage.info("请先在列表选中目标院校后执行；该动作将写入草稿并留审计。");
      return;
    }
    // 其余（导入名单/补录/冲突裁决/分类核对/联考口径）无专用作业端点：
    // 基础口径走「数据字典/地基口径」维护，业务作业待开放。
    ElMessage.info("该动作暂无专用作业端点：口径类请到「数据字典/地基口径」维护并留审计；业务作业待开放。");
  }

  async function loadUniversities(p = 1) {
    uniPage.value = p;
    uniLoading.value = true;
    try {
      const qs = new URLSearchParams({ page: String(p), page_size: String(uniPageSize) });
      Object.entries(uniFilters).forEach(([k, v]) => { if (v) qs.set(k, v); });
      const res = await api(`/api/admin/universities?${qs}`);
      uniRows.value = res.universities;
      uniTotal.value = res.total_matched;
      uniPages.value = res.pages;
    } catch (e) {
      ElMessage.error(e.message);
    } finally {
      uniLoading.value = false;
    }
  }

  function resetUniFilters() {
    Object.keys(uniFilters).forEach((k) => (uniFilters[k] = ""));
    loadUniversities(1);
  }

  return { uniFilters, uniRows, uniTotal, uniPage, uniPages, uniPageSize, uniLoading,
    supervisorOptions, identityOptions, identityViews, activeIdentity, identityNote,
    uniHasWebsite,
    detailOpen, detail, detailLoading, detailTab,
    loadUniversities, resetUniFilters, loadIdentityCounts, switchIdentity, openDetail, closeDetail, moduleAction };
}
