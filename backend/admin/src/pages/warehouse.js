// 落库状态审计（L0–L4）：DB 副本 vs JSON 真源行数对比
import { ref } from "../vue.js";
import { api } from "../api.js";

export function useWarehouse() {
  const warehouse = ref(null);
  const warehouseLoading = ref(false);

  const warehouseUnits = () => (warehouse.value || {}).units || [];
  const warehouseSummary = () => (warehouse.value || {}).summary || {};

  // 名字带前缀：模板里已有版本页的 statusLabel，同名会被后展开的那个覆盖（曾导致状态显示 published 原文）
  const warehouseStatusLabel = (s) => ({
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
    warehouseStatusLabel, loadWarehouse,
  };
}
