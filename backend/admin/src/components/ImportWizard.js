// 批量导入向导（B6）：四步采集，产出带血统草稿关系，落到对象详情待核区。
// 形态严格对齐确认原型：选来源 → 上传/同步 → 预览不写库 → 生成草稿。
import { defineComponent, ref, computed } from '../vue.js';
import { ElMessage } from '../vue.js';
import { api } from '../api.js';
import { useDrafts } from '../composables/useDrafts.js';

export const ImportWizard = defineComponent({
  name: 'ImportWizard',
  props: {
    modelValue: { type: Boolean, default: false },
    entityKey: { type: String, default: 'school_line' },
    entityLabel: { type: String, default: '院校投档线' },
  },
  emits: ['update:modelValue', 'generated', 'goto-university'],
  setup(props, { emit }) {
    const D = useDrafts();
    const step = ref(1);
    // #2/#5：省份/科类从统一选项源拉取，不再手抄河南/山东/湖南（且带"省"后缀与全站口径不一致）
    const metaOptions = ref({ provinces: [], subjects: [] });
    const form = ref({ province: '', source: '', source_url: '', year: 2025, subject: '' });
    const file = ref(null);
    const fileName = ref('');

    async function loadOptions() {
      try {
        const opt = await api('/api/meta/options');
        metaOptions.value = { provinces: opt.provinces || [], subjects: opt.subjects || [] };
        if (!form.value.province && metaOptions.value.provinces.length) form.value.province = metaOptions.value.provinces[0];
        if (!form.value.subject && metaOptions.value.subjects.length) form.value.subject = metaOptions.value.subjects[0];
      } catch (e) { ElMessage.error('选项加载失败：' + (e.message || e)); }
    }
    loadOptions();

    const steps = [
      { n: 1, label: '① 选来源' }, { n: 2, label: '② 上传/同步' },
      { n: 3, label: '③ 预览匹配' }, { n: 4, label: '④ 生成草稿' },
    ];
    const matched = computed(() => D.report.value?.matched || []);
    const unmatched = computed(() => D.report.value?.unmatched || []);

    function close() { emit('update:modelValue', false); }
    function go(n) { step.value = n; }
    function gotoUniversity(name) { emit('goto-university', name); }
    function onFile(e) {
      const f = (e.target.files && e.target.files[0]) || null;
      file.value = f; fileName.value = f ? f.name : '';
    }

    async function next() {
      if (step.value === 2 && !file.value) {
        ElMessage.warning('请先选择导表文件或同步任务'); return;
      }
      if (step.value === 2) {
        await D.preview(file.value, {
          year: form.value.year, province: form.value.province,
          subject: form.value.subject, source_url: form.value.source_url,
        });
      }
      if (step.value < 4) { step.value += 1; return; }
      // 生成草稿：只把匹配成功的行写入草稿，未匹配行进源队列
      const items = matched.value.map(r => ({
        university: r.university, university_code: r.university_code,
        province: r.province, year: r.year, subject: r.subject,
        min_score: r.min_score, min_rank: r.min_rank,
        source_url: form.value.source_url || r.source_url,
        source_tier: form.value.source.includes('官方') ? 'official' : 'estimated',
      }));
      if (!items.length) { ElMessage.warning('没有可生成草稿的匹配行'); return; }
      const res = await D.create(items, props.entityKey, form.value.source_url,
        form.value.source.includes('官方') ? 'official' : 'estimated');
      if (!res.ok) { ElMessage.error(res.error || '生成失败'); return; }
      ElMessage.success(`已生成 ${res.created} 条草稿，落到对象详情待核区`);
      emit('generated', { count: res.created, entityKey: props.entityKey, items });
      close();
    }

    return { D, step, steps, form, metaOptions, file, fileName, matched, unmatched, close, go, onFile, next, gotoUniversity };
  },
  template: `
    <el-dialog :model-value="modelValue" @update:model-value="$emit('update:modelValue', $event)"
               :title="'批量导入 · ' + entityLabel" width="720px" top="6vh">
      <div class="wz-steps">
        <div v-for="s in steps" :key="s.n" :class="['wz-step', { on: step === s.n }]">{{ s.label }}</div>
      </div>

      <div v-if="step === 1">
        <p class="hint">登记来源与可信等级，官方优先；来源写进每条草稿的 source_url。</p>
        <div class="wz-row"><label>省份</label>
          <el-select v-model="form.province" size="small" filterable style="width:220px">
            <el-option v-for="p in metaOptions.provinces" :key="p" :label="p" :value="p"></el-option>
          </el-select>
        </div>
        <div class="wz-row"><label>科类</label>
          <el-select v-model="form.subject" size="small" style="width:220px">
            <el-option v-for="s in metaOptions.subjects" :key="s" :label="s" :value="s"></el-option>
          </el-select>
        </div>
        <div class="wz-row"><label>来源</label>
          <el-input v-model="form.source" size="small" placeholder="如：河南省教育考试院 · 官方；含「官方」才标官方档" style="width:340px"></el-input>
        </div>
        <div class="wz-row"><label>来源链接</label>
          <el-input v-model="form.source_url" size="small" placeholder="https://…（必须是官方原表链接）" style="width:340px"></el-input>
        </div>
      </div>

      <div v-else-if="step === 2">
        <p class="hint">支持导表 / 同步网页 / 抓 PDF；图片型 PDF 不 OCR、不臆造，原件存证进源文件人工队列。</p>
        <input type="file" accept=".csv,.xlsx,.xls" @change="onFile" />
        <p v-if="fileName" class="hint">已选择：{{ fileName }}</p>
      </div>

      <div v-else-if="step === 3">
        <p class="hint">匹配报告只在内存里算，<b>不写库</b>；冲突行当场跳对象库补好再重跑。</p>
        <el-table :data="matched" stripe size="small" max-height="320">
          <el-table-column prop="university_input" label="原始行" min-width="140"></el-table-column>
          <el-table-column prop="university" label="匹配对象" min-width="160">
            <template #default="s">{{ s.row.university }} <span class="tag t-ac">{{ s.row.university_code || s.row.match_method }}</span></template>
          </el-table-column>
          <el-table-column prop="province" label="省/年" width="100">
            <template #default="s">{{ s.row.province }}/{{ s.row.year }}</template>
          </el-table-column>
          <el-table-column label="结果" width="90"><template #default><span class="tag t-ok">匹配</span></template></el-table-column>
        </el-table>
        <div v-if="unmatched.length" class="wz-unmatched">
          <p class="hint">{{ unmatched.length }} 行未匹配：</p>
          <el-table :data="unmatched" stripe size="small" max-height="160">
            <el-table-column prop="university" label="原始校名" min-width="180"></el-table-column>
            <el-table-column label="操作" width="120"><template #default><el-button link type="warning" size="small" @click="gotoUniversity(s.row.university)">去补院校</el-button></template></el-table-column>
          </el-table>
        </div>
      </div>

      <div v-else-if="step === 4">
        <p class="hint">生成 {{ matched.length }} 条关系草稿，每条带 source_url + sha256，状态 draft —— 落到对象详情关联 Tab 待核区。</p>
        <el-table :data="matched" stripe size="small" max-height="320">
          <el-table-column label="关系" width="90"><template #default><span class="tag t-ac">招生</span></template></el-table-column>
          <el-table-column prop="university" label="起点" min-width="150"></el-table-column>
          <el-table-column label="终点" min-width="140"><template #default="s">{{ s.row.province }}·{{ s.row.year }}</template></el-table-column>
          <el-table-column label="属性" min-width="140"><template #default="s">{{ s.row.min_score }}/位次{{ s.row.min_rank }}</template></el-table-column>
          <el-table-column label="状态" width="90"><template #default><span class="tag t-warn">draft</span></template></el-table-column>
        </el-table>
      </div>

      <template #footer>
        <el-button v-if="step > 1" size="small" @click="go(step - 1)">上一步</el-button>
        <el-button type="primary" size="small" :loading="D.loading.value" @click="next">
          {{ step === 4 ? '确认生成草稿' : '下一步' }}
        </el-button>
      </template>
    </el-dialog>
  `,
});
