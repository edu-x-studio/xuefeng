// 统一实体数据加载（三视图架构·批1）
import { ref, reactive } from '../vue.js';
import { api } from '../api.js';
import { ElMessage } from '../vue.js';

export function useEntities() {
  const entities = ref([]);
  const domains = ref({});
  const rows = ref([]);
  const total = ref(0);
  const page = ref(1);
  const pages = ref(1);
  const pageSize = ref(20);
  const loading = ref(false);
  const currentKey = ref('');
  const meta = ref(null);
  const detail = ref(null);
  const detailLoading = ref(false);
  const filters = reactive({});

  async function loadEntityList() {
    try {
      // 运行时真源：actions/pk 只认后端元数据，前端 ENTITY_UI 不再重复声明。
      const data = await api('/api/admin/entities/_meta');
      domains.value = data.domains || {};
      entities.value = Object.entries(data.entities || {}).map(([key, meta]) => ({ key, ...meta }));
    } catch (e) { /* 静默 */ }
  }

  function entityMeta(key) {
    return (entities.value || []).find((e) => e.key === key) || null;
  }

  async function load(key, p = 1) {
    currentKey.value = key;
    page.value = p;
    loading.value = true;
    try {
      const qs = new URLSearchParams({ page: String(p), page_size: String(pageSize.value) });
      if (filters.q) qs.set('q', filters.q);
      Object.entries(filters).forEach(([k, v]) => {
        if (k !== 'q' && v) qs.set(k, v);
      });
      const data = await api(`/api/admin/entities/${encodeURIComponent(key)}?${qs}`);
      if (data.ok === false) {
        ElMessage.error(data.error || '加载失败');
        rows.value = []; total.value = 0;
        return;
      }
      rows.value = data.items || [];
      total.value = data.total || 0;
      pages.value = data.pages || 1;
      meta.value = { provenance: data.provenance, actions: data.actions, pk: data.pk };
    } catch (e) {
      ElMessage.error(e.message);
    } finally {
      loading.value = false;
    }
  }

  function resetFilters() {
    Object.keys(filters).forEach((k) => delete filters[k]);
  }

  async function loadDetail(key, id) {
    detailLoading.value = true;
    detail.value = null;
    try {
      detail.value = await api(`/api/admin/entities/${encodeURIComponent(key)}/${encodeURIComponent(id)}`);
    } catch (e) {
      ElMessage.error(e.message);
    } finally {
      detailLoading.value = false;
    }
  }

  async function write(key, id, payload, mode = 'edit', reason = '') {
    const path = mode === 'verify' ? 'verify' : '';
    const url = `/api/admin/entities/${encodeURIComponent(key)}/${encodeURIComponent(id)}${path ? '/' + path : ''}`;
    const res = await api(url, { method: 'POST', body: JSON.stringify({ payload, reason }) });
    return res;
  }

  return {
    entities, domains, rows, total, page, pages, pageSize, loading,
    currentKey, meta, detail, detailLoading, filters,
    loadEntityList, entityMeta, load, resetFilters, loadDetail, write,
  };
}
