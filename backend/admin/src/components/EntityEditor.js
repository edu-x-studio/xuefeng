// 统一实体编辑器（三态：filter/list/detail）—— 唯一 CRUD UI。
// 按 ENTITY_UI[key] 渲染列/筛选/操作；字段中文名与编辑控件来自 registry/fields.js。
// UI-3：详情不再打印原始键名，编辑不再是 JSON 文本框。
import { defineComponent, ref, reactive, computed, watch } from '../vue.js';
import { ElMessage, ElMessageBox } from '../vue.js';
import { api } from '../api.js';
import { ENTITY_UI, ACTION_LABEL } from '../registry/entities.js';
import { ENTITY_FIELDS, COL_LABEL, VALUE_LABEL, EDIT_SPEC, READONLY_NOTE } from '../registry/fields.js';
import { useEntities } from '../composables/useEntities.js';
import { ImportWizard } from './ImportWizard.js';
import { useDrafts } from '../composables/useDrafts.js';

// 字段名推断不出来的布尔量，在这里点名
const BOOL_FIELDS = new Set(['needs_verification', 'official_claim', 'can_verify']);

// 关联表列名兜底：后端很多关系不带 cols，表格按首行键渲染，借字段字典翻译
const FIELD_LABEL_INDEX = (() => {
  const m = {};
  for (const list of Object.values(ENTITY_FIELDS)) {
    for (const [f, l] of list) if (!(f in m)) m[f] = l;
  }
  return m;
})();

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
    const ui = computed(() => ENTITY_UI[selected.value] || { columns: [], filters: [] });
    const detailVisible = ref(false);
    const editVisible = ref(false);
    const editReason = ref('');
    const editMode = ref('edit');
    const editTargetId = ref('');
    const editForm = reactive({});
    const activeRelTab = ref('base');   // 详情关联数据 Tab
    const draftRows = ref([]);          // 采集草稿待核区（B6 注入）
    const importVisible = ref(false);   // 批量导入向导
    const rowDialog = ref({ visible: false, title: '', items: [] });
    const D = useDrafts();              // B7：草稿核验

    const ui_actions = computed(() => E.entityMeta(selected.value)?.actions || []);
    function can(action) { return ui_actions.value.includes(action); }

    const entityLabel = computed(() => {
      const hit = E.entities.value.find((e) => e.key === selected.value);
      return hit ? hit.label : selected.value;
    });
    const readonlyNote = computed(
      () => READONLY_NOTE[selected.value] || '该对象的数据由导入或同步作业维护，页面只读。');

    // ---- 取值格式化：把 official_transcribed / True / ISO 原文翻成人话 ----
    function fmtValue(field, value, kind, entity) {
      if (value === null || value === undefined || value === '') return '—';
      if (kind === 'bool' || BOOL_FIELDS.has(field) || /^is_/.test(field)) return value ? '是' : '否';
      if (kind === 'time') return String(value).replace('T', ' ').slice(0, 16);
      if (Array.isArray(value)) {
        if (!value.length) return '—';
        return value
          .map((v) => (v && typeof v === 'object' ? JSON.stringify(v) : String(v)))
          .join(' / ');
      }
      if (typeof value === 'object') return JSON.stringify(value);
      const map = VALUE_LABEL[`${entity}.${field}`] || VALUE_LABEL[field];
      if (map && map[String(value)]) return map[String(value)];
      return String(value);
    }
    function isBig(value, kind) {
      if (kind === 'json' || kind === 'long') return true;
      if (value && typeof value === 'object') return true;
      return typeof value === 'string' && (value.length > 60 || /^[[{]/.test(value.trim()));
    }
    function colLabel(col) { return COL_LABEL[col] || FIELD_LABEL_INDEX[col] || col; }
    // 来源级别字段各实体不同（mapping_type / evidence_grade / data_source…），
    // 取值只要在任一映射里命中就翻成中文，避免详情里冒出 standard 这种原文
    // 关联表里 `field` 列存的是字段键名（home/data_source），当数据展示前先翻译
    function relCell(col, row) {
      const v = row ? row[col] : '';
      if (col === 'field') return FIELD_LABEL_INDEX[v] || v || '—';
      return fmtValue(col, v, null, '');
    }
    function labelOf(value) {
      const v = String(value === null || value === undefined ? '' : value);
      if (!v) return '—';
      for (const map of Object.values(VALUE_LABEL)) if (map[v]) return map[v];
      return v;
    }
    // 关联 Tab 的列：后端给了 cols 就用它，否则取首行前 5 个键
    function relCols(rel) {
      if (rel && rel.cols && rel.cols.length) return rel.cols;
      const first = rel && rel.rows && rel.rows[0];
      return first ? Object.keys(first).slice(0, 5) : [];
    }
    function relTabLabel(rel) {
      const n = (rel && rel.rows && rel.rows.length) || 0;
      return n ? `${rel.label} (${n})` : rel.label;
    }

    // 详情「基本信息」：按字段字典的顺序给出中文名；字典没登记的字段原样兜底（门禁会先红）
    const detailItems = computed(() => {
      const d = E.detail.value;
      if (!d || !d.ok) return [];
      const row = d.row || {};
      const out = [];
      const seen = new Set();
      for (const [f, l, kind] of ENTITY_FIELDS[selected.value] || []) {
        if (!(f in row)) continue;
        seen.add(f);
        out.push({ label: l, value: fmtValue(f, row[f], kind, selected.value), big: isBig(row[f], kind) });
      }
      for (const [f, v] of Object.entries(row)) {
        if (seen.has(f)) continue;
        out.push({ label: f, value: fmtValue(f, v, null, selected.value), big: isBig(v, null) });
      }
      return out;
    });

    // ---- 编辑表单 ----
    const editSpec = computed(() => {
      const spec = EDIT_SPEC[selected.value] || [];
      // 核验模式不谈「仍需复核」——后端 verify 语义会自动置为已核验
      return editMode.value === 'verify' ? spec.filter((s) => s.f !== 'needs_verification') : spec;
    });

    function openEdit(row, mode) {
      const pk = E.meta.value?.pk || 'id';
      const id = row ? (row[pk] ?? row.name ?? row.code) : '';
      editTargetId.value = String(id);
      editMode.value = mode || 'edit';
      for (const k of Object.keys(editForm)) delete editForm[k];
      for (const s of EDIT_SPEC[selected.value] || []) {
        const v = row ? row[s.f] : undefined;
        if (s.t === 'switch') editForm[s.f] = Boolean(v);
        else if (s.t === 'number') editForm[s.f] = v === '' || v === null || v === undefined ? undefined : Number(v);
        else if (s.t === 'list') editForm[s.f] = Array.isArray(v) ? v.join('\n') : String(v ?? '');
        else if (s.t === 'json') editForm[s.f] = v === null || v === undefined || v === '' ? '' : JSON.stringify(v, null, 2);
        else editForm[s.f] = v === null || v === undefined ? '' : String(v);
      }
      editReason.value = '';
      editVisible.value = true;
    }

    function buildPayload() {
      const out = {};
      for (const s of EDIT_SPEC[selected.value] || []) {
        if (!(s.f in editForm)) continue;
        const v = editForm[s.f];
        if (s.t === 'switch') out[s.f] = Boolean(v);
        else if (s.t === 'number') {
          if (v === '' || v === null || v === undefined || Number.isNaN(Number(v))) continue;
          out[s.f] = Number(v);
        } else if (s.t === 'list') {
          out[s.f] = String(v ?? '').split('\n').map((x) => x.trim()).filter(Boolean);
        } else if (s.t === 'json') {
          const raw = String(v ?? '').trim();
          if (!raw) { out[s.f] = []; continue; }
          try { out[s.f] = JSON.parse(raw); }
          catch (_) { throw new Error(`「${s.l}」不是合法 JSON，请检查括号与引号`); }
        } else out[s.f] = String(v ?? '');
      }
      return out;
    }

    async function submitEdit() {
      let payload;
      try { payload = buildPayload(); }
      catch (e) { ElMessage.error(e.message); return; }
      try {
        await ElMessageBox.confirm(
          `确认${ACTION_LABEL[editMode.value]}「${entityLabel.value}」的这条记录？改动会写入权威库并留痕。`,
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
          ElMessage.error((res && (res.detail || res.error)) || '写库失败');
        }
      } catch (e) { ElMessage.error(e.message); }
    }

    // B7：确认官方 → 端点硬校验血统 → 写正式关系 + 审计 → 从待核区移除
    async function confirmDraft(row) {
      if (!row.id) { ElMessage.warning('草稿尚未落库，无法确认'); return; }
      const res = await D.confirm(row.id, '详情待核区确认');
      if (!res.ok) { ElMessage.error(res.error || '确认失败'); return; }
      ElMessage.success('已确认转正式关系，变更已记入审计');
      draftRows.value = draftRows.value.filter((x) => x.id !== row.id);
      if (detailVisible.value && E.detail.value?.id) {
        await E.loadDetail(selected.value, String(E.detail.value.id));
      }
    }

    // B6：向导生成草稿 → 跳当前对象详情的关联 Tab，注入待核行
    function gotoUniversity(name) {
      window.dispatchEvent(new CustomEvent('xuefeng-goto-university', { detail: name }));
      ElMessage.info(`请在院校库补录「${name}」后重新导入`);
    }

    function onGenerated(payload) {
      draftRows.value = (payload.items || []).map((r) => ({
        relation: '招生', target: `${r.province}·${r.year}`,
        attr: `${r.min_score}/位次${r.min_rank}`,
        source: r.source_url || '官方原表', id: null,
      }));
      D.list(selected.value).then((items) => {
        draftRows.value = items.map((d) => ({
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
        const rels = Object.keys(E.detail.value?.relations || {});
        if (rels.length > 1) activeRelTab.value = rels[1];
      });
    }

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

    // G11-B7：关联行按钮接真实动作
    function showRow(row) {
      const items = Object.entries(row || {}).map(([k, v]) => ({
        label: colLabel(k), value: relCell(k, row), big: isBig(v, null),
      }));
      rowDialog.value = { visible: true, title: '这条记录的全部字段', items };
    }
    function showProvenance(row) {
      const url = row.source_url || row.url || row.provenance_url || '';
      if (url) ElMessageBox.alert(`来源：${url}`, '溯源', { confirmButtonText: '关闭' });
      else ElMessage.info('该行未提供来源链接');
    }
    function verifyRow(row) {
      if (!can('verify')) { ElMessage.info('当前对象不支持核验'); return; }
      openEdit(row, 'verify');
    }
    async function rejectDraft(row) {
      if (!row.id) { ElMessage.warning('草稿尚未落库，无法退回'); return; }
      const res = await D.reject(row.id, '详情待核区退回');
      if (!res.ok) { ElMessage.error(res.error || '退回失败'); return; }
      ElMessage.success('已退回草稿');
      draftRows.value = draftRows.value.filter((x) => x.id !== row.id);
    }

    // 行渲染：按 renderer 类型输出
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
      if (raw === null || raw === undefined || raw === '') return '—';
      const map = VALUE_LABEL[`${selected.value}.${col.field}`] || VALUE_LABEL[col.field];
      if (map && map[String(raw)]) return map[String(raw)];
      return String(raw);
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
      E, selected, ui, detailVisible, editVisible, editReason, editMode, editTargetId, editForm,
      activeRelTab, draftRows, confirmDraft, importVisible, onGenerated, ACTION_LABEL,
      choose, refresh, applyFilters, resetFilters, gotoPage,
      openDetail, openEdit, submitEdit, renderCell, isLink, isProv, can,
      showRow, showProvenance, verifyRow, rejectDraft, gotoUniversity,
      entityLabel, readonlyNote, detailItems, editSpec, colLabel, labelOf, relCols, relTabLabel, relCell,
      rowDialog, fmtValue, isBig,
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
        <el-alert v-if="!can('edit')" type="info" :closable="false" show-icon class="readonly-note"
                  :title="readonlyNote"></el-alert>
        <div class="toolbar" v-if="ui.filters.length">
          <template v-for="f in ui.filters" :key="f.field">
            <el-input v-if="f.type === 'input'" v-model="E.filters[f.field]" :placeholder="f.label"
                      clearable size="small" style="width:180px" @keyup.enter="applyFilters"></el-input>
          </template>
          <el-button type="primary" size="small" @click="applyFilters">查询</el-button>
          <el-button size="small" @click="resetFilters">重置</el-button>
        </div>
        <div class="table-meta">共 <b>{{ E.total.value }}</b> 条 · 第 {{ E.page.value }} / {{ E.pages.value }} 页</div>
        <el-table :data="E.rows.value" v-loading="E.loading.value" stripe size="small" max-height="560"
                  empty-text="没有符合条件的记录">
          <el-table-column v-for="col in ui.columns" :key="col.field"
                           :prop="col.field" :label="col.label" :min-width="col.minWidth" :width="col.width">
            <template #default="s">
              <el-link v-if="isLink(col) && renderCell(s.row, col) !== '—'"
                       :href="s.row[col.field]" target="_blank" type="primary">{{ s.row[col.field] }}</el-link>
              <el-tag v-else-if="isProv(col)" size="small" :type="String(renderCell(s.row,col)).startsWith('官方') ? 'success' : 'info'" effect="plain">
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

      <el-drawer v-model="detailVisible" size="52%" :title="'详情 · ' + entityLabel">
        <div v-if="E.detailLoading.value" class="hint">加载中…</div>
        <template v-else-if="E.detail.value && E.detail.value.ok">
          <div class="rel-note">
            这些 Tab 就是本对象的「关联数据」——点开一条跳到对应对象；改完就地留痕，每条带来源，不跨模块找。
          </div>
          <el-tabs v-model="activeRelTab" type="card" size="small">
            <el-tab-pane v-for="(rel, rk) in (E.detail.value.relations || {})" :key="rk" :label="relTabLabel(rel)" :name="rk">
              <!-- 基本信息 Tab：字段中文名 + 血统 -->
              <template v-if="rk === 'base'">
                <el-descriptions :column="1" border size="small">
                  <el-descriptions-item v-for="it in detailItems" :key="it.label" :label="it.label">
                    <pre v-if="it.big" class="field-pre">{{ it.value }}</pre>
                    <span v-else>{{ it.value }}</span>
                  </el-descriptions-item>
                </el-descriptions>
                <div class="panel-head" style="margin-top:16px"><div><h3>来源与核验</h3></div></div>
                <el-descriptions :column="1" border size="small">
                  <el-descriptions-item label="来源级别">
                    {{ labelOf(E.detail.value.provenance.tier) }}
                  </el-descriptions-item>
                  <el-descriptions-item label="来源链接">
                    <el-link v-if="E.detail.value.provenance.source_url" :href="E.detail.value.provenance.source_url" target="_blank" type="primary">
                      {{ E.detail.value.provenance.source_url }}
                    </el-link>
                    <span v-else class="hint">—</span>
                  </el-descriptions-item>
                  <el-descriptions-item label="内容指纹">{{ E.detail.value.provenance.sha256 || '—' }}</el-descriptions-item>
                  <el-descriptions-item label="能否核验">
                    {{ E.detail.value.provenance.can_verify ? '可以（有来源链接）' : '不能（缺来源链接）' }}
                  </el-descriptions-item>
                </el-descriptions>
              </template>
              <!-- 关联数据 Tab：表格 + 行内来源徽标 + 就地操作 -->
              <template v-else>
                <div v-if="!rel.rows || !rel.rows.length" class="hint">暂无关联数据</div>
                <el-table v-else :data="rel.rows" stripe size="small" max-height="380">
                  <el-table-column v-for="col in relCols(rel)" :key="col" :prop="col" :label="colLabel(col)"
                                   min-width="110" show-overflow-tooltip>
                    <template #default="s">{{ relCell(col, s.row) }}</template>
                  </el-table-column>
                  <el-table-column label="操作" width="180" fixed="right">
                    <template #default="s">
                      <el-button link type="primary" size="small" @click="showRow(s.row)">查看</el-button>
                      <el-button v-if="can('verify')" link type="success" size="small" @click="verifyRow(s.row)">核验</el-button>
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
                    <el-table-column label="状态" width="100"><template #default><span class="tag t-warn">待核</span></template></el-table-column>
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

      <!-- 关联行查看：中文名 + 格式化取值，不再是 JSON 原文弹窗 -->
      <el-dialog v-model="rowDialog.visible" :title="rowDialog.title" width="560px">
        <el-descriptions :column="1" border size="small">
          <el-descriptions-item v-for="it in rowDialog.items" :key="it.label" :label="it.label">
            <pre v-if="it.big" class="field-pre">{{ it.value }}</pre>
            <span v-else>{{ it.value }}</span>
          </el-descriptions-item>
        </el-descriptions>
        <template #footer>
          <el-button size="small" @click="rowDialog.visible = false">关闭</el-button>
        </template>
      </el-dialog>

      <!-- 编辑：按字段渲染表单；字段集合与后端可写白名单一致 -->
      <el-dialog v-model="editVisible" :title="ACTION_LABEL[editMode] + ' · ' + entityLabel" width="640px">
        <el-alert v-if="editMode === 'verify'" type="success" :closable="false" show-icon class="readonly-note"
                  title="核验后这条记录会标记为已核验，并写入审计。"></el-alert>
        <div class="field-form">
          <div class="field-row" v-for="s in editSpec" :key="s.f">
            <div class="field-label">
              <span>{{ s.l }}</span>
              <em v-if="s.help">{{ s.help }}</em>
            </div>
            <el-switch v-if="s.t === 'switch'" v-model="editForm[s.f]"></el-switch>
            <el-input-number v-else-if="s.t === 'number'" v-model="editForm[s.f]" :controls="false"
                             size="small" style="width:160px"></el-input-number>
            <el-select v-else-if="s.t === 'select'" v-model="editForm[s.f]" size="small" style="width:240px">
              <el-option v-for="o in s.options" :key="o[0]" :label="o[1]" :value="o[0]"></el-option>
            </el-select>
            <el-input v-else-if="s.t === 'long' || s.t === 'list' || s.t === 'json'"
                      type="textarea" :rows="s.t === 'long' ? 3 : 5" size="small"
                      v-model="editForm[s.f]"></el-input>
            <el-input v-else v-model="editForm[s.f]" size="small"></el-input>
          </div>
        </div>
        <el-input v-model="editReason" placeholder="变更原因（可选，会写进审计，便于日后追溯）"
                  size="small" style="margin-top:12px"></el-input>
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
