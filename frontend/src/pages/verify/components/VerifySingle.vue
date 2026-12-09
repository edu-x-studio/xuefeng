<template>
  <view class="section">
    <view class="section-head">
      <text class="h3">输入你的条件</text>
      <wd-tag type="primary" plain>{{ uniStats.province_count }} 省 · {{ uniStats.national_count }} 所院校{{ uniScopeNote }}</wd-tag>
    </view>

    <wd-cell-group border>
      <wd-picker v-model="p.province" label="高考省份" :columns="provinces" placeholder="请选择" label-width="30%" />
      <wd-picker v-model="p.subject" label="选科方向" :columns="subjects" placeholder="请选择" label-width="30%" />
      <wd-input v-model="p.user_rank" label="高考位次" type="number" placeholder="如：40000" label-width="30%" />
      <wd-picker v-model="p.major_name" label="目标专业" :columns="majorNames" placeholder="请选择" label-width="30%" />
    </wd-cell-group>

    <view class="actions">
      <wd-button type="primary" block size="large" :loading="loading" @click="run">开始交叉核验</wd-button>
      <wd-button v-if="canvasPicks.length" plain block @click="emit('importCanvas')">从诊断画布导入（{{ canvasPicks.length }} 个方向）并批量核验</wd-button>
      <wd-button plain block @click="emit('goRecommend')">查看院校推荐（冲/稳/保 院校池）</wd-button>
    </view>
    <text v-if="err" class="err">{{ err }}</text>

    <view v-if="loading" class="skel-card">
      <view class="xf-skel xf-skel-line xf-skel-line--w40"></view>
      <view class="xf-skel xf-skel-line"></view>
      <view class="xf-skel xf-skel-line xf-skel-line--w70"></view>
    </view>
  </view>

  <view v-if="res" class="section">
    <view class="section-head">
      <text class="h3">{{ res.major }}</text>
      <wd-tag :type="viewTagType" plain>{{ res.view_label }}</wd-tag>
    </view>

    <view class="align unverified">
      <text class="align-label">{{ res.alignment_label }}</text>
      <text class="align-sub">{{ res.alignment_message }}</text>
      <text class="align-basis" v-if="evidenceOpen && res.alignment_basis && res.alignment_basis.min_lines">
        判定依据：该省/科类 {{ res.alignment_basis.total_lines }} 条校线 ·
        {{ res.alignment_basis.total_schools }} 所院校
        （门槛 ≥{{ res.alignment_basis.min_lines }} 条 / ≥{{ res.alignment_basis.min_schools }} 所）
        <text v-if="res.alignment_basis.band_label"> · {{ res.alignment_basis.band_label }}</text>
        <text v-if="!res.alignment_basis.gate_passed"> · 样本不足，已单侧降级为「不下判断」</text>
        <text v-else-if="res.alignment_basis.grade_label"> · 数据等级：{{ res.alignment_basis.grade_label }}</text>
        <text v-if="res.alignment === 'unverified' && !res.alignment_basis.refute_gate_passed && res.alignment_basis.band === 'full'">
          · 「够不到任何院校」需 ≥{{ res.alignment_basis.min_refute_lines }} 条 /
          ≥{{ res.alignment_basis.min_refute_schools }} 所才敢断言，当前未达
        </text>
      </text>
      <!-- L1→L2：点击展开判定依据与证据详情 -->
      <view class="evidence-toggle" @click="evidenceOpen = !evidenceOpen">
        <text class="et-text">{{ evidenceOpen ? '收起判定依据与证据' : '为什么这么判？展开判定依据与证据' }}</text>
        <text class="et-arrow">{{ evidenceOpen ? '收起 ▲' : '展开 ▼' }}</text>
      </view>
    </view>

    <!-- L0 主结论：先回答「够不够得着」 -->
    <view class="reach" :class="res.reachability">
      <text class="reach-label">{{ res.reachability_label }}</text>
      <text class="reach-sub">{{ res.reachability_message }}</text>
    </view>

    <block v-if="evidenceOpen">
    <view class="auth" v-if="res.real_data && res.real_data.has_data">
      <view class="auth-head">
        <text class="h3">数据权威性</text>
        <wd-tag :type="gradeType" plain>{{ gradeLabel }}</wd-tag>
      </view>
      <text class="auth-line" v-if="dsSummary">
        官方投档原表 {{ dsSummary.official }} 条 · 真实抓取（掌上高考 2025）{{ dsSummary.estimated_real }} 条
        <text v-if="dsSummary.official && dsSummary.estimated_real">（混合来源）</text>
      </text>
      <text class="auth-line" v-if="coverage">
        官方覆盖 {{ coverage.groups.official }} / {{ coverage.groups.total }} 个专业组（{{ coverage.groups.ratio_pct }}%），仅极少数院校为考试院官方口径
      </text>
      <text class="auth-note">{{ authNote }}</text>
    </view>

    <view class="oppo" v-if="res.sources && res.sources.length">
      <view class="section-head">
        <text class="h3">对置核验 · 两种来源</text>
        <wd-tag type="primary" plain>真实校线已接入</wd-tag>
      </view>
      <view class="oppo-grid">
        <view class="oppo-col">
          <text class="oppo-tag opinion">① 观点来源</text>
          <text class="oppo-src">{{ res.sources[0].source }}</text>
          <text v-if="res.sources[0].evidence_grade" class="oppo-g">证据等级：{{ res.sources[0].evidence_grade }}</text>
          <text class="oppo-note">{{ res.sources[0].note }}</text>
          <text v-if="res.sources[0].url" class="dsrc link" @click="openRaw(res.sources[0].url)">查看观点出处 ↗</text>
        </view>
        <view class="oppo-col data">
          <text class="oppo-tag data">② 数据来源（真实校线）</text>
          <text class="oppo-src">{{ res.sources[1].source }}</text>
          <text class="oppo-note">{{ res.sources[1].note }}</text>
          <view class="oppo-tiers" v-if="res.sources[1].tiers">
            <text class="ot">985 {{ res.sources[1].tiers['985'] }}</text>
            <text class="ot">211 {{ res.sources[1].tiers['211'] }}</text>
            <text class="ot">本科 {{ res.sources[1].tiers['benke'] }}</text>
            <text class="ot">专科 {{ res.sources[1].tiers['zhuanke'] }}</text>
          </view>
          <text v-if="res.sources[1].url" class="dsrc link" @click="openRaw(res.sources[1].url)">查看数据入口 ↗</text>
        </view>
      </view>

      <view class="raw" v-if="res.raw_records && res.raw_records.length">
        <view class="section-head">
          <text class="h3">真实校线（逐条 · 点开即原始数据）</text>
          <text class="bk-sub" v-if="res.real_data">共 {{ res.real_data.total_lines }} 条 / 可触及 {{ res.real_data.reachable }}</text>
        </view>
        <view class="raw-row" v-for="(rec, i) in res.raw_records" :key="i" @click="openRaw(rec.source_url)">
          <text class="raw-u">{{ rec.university }}</text>
          <text class="raw-t" v-if="rec.tier">{{ rec.tier }}</text>
          <text class="raw-ds" :class="rec.data_source">{{ rec.source_label }}</text>
          <text class="raw-r">位次 {{ rec.min_rank }} · {{ rec.min_score }}分</text>
          <text class="raw-go">原始↗</text>
        </view>
        <text class="dsrc">每条校线点击打开原始 JSON 核验（GitHub 公开仓库，MIT）。标「官方」的来自考试院投档原表，标「真实抓取」的来自掌上高考 2025 真实录取记录（非官方）。</text>
      </view>
      <view class="data-missing" v-else-if="res.real_data && !res.real_data.has_data">
        <text class="dm-label">⚠ 数据未覆盖（单侧降级）</text>
        <text class="dm-sub">该 (省/科类) 暂无真实校线，仅展示观点侧；不出现「一致/冲突」横幅，不编造数据。</text>
      </view>
    </view>
    </block>

    <view class="block meta">
      <text class="bk">证据等级（双向置信）</text>
      <view class="chips">
        <text class="chip">观点 {{ res.evidence_grade || "—" }}</text>
        <text class="chip">数据 {{ dataGradeLabel(res.data_source) }}</text>
      </view>
      <text v-if="res.view_source" class="dsrc">观点来源：{{ res.view_source }}</text>
    </view>

    <view class="block">
      <text class="bk">定性观点</text>
      <text class="bt">{{ res.reason }}</text>
    </view>
    <view class="block warn">
      <text class="bk">⚖ 偏见校正</text>
      <text class="bt">{{ res.bias }}</text>
    </view>

    <view class="block">
      <view class="block-head">
        <text class="bk">各批次录取门槛</text>
        <text class="bk-sub">{{ res.province }} · {{ res.subject }}</text>
      </view>
      <view class="tier" v-for="t in res.tiers" :key="t.tier" :class="{ best: isBestTier(t.tier) }">
        <view class="tier-name">
          <text class="tt">{{ t.tier }}</text>
          <wd-tag :type="t.data_source === 'official' ? 'success' : 'warning'" plain>
            {{ t.data_source === "official" ? "官方" : "估算" }}
          </wd-tag>
        </view>
        <text class="ts">≈{{ t.min_score }}分 / 位次{{ t.min_rank }}</text>
        <wd-tag :type="levelType(t.level)" plain>{{ t.level }}</wd-tag>
      </view>
      <text class="dsrc">数据源：{{ sourceLabel }}</text>
    </view>

    <view class="block" v-if="hasSchools">
      <wd-collapse v-model="schoolOpen">
        <wd-collapse-item :title="`可触及层次院校（${res.reachable_tier} · ${res.reachable_tier_school_count} 所）`" name="schools">
          <view class="uni-wrap">
            <wd-tag v-for="s in res.reachable_tier_schools" :key="s" type="default" plain>{{ s }}</wd-tag>
          </view>
          <text class="dsrc">教育部官方 {{ res.reachable_tier }} 院校完整清单；同层次内未区分具体录取线，请以各校招生网/考试院为准。</text>
        </wd-collapse-item>
      </wd-collapse>
    </view>

    <view class="block msg">
      <rich-text :nodes="res.message"></rich-text>
    </view>

    <view class="block">
      <text class="bk">建议动作</text>
      <view v-for="(s, i) in res.suggestions" :key="i" class="sg">· {{ s }}</view>
    </view>
  </view>
  <wd-toast />
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { useToast } from "wot-design-uni";
import { api } from "@/utils/api";
import { PROFILE_OPTIONS } from "@/constants";
import { useUniversityStats } from "@/utils/universityStats";

