// 统一实体编辑器（三态：filter/list/detail）—— 唯一 CRUD UI。
// 按 ENTITY_UI[key] 渲染列/筛选/操作；血统徽标统一；写操作二次确认。
import { defineComponent, ref, computed, watch } from '../vue.js';
import { ElMessage, ElMessageBox } from '../vue.js';
import { api } from '../api.js';
import { ENTITY_UI, ACTION_LABEL } from '../registry/entities.js';
import { useEntities } from '../composables/useEntities.js';
import { ImportWizard } from './ImportWizard.js';
import { useDrafts } from '../composables/useDrafts.js';

export const EntityEditor = defineComponent({
  name: 'EntityEditor',
  props: {
    entityKey: { type: String, default: '' },
    // 来自待办「去处理」的预置筛选条件
    presetFilters: { type: Object, default: () => ({}) },
    // B13-R：标题自明身份（工作台名 · 当前 Tab），由调用方经 heading prop 注入
    heading: { type: String, default: '数据维护' },
  },
  emits: ['navigate'],
  components: { ImportWizard },
  setup(props, { emit }) {
    const E = useEntities();

    const selected = ref(props.entityKey || 'university');
    const ui = computed(() => ENTITY_UI[selected.value] || { columns: [], filters: [], actions: [] });
    const detailVisible = ref(false);
    const editVisible = ref(false);
    const editPayload = ref('{}');
    const editReason = ref('');
    const editMode = ref('edit');
    const editTargetId = ref('');
    const activeRelTab = ref('base');   // 详情关联数据 Tab
    const draftRows = ref([]);          // 采集草稿待核区（B6 注入）
    const importVisible = ref(false);   // 批量导入向导
    const D = useDrafts();              // B7：草稿核验

    // B7：确认官方 → 端点硬校验血统 → 写正式关系 + 审计 → 从待核区移除
    async function confirmDraft(row) {
      if (!row.id) { ElMessage.warning('草稿尚未落库，无法确认'); return; }
      const res = await D.confirm(row.id, '详情待核区确认');
      if (!res.ok) { ElMessage.error(res.error || '确认失败'); return; }
      ElMessage.success('已确认转正式关系，变更已记入审计');
      draftRows.value = draftRows.value.filter(x => x.id !== row.id);
      if (detailVisible.value && E.detail.value?.id) {
        await E.loadDetail(selected.value, String(E.detail.value.id));
      }
    }

    // B6：向导生成草稿 → 跳当前对象详情的关联 Tab，注入待核行
    function gotoUniversity(name) {
      // 去补院校：通知外层跳到院校库并预填校名；同时给出可见反馈
      window.dispatchEvent(new CustomEvent('xuefeng-goto-university', { detail: name }));
      ElMessage.info(`请在院校库补录「${name}」后重新导入`);
    }

    function onGenerated(payload) {
      draftRows.value = (payload.items || []).map(r => ({
        relation: '招生', target: `${r.province}·${r.year}`,
        attr: `${r.min_score}/位次${r.min_rank}`,
        source: r.source_url || '官方原表', id: null,
      }));
      // 生成草稿已落库，取回带 id 的草稿行填充待核区
      D.list(selected.value).then(items => {
        draftRows.value = items.map(d => ({
          relation: d.relation_type, target: `${d.province}·${d.year}`,
          attr: `${d.score}/位次${d.rank}`, source: d.source_url || '官方原表', id: d.id,
        }));
      });
      openDetailByKey(E.rows.value[0]);
    }
    function openDetailByKey(row) {
      const pk = E.meta.value?.pk || 'id';
      const id = row ? (row[pk] ?? row.name ?? row.code) : (selected.value === 'university' ? '91002' : '');
      if (!id) return;
      activeRelTab.value = 'base';
      E.loadDetail(selected.value, String(id)).then(() => {
        detailVisible.value = true;
        // 切到第一个关联 Tab（非 base），展示待核区
        const rels = Object.keys(E.detail.value?.relations || {});
        if (rels.length > 1) activeRelTab.value = rels[1];
      });
    }

    // 发现页：可管理实体 + 域分组
    const grouped = computed(() => {
      const g = {};
      for (const e of E.entities.value) {
        const d = e.domain_label || e.domain;
        (g[d] = g[d] || []).push(e);
      }
      return g;
    });

    async function refresh() {
      await E.loadEntityList();
      if (selected.value) await E.load(selected.value, 1);
    }

    function choose(key) {
      selected.value = key;
      E.resetFilters();
      Object.assign(E.filters, props.presetFilters || {});
      E.load(key, 1);
    }

    function applyFilters() { E.load(selected.value, 1); }
    function resetFilters() { E.resetFilters(); E.load(selected.value, 1); }
    function gotoPage(p) { E.load(selected.value, p); }

    async function openDetail(row) {
      const pk = E.meta.value?.pk || 'id';
      const id = row[pk] ?? row.name ?? row.code;
      if (!id) { ElMessage.warning('该行缺少主键，无法查看详情'); return; }
      activeRelTab.value = 'base';
      await E.loadDetail(selected.value, String(id));
      detailVisible.value = true;
    }

    function can(action) { return (ui.value.actions || []).includes(action); }

    // G11-B7：关联行/草稿区的按钮接上真实动作（不再留假按钮）
    function showRow(row) {
      ElMessageBox.alert(JSON.stringify(row, null, 2), '关联数据详情', { confirmButtonText: '关闭' });
    }
    function showProvenance(row) {
      const url = row.source_url || row.url || row.provenance_url || '';
      if (url) ElMessageBox.alert(`来源：${url}`, '溯源', { confirmButtonText: '关闭' });
      else ElMessage.info('该行未提供来源链接');
    }
    function verifyRow(row) {
      if (!can('verify')) { ElMessage.info('当前实体不支持核验'); return; }
      openEdit(row, 'verify');
    }
    async function rejectDraft(row) {
      if (!row.id) { ElMessage.warning('草稿尚未落库，无法退回'); return; }
      const res = await D.reject(row.id, '详情待核区退回');
      if (!res.ok) { ElMessage.error(res.error || '退回失败'); return; }
      ElMessage.success('已退回草稿');
      draftRows.value = draftRows.value.filter(x => x.id !== row.id);
    }

    function openEdit(row, mode) {
      const pk = E.meta.value?.pk || 'id';
      const id = row[pk] ?? row.name ?? row.code;
      editTargetId.value = String(id);
      editMode.value = mode;
      // 预填：专业补码
      if (selected.value === 'major' && row.codes) {
        editPayload.value = JSON.stringify({ codes: row.codes, mapping_type: row.mapping_type, needs_verification: row.needs_verification }, null, 2);
      } else if (selected.value === 'military_claim') {
        editPayload.value = JSON.stringify({ url: '', add_link: '', role: '', winner_source_id: '' }, null, 2);
      } else {
        editPayload.value = '{}';
      }
      editReason.value = '';
      editVisible.value = true;
    }

    async function submitEdit() {
      let payload;
      try { payload = JSON.parse(editPayload.value); }
      catch (e) { ElMessage.error('JSON 格式有误'); return; }
      try {
        await ElMessageBox.confirm(
          `确认${ACTION_LABEL[editMode.value]}？此操作会写入权威库并留痕。`,
          '二次确认', { type: 'warning' });
      } catch (_) { return; }
      try {
        const res = await E.write(selected.value, editTargetId.value, payload, editMode.value, editReason.value);
        if (res && res.ok) {
          ElMessage.success('已写库并留痕');
          editVisible.value = false;
          await E.load(selected.value, E.page.value);
          if (detailVisible.value) await E.loadDetail(selected.value, editTargetId.value);
        } else {
          ElMessage.error((res && res.detail) || '写库失败');
        }
      } catch (e) { ElMessage.error(e.message); }
    }

    // 行渲染：按 renderer 类型输出（用 h 渲染）
    // UI1：血统/来源取值翻成业务词，不把 official_transcribed 这类标识符印在界面上
    const PROV_LABEL = {
      official: '官方', official_transcribed: '官方转录', derived: '派生',
      estimated: '估算', demo: '示例', aggregate: '按年汇总', real: '实采',
    };
    function renderCell(row, col) {
      const raw = row[col.field];
      if (col.renderer === 'link') {
        if (!raw || !/^https?:\/\//.test(String(raw))) return '—';
        return raw;
      }
      if (col.renderer === 'codes') return (Array.isArray(raw) ? raw : []).join(' / ') || '—';
      if (col.renderer === 'bool') return raw ? '是' : '否';
      if (col.renderer === 'provenance') return PROV_LABEL[raw] || raw || '—';
      return raw == null || raw === '' ? '—' : String(raw);
    }
    function isLink(col) { return col.renderer === 'link'; }
    function isProv(col) { return col.renderer === 'provenance'; }

    watch(() => props.entityKey, (k) => { if (k) choose(k); });
    // B13-R：业务上下文（年份/省份/专业）变化时，重置筛选→套用预置→重载当前实体
    watch(() => props.presetFilters, () => {
      E.resetFilters();
      Object.assign(E.filters, props.presetFilters || {});
      if (selected.value) E.load(selected.value, 1);
    }, { deep: true });
    refresh();

    return {
      E, selected, ui, detailVisible, editVisible, editPayload, editReason,
      editMode, editTargetId, activeRelTab, draftRows, confirmDraft, importVisible,
      onGenerated, grouped, ACTION_LABEL,
      choose, refresh, applyFilters, resetFilters, gotoPage,
      openDetail, openEdit, submitEdit, renderCell, isLink, isProv, can,
      showRow, showProvenance, verifyRow, rejectDraft, gotoUniversity,
    };
  },
  template: `
    <div class="entity-editor">
      <div class="panel">
        <div class="panel-head">
          <div>
            <h3>{{ heading }}</h3>
            <p>逐条查看与修改，改动自动留痕。</p>
          </div>
          <div style="display:flex;gap:8px">
            <el-button size="small" @click="importVisible = true">批量导入</el-button>
            <el-button size="small" :loading="E.loading.value" @click="refresh">刷新</el-button>
          </div>
        </div>
        <div class="entity-switch">
          <span class="hint">当前实体：</span>
          <el-select v-model="selected" size="small" style="width:180px" @change="choose">
            <el-option v-for="(g, name) in grouped" :key="name" :label="name" :value="''" disabled></el-option>
            <el-option v-for="e in E.entities.value" :key="e.key" :label="e.label" :value="e.key"></el-option>
          </el-select>
        </div>
        <div class="toolbar" v-if="ui.filters.length">
          <template v-for="f in ui.filters" :key="f.field">
            <el-input v-if="f.type === 'input'" v-model="E.filters[f.field]" :placeholder="f.label"
                      clearable size="small" style="width:180px" @keyup.enter="applyFilters"></el-input>
          </template>
          <el-button type="primary" size="small" @click="applyFilters">查询</el-button>
          <el-button size="small" @click="resetFilters">重置</el-button>
        </div>
        <div class="table-meta">共 <b>{{ E.total.value }}</b> 条 · 第 {{ E.page.value }} / {{ E.pages.value }} 页</div>
        <el-table :data="E.rows.value" v-loading="E.loading.value" stripe size="small" max-height="560">
          <el-table-column v-for="col in ui.columns" :key="col.field"
                           :prop="col.field" :label="col.label" :min-width="col.minWidth" :width="col.width">
            <template #default="s">
              <el-link v-if="isLink(col) && renderCell(s.row, col) !== '—'"
                       :href="s.row[col.field]" target="_blank" type="primary">{{ s.row[col.field] }}</el-link>
              <el-tag v-else-if="isProv(col)" size="small" :type="String(renderCell(s.row,col)).startsWith('official') ? 'success' : 'info'" effect="plain">
                {{ renderCell(s.row, col) }}
              </el-tag>
              <span v-else>{{ renderCell(s.row, col) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="220" fixed="right">
            <template #default="s">
              <el-button link type="primary" size="small" @click="openDetail(s.row)">查看</el-button>
              <el-button v-if="can('edit')" link type="primary" size="small" @click="openEdit(s.row, 'edit')">编辑</el-button>
              <el-button v-if="can('verify')" link type="success" size="small" @click="openEdit(s.row, 'verify')">核验</el-button>
            </template>
          </el-table-column>
        </el-table>
        <div class="pager">
          <el-pagination background layout="prev, pager, next, jumper" :total="E.total.value"
                         :page-size="E.pageSize.value" :current-page="E.page.value"
                         @current-change="gotoPage"></el-pagination>
        </div>
      </div>

      <el-drawer v-model="detailVisible.value" size="52%" :title="'详情 · ' + selected">
        <div v-if="E.detailLoading.value" class="hint">加载中…</div>
        <template v-else-if="E.detail.value && E.detail.value.ok">
          <!-- 血统摘要：常驻顶部，任何 Tab 都可见 -->
          <div class="rel-note">
            💡 这些 Tab 就是本对象的「关联数据」——点开一条跳到对应对象；改完就地留痕，每条带血统，不跨模块找。
          </div>
          <el-tabs v-model="activeRelTab" type="card" size="small">
            <el-tab-pane v-for="(rel, rk) in (E.detail.value.relations || {})" :key="rk" :label="rel.label + (rel.rows && rel.rows.length ? ' (' + rel.rows.length + ')' : '')" :name="rk">
              <!-- 基本信息 Tab：字段 + 血统 -->
              <template v-if="rk === 'base'">
                <el-descriptions :column="1" border size="small">
                  <el-descriptions-item v-for="(v, k) in E.detail.value.row" :key="k" :label="k">{{ v }}</el-descriptions-item>
                </el-descriptions>
                <div class="panel-head" style="margin-top:16px"><div><h3>血统 / 溯源</h3></div></div>
                <el-descriptions :column="1" border size="small">
                  <el-descriptions-item label="来源级别">{{ E.detail.value.provenance.tier || '—' }}</el-descriptions-item>
                  <el-descriptions-item label="来源链接">
                    <el-link v-if="E.detail.value.provenance.source_url" :href="E.detail.value.provenance.source_url" target="_blank" type="primary">
                      {{ E.detail.value.provenance.source_url }}
                    </el-link>
                    <span v-else class="hint">—</span>
                  </el-descriptions-item>
                  <el-descriptions-item label="SHA256">{{ E.detail.value.provenance.sha256 || '—' }}</el-descriptions-item>
                  <el-descriptions-item label="可核验">{{ E.detail.value.provenance.can_verify ? '是' : '否（缺来源）' }}</el-descriptions-item>
                </el-descriptions>
              </template>
              <!-- 关联数据 Tab：表格 + 行内血统徽标 + 就地操作 -->
              <template v-else>
                <div v-if="!rel.rows || !rel.rows.length" class="hint">暂无关联数据</div>
                <el-table v-else :data="rel.rows" stripe size="small" max-height="380">
                  <el-table-column v-for="col in (rel.cols && rel.cols.length ? rel.cols : Object.keys(rel.rows[0]).slice(0,5))" :key="col" :prop="col" :label="col" min-width="110" show-overflow-tooltip></el-table-column>
                  <el-table-column label="操作" width="180" fixed="right">
                    <template #default="s">
                      <el-button link type="primary" size="small" @click="showRow(s.row)">查看</el-button>
                      <el-button link type="success" size="small" @click="verifyRow(s.row)">核验</el-button>
                      <el-button link size="small" @click="showProvenance(s.row)">溯源</el-button>
                    </template>
                  </el-table-column>
                </el-table>
                <!-- 采集草稿待核区：由 B6 向导生成后注入 -->
                <div v-if="draftRows && draftRows.length" class="draft-zone">
                  <div class="panel-head"><div><h3>待核草稿（{{ draftRows.length }}）</h3></div></div>
                  <el-table :data="draftRows" stripe size="small">
                    <el-table-column prop="relation" label="关系" width="100"></el-table-column>
                    <el-table-column prop="target" label="终点" min-width="140"></el-table-column>
                    <el-table-column prop="attr" label="属性" min-width="140"></el-table-column>
                    <el-table-column prop="source" label="来源" min-width="140"></el-table-column>
                    <el-table-column label="状态" width="100"><template #default><span class="tag t-warn">draft 待核</span></template></el-table-column>
                    <el-table-column label="操作" width="180" fixed="right">
                      <template #default="s">
                        <el-button link type="success" size="small" @click="confirmDraft(s.row)">确认官方</el-button>
                        <el-button link type="danger" size="small" @click="rejectDraft(s.row)">退回</el-button>
                      </template>
                    </el-table-column>
                  </el-table>
                </div>
              </template>
            </el-tab-pane>
          </el-tabs>
        </template>
        <div v-else class="hint">{{ (E.detail.value && E.detail.value.error) || '暂无详情' }}</div>
      </el-drawer>

      <el-dialog v-model="editVisible.value" :title="ACTION_LABEL[editMode] + ' · ' + selected" width="520px">
        <p class="hint">以 JSON 提供字段；核验/编辑会写入权威库并记录审计轨迹。</p>
        <el-input v-model="editPayload" type="textarea" :rows="8" size="small"></el-input>
        <div style="margin-top:10px">
          <el-input v-model="editReason" placeholder="变更原因（可选，便于审计）" size="small"></el-input>
        </div>
        <template #footer>
          <el-button size="small" @click="editVisible = false">取消</el-button>
          <el-button type="primary" size="small" :loading="E.loading.value" @click="submitEdit">确认写库</el-button>
        </template>
      </el-dialog>

      <import-wizard v-model="importVisible" :entity-key="selected"
                     :entity-label="ui.columns.length ? selected : '对象'" @generated="onGenerated"
                     @goto-university="gotoUniversity"></import-wizard>
    </div>
  `,
});
