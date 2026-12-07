// 采集草稿关系（B5 端点的前端封装）
import { ref } from '../vue.js';
import { api, apiUpload } from '../api.js';

export function useDrafts() {
  const drafts = ref([]);
  const report = ref(null);
  const loading = ref(false);

  // 第一步预览：只解析匹配，不写库
  async function preview(file, { year, province, subject, source_url }) {
    loading.value = true;
    report.value = null;
    try {
      const fd = new FormData();
      fd.append('file', file);
      if (year) fd.append('year', String(year));
      if (province) fd.append('province', province);
      if (subject) fd.append('subject', subject);
      if (source_url) fd.append('source_url', source_url);
      report.value = await apiUpload('/api/admin/drafts/preview', fd);
      return report.value;
    } finally {
      loading.value = false;
    }
  }

  // 生成草稿
  async function create(items, entity_key = 'school_line', source_url = '', source_tier = '') {
    return api('/api/admin/drafts', {
      method: 'POST',
      body: JSON.stringify({ items, entity_key, source_url, source_tier }),
    });
  }

  async function list(entity_key = '', entity_id = '', status = 'draft') {
    const qs = new URLSearchParams({ entity_key, entity_id, status });
    const data = await api(`/api/admin/drafts?${qs}`);
    drafts.value = data.items || [];
    return drafts.value;
  }

  async function confirm(id, reason = '') {
    return api(`/api/admin/drafts/${id}/confirm`, { method: 'POST', body: JSON.stringify({ reason }) });
  }

  async function reject(id, reason = '') {
    return api(`/api/admin/drafts/${id}/reject`, { method: 'POST', body: JSON.stringify({ reason }) });
  }

  return { drafts, report, loading, preview, create, list, confirm, reject };
}