const props = defineProps<{
  p: { province: string; subject: string; user_rank: string | number; major_name: string };
  majorNames: any[];
  canvasPicks: any[];
}>();
const emit = defineEmits<{ importCanvas: []; goRecommend: [] }>();
const toast = useToast();
const { stats: uniStats, scopeNote: uniScopeNote } = useUniversityStats();

const provinces = PROFILE_OPTIONS.provinces;
const subjects = PROFILE_OPTIONS.subjects;

const res = ref<any>(null);
const err = ref("");
const loading = ref(false);
const schoolOpen = ref<string[]>([]);
// S12：证据详情渐进披露——默认只给主结论，证据/依据按需展开
const evidenceOpen = ref(false);

const viewTagType = computed(() => {
  const v = res.value && res.value.view;
  return v === "recommend" ? "success" : v === "caution" ? "warning" : "danger";
});
const hasSchools = computed(() => {
  const r = res.value;
  return !!(r && r.reachable_tier && r.reachable_tier_schools && r.reachable_tier_schools.length);
});
const sourceLabel = computed(() => {
  if (!res.value) return "";
  return res.value.data_source === "official_overlay"
    ? "31 省官方省控线（2022–2026）+ 其余估算（以考试院为准）"
    : res.value.data_source === "real"
      ? "真实录取记录（估算）"
      : "参数化样例（演示）";
});
function levelType(level: any) {
  return ({ 保: "success", 稳: "primary", 冲: "warning", 不可及: "default" } as any)[level] || "default";
}
function isBestTier(tier: any) {
  const b = res.value && res.value.best_reachable;
  return !!(b && b.tier === tier);
}
function dataGradeLabel(ds: any) {
  if (ds === "official_overlay" || ds === "real") return "官方/真实";
  if (ds === "estimated") return "估算";
  return "样例";
}
const dsSummary = computed(() => (res.value && res.value.school_line_summary) || null);
const coverage = computed(() => (dsSummary.value && dsSummary.value.official_coverage) || null);
const gradeType = computed(() => {
  const g = res.value && res.value.school_line_grade;
  if (g === "official") return "success";
  if (g === "mixed") return "primary";
  return "warning";
});
const gradeLabel = computed(() => {
  const g = res.value && res.value.school_line_grade;
  if (g === "official") return "官方数据";
  if (g === "mixed") return "官方+抓取";
  return "真实抓取（非官方）";
});
const authNote = computed(() => {
  const g = res.value && res.value.school_line_grade;
  if (g === "official") return "院校级投档线来自各省考试院官方投档原表，以官方公布为准。";
  if (g === "mixed") return "部分院校已接入考试院官方投档原表（标「官方」），其余为掌上高考 2025 真实抓取（标「真实抓取」）；两者均为数据侧，不能核验专业就业价值。";
  return "院校级投档线全部来自掌上高考 2025 真实录取记录（经 gaokao-admission-crawler 整理，MIT），真实抓取但非考试院官方发布。官方性升级需在管理端「校线导入」上传各省考试院投档原表后自动标记为 official。";
});
function openRaw(url: any) {
  if (!url) { toast.show("该来源暂无可点击的原始链接"); return; }
  uni.navigateTo({
    url: "/subpackages/webview/webview?src=" + encodeURIComponent(url),
    fail: () => { uni.setClipboardData({ data: url }); toast.show("原始数据链接已复制到剪贴板"); },
  });
}

