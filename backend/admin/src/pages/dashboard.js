// 数据看板
import { ref, computed } from "../vue.js";
import { api } from "../api.js";
import { user } from "../state.js";

export function useDashboard() {
  const overview = ref(null);
  const meta = ref(null);

  const kpiCards = computed(() => {
    const k = overview.value ? overview.value.kpis : {};
    return [
      { label: "院校总数", value: k.universities || 0, unit: "所", icon: "school",
        sub: `本科 ${k.benke || 0} · 专科 ${k.zhuanke || 0}` },
      { label: "985 / 211", value: `${k.elite_985 || 0} / ${k.elite_211 || 0}`, icon: "chart",
        sub: `院校统一 ID 口径` },
      { label: "录取基线", value: k.baseline_rows || 0, unit: "行", icon: "database",
        sub: `官方 ${k.official_rows || 0} 行 · 覆盖 ${k.official_provinces || 0} 省` },
      { label: "数据地基", value: `${k.foundation_ok || 0}/${k.foundation_total || 0}`, icon: "database",
        sub: `G0–G4 九类地基正常` },
      { label: "官方资产", value: k.official_asset_types || 0, unit: "类", icon: "school",
        sub: `${k.official_asset_with_source || 0} 类带可点来源` },
      { label: "今日查询", value: k.queries_today || 0, unit: "次", icon: "list",
        sub: `近 7 天 ${k.queries_week || 0} 次 · 累计 ${k.queries_total || 0}` },
    ];
  });

  async function loadOverview() {
    overview.value = await api("/api/admin/overview");
    if (overview.value.admin && user.value) {
      user.value.must_change_password = overview.value.admin.must_change_password;
    }
  }

  async function loadMeta() {
    meta.value = await api("/api/admin/meta");
    if (meta.value.content && !user.value) user.value = { username: "admin" };
  }

  return { overview, meta, kpiCards, loadOverview, loadMeta };
}
