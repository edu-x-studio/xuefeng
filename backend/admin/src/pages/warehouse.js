// 落库状态审计（L0–L4）：DB 副本 vs JSON 真源行数对比
import { ref } from "../vue.js";
import { api } from "../api.js";

export function useWarehouse() {
  const warehouse = ref(null);
  const warehouseLoading = ref(false);

  const warehouseUnits = () => (warehouse.value || {}).units || [];
  const warehouseSummary = () => (warehouse.value || {}).summary || {};

  const statusLabel = (s) => ({
    ok: "已落库", empty: "待落库", unavailable: "不可用",
  }[s] || s || "—");

  async function loadWarehouse() {
    warehouseLoading.value = true;
    try {
      warehouse.value = await api("/api/admin/warehouse");
    } catch (e) { /* 未登录时静默 */ }
    finally { warehouseLoading.value = false; }
  }

  return {
    warehouse, warehouseLoading, warehouseUnits, warehouseSummary,
    statusLabel, loadWarehouse,
  };
}