async function run() {
  if (!props.p.province || !props.p.subject || !props.p.user_rank || !props.p.major_name) {
    err.value = "请完整填写省份 / 科类 / 位次 / 专业";
    toast.show(err.value);
    return;
  }
  err.value = "";
  loading.value = true;
  evidenceOpen.value = false;   // 新结论默认收起证据，先看主结论
  try {
    res.value = await api.verify({
      province: props.p.province, subject: props.p.subject,
      user_rank: Number(props.p.user_rank), major_name: props.p.major_name,
    });
  } catch (e: any) {
    err.value = (e && e.message) ? e.message : "数据服务未连接，可在「我的」开启演示模式先体验";
  } finally {
    loading.value = false;
  }
}

// 暴露给父组件：批量结果点开某专业后，父写入 p.major_name 再调用 run()
defineExpose({ run });
</script>

<style scoped>
.section { margin-bottom: 24rpx; }
.section-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 14rpx; }
.h3 { font-size: 30rpx; font-weight: 600; color: var(--xf-text); }
.err { display: block; color: var(--xf-danger); font-size: 22rpx; margin-top: 10rpx; }
.actions { margin-top: 18rpx; }
.skel-card { margin-top: 16rpx; padding: 20rpx; background: var(--xf-surface); border: 1px solid var(--xf-line); }
.align { border-radius: 0; padding: 14rpx 16rpx; margin: 6rpx 0 14rpx; background: var(--xf-fill-2); border: 1px solid var(--xf-line); }
.align-label { display: block; font-size: 26rpx; font-weight: 700; color: var(--xf-text-2); }
.align-sub { display: block; margin-top: 6rpx; font-size: 21rpx; color: var(--xf-text-3); line-height: 1.6; }
.align-basis { display: block; margin-top: 6rpx; font-size: 20rpx; color: var(--xf-text-2); line-height: 1.6; }
.evidence-toggle { display: flex; justify-content: space-between; align-items: center; margin-top: 10rpx; padding-top: 10rpx; border-top: 1px solid var(--xf-line); }
.et-text { font-size: 21rpx; color: var(--xf-match); }
.et-arrow { font-size: 19rpx; color: var(--xf-match); }
.auth { border-radius: 0; padding: 14rpx 16rpx; margin-bottom: 16rpx; background: var(--xf-surface); border: 1px solid var(--xf-match); }
.auth-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 8rpx; }
.auth-line { display: block; font-size: 22rpx; color: var(--xf-text-2); line-height: 1.6; }
.auth-note { display: block; margin-top: 6rpx; font-size: 20rpx; color: var(--xf-text-2); line-height: 1.6; }
.reach { border-radius: 0; padding: 14rpx 16rpx; margin-bottom: 16rpx; border: 1px solid var(--xf-line); }
.reach-label { display: block; font-size: 26rpx; font-weight: 700; }
.reach-sub { display: block; margin-top: 6rpx; font-size: 21rpx; color: var(--xf-text-2); line-height: 1.7; }
.reach.out_of_reach { background: var(--xf-danger-soft); border-color: var(--xf-danger); }
.reach.out_of_reach .reach-label { color: var(--xf-danger); }
.reach.low { background: var(--xf-reach-soft); border-color: var(--xf-reach); }
.reach.low .reach-label { color: var(--xf-reach); }
.reach.mid { background: var(--xf-match-soft); border-color: var(--xf-match); }
.reach.mid .reach-label { color: var(--xf-match); }
.reach.high { background: var(--xf-safe-soft); border-color: var(--xf-safe); }
.reach.high .reach-label { color: var(--xf-safe); }
.oppo { margin-bottom: 20rpx; background: var(--xf-surface); border: 1px solid var(--xf-line); border-radius: 0; padding: 16rpx; }
.oppo-grid { display: flex; gap: 14rpx; margin-bottom: 14rpx; }
.oppo-col { flex: 1; background: var(--xf-fill-3); border: 1px solid var(--xf-line); border-radius: 0; padding: 14rpx; display: flex; flex-direction: column; }
.oppo-col.data { border-color: var(--xf-match); }
.oppo-tag { font-size: 23rpx; font-weight: 700; padding: 4rpx 10rpx; border-radius: 0; align-self: flex-start; margin-bottom: 10rpx; }
.oppo-tag.opinion { color: var(--xf-gold); background: var(--xf-gold-soft); }
.oppo-tag.data { color: var(--xf-match); background: var(--xf-match-soft); }
.oppo-src { font-size: 22rpx; color: var(--xf-text); line-height: 1.6; }
.oppo-g { font-size: 20rpx; color: var(--xf-safe); margin-top: 6rpx; }
.oppo-note { font-size: 20rpx; color: var(--xf-text-2); line-height: 1.6; margin-top: 8rpx; }
.oppo-tiers { display: flex; flex-wrap: wrap; gap: 8rpx; margin-top: 10rpx; }
.ot { font-size: 19rpx; padding: 4rpx 10rpx; border-radius: 999rpx; border: 1px solid var(--xf-match-soft); color: var(--xf-match); background: var(--xf-fill-3); }
.link { text-decoration: underline; cursor: pointer; }
.raw { margin-top: 6rpx; }
.raw-row { display: flex; align-items: center; gap: 10rpx; padding: 10rpx 12rpx; background: var(--xf-fill-3); border: 1px solid var(--xf-line); border-radius: 0; margin-bottom: 8rpx; }
.raw-u { font-size: 23rpx; color: var(--xf-text); font-weight: 600; flex: 1; }
.raw-t { font-size: 19rpx; color: var(--xf-gold); padding: 2rpx 8rpx; border-radius: 0; background: var(--xf-gold-soft); }
.raw-ds { font-size: 17rpx; padding: 2rpx 8rpx; border-radius: 0; }
.raw-ds.official { color: var(--xf-safe); background: var(--xf-safe-soft); }
.raw-ds.estimated_real { color: var(--xf-reach); background: var(--xf-reach-soft); }
.raw-r { font-size: 20rpx; color: var(--xf-text-2); }
.raw-go { font-size: 20rpx; color: var(--xf-match); }
.data-missing { margin-top: 6rpx; padding: 14rpx 16rpx; background: var(--xf-fill-2); border: 1px dashed var(--xf-reach); border-radius: 0; }
.dm-label { display: block; font-size: 24rpx; color: var(--xf-reach); font-weight: 700; }
.dm-sub { display: block; margin-top: 6rpx; font-size: 21rpx; color: var(--xf-text-2); line-height: 1.6; }
.block { margin-bottom: 20rpx; }
.block.warn { background: var(--xf-fill-2); border-radius: 0; padding: 14rpx 16rpx; }
.block-head { display: flex; align-items: baseline; justify-content: space-between; }
.bk { font-size: 24rpx; color: var(--xf-gold); font-weight: 600; display: block; margin-bottom: 8rpx; }
.bk-sub { font-size: 21rpx; color: var(--xf-text-3); }
.bt { font-size: 24rpx; color: var(--xf-text-2); line-height: 1.7; }
.chips { display: flex; flex-wrap: wrap; gap: 10rpx; }
.chip { font-size: 19rpx; padding: 4rpx 12rpx; border-radius: 0; background: var(--xf-fill-2); color: var(--xf-text-2); }
.dsrc { display: block; margin-top: 10rpx; font-size: 19rpx; color: var(--xf-text-4); line-height: 1.6; }
.tier { display: flex; align-items: center; justify-content: space-between; gap: 12rpx; padding: 14rpx 0; border-bottom: 1px solid var(--xf-line); }
.tier.best { background: var(--xf-gold-soft); }
.tier-name { display: flex; align-items: center; gap: 10rpx; }
.tt { font-size: 23rpx; font-weight: 600; color: var(--xf-text); }
.ts { font-size: 21rpx; color: var(--xf-text-2); flex: 1; text-align: right; }
.sg { font-size: 22rpx; color: var(--xf-text-2); line-height: 1.7; }
.skel-card :deep(.xf-skel) { display: block; height: 24rpx; border-radius: 0; background: var(--xf-fill-2); margin: 10rpx 0; animation: pulse 1.2s ease-in-out infinite; }
.skel-card :deep(.xf-skel-line--w40) { width: 40%; }
.skel-card :deep(.xf-skel-line--w70) { width: 70%; }
@keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: .5; } }
</style>
