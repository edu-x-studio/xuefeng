// 数据血统：字段级来源与口径（只读）
import { ref } from "../vue.js";
import { api } from "../api.js";

export function useLineage() {
  const lineage = ref(null);
  const lineageLoading = ref(false);

  async function loadLineage() {
    lineageLoading.value = true;
    try {
      lineage.value = await api("/api/data-lineage");
    } catch (e) { /* 静默 */ }
    finally { lineageLoading.value = false; }
  }

  return { lineage, lineageLoading, loadLineage };
}
