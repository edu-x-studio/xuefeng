// 院校身份：官网核心字段 + 公安/司法院校分组核验
import { ref, computed } from "../vue.js";
import { api } from "../api.js";

export function useIdentity() {
  const coreFields = ref(null);
  const coreFieldsLoading = ref(false);
  const police = ref(null);
  const policeLoading = ref(false);

  const policeGroups = computed(() => (police.value || {}).groups || []);
  const websiteQueue = computed(() => (coreFields.value || {}).website_queue || 0);

  async function loadCoreFields() {
    coreFieldsLoading.value = true;
    try {
      coreFields.value = await api("/api/admin/core-fields");
    } catch (e) { /* 未登录时静默 */ }
    finally { coreFieldsLoading.value = false; }
  }

  async function loadPolice() {
    policeLoading.value = true;
    try {
      police.value = await api("/api/admin/police");
    } catch (e) { /* 未登录时静默 */ }
    finally { policeLoading.value = false; }
  }

  return {
    coreFields, coreFieldsLoading, websiteQueue, loadCoreFields,
    police, policeLoading, policeGroups, loadPolice,
  };
}
