// 系统视图：运行时健康 + 操作审计聚合（批3）
import { ref } from '../vue.js';
import { api } from '../api.js';

export function useSystem() {
  const health = ref(null);
  const audit = ref(null);
  const loading = ref(false);

  async function loadHealth() {
    try {
      const r = await api('/api/admin/health');
      health.value = r.health || null;
    } catch (e) { /* 静默 */ }
  }

  async function loadAudit() {
    loading.value = true;
    try {
      audit.value = await api('/api/admin/audit-actions?limit=30');
    } catch (e) { /* 静默 */ }
    finally { loading.value = false; }
  }

  async function loadAll() {
    await Promise.all([loadHealth(), loadAudit()]);
  }

  function uptime(seconds) {
    if (!seconds && seconds !== 0) return '—';
    const h = Math.floor(seconds / 3600);
    const m = Math.floor((seconds % 3600) / 60);
    return `${h}小时${m}分`;
  }

  return { health, audit, loading, loadHealth, loadAudit, loadAll, uptime };
}
