<template>
  <view class="mil-hero">
    <text class="mil-count">2026 · {{ milGraph.total || 22 }} 所招生军校</text>
    <text class="mil-src">名单：阳光高考 · 各省考试院 · 军校招生公众号（三源核实）</text>
    <text v-if="milGraph.qualification_note" class="mil-qual">⚠ {{ milGraph.qualification_note }}</text>
  </view>

  <view v-if="milLoading" class="empty">正在加载军校图谱…</view>
  <view v-else-if="!milGraph.groups || !milGraph.groups.length" class="empty">军校图谱暂不可用，稍后再试。</view>

  <view v-for="g in milGraph.groups" :key="g.key" class="mil-group">
    <view class="mil-group-head">
      <text class="mil-group-name">{{ g.label }}</text>
      <text class="mil-group-count">{{ g.count }} 所</text>
    </view>
    <view class="mil-grid">
      <view v-for="m in g.military" :key="m.code" class="mil-card">
        <view class="mil-card-head">
          <text class="mil-name">{{ m.name }}</text>
          <wd-tag v-if="m.is_985" type="danger" plain size="small">985</wd-tag>
          <wd-tag v-else-if="m.is_211" type="warning" plain size="small">211</wd-tag>
        </view>
        <view class="mil-meta">
          <text class="mil-city">{{ m.city }}</text>
          <text v-if="m.aliases && m.aliases.length" class="mil-alias">旧名：{{ m.aliases.join(' / ') }}</text>
        </view>
        <text v-if="m.note" class="mil-note">{{ m.note }}</text>
        <view class="mil-acts">
          <text v-if="m.website_grade" class="mil-link" @click="open(m.website)">院校官网 ↗</text>
          <text v-if="m.detail_url" class="mil-link" @click="open(m.detail_url)">院校详情 ↗</text>
          <text class="mil-link" @click="open(m.source_url)">官方名单 ↗</text>
        </view>
      </view>
    </view>
  </view>

  <view v-if="milGraph.cross_checks && milGraph.cross_checks.length" class="mil-checks">
    <text class="mil-checks-title">核实来源</text>
    <view v-for="(c, i) in milGraph.cross_checks" :key="i" class="mil-check-item">
      <text>{{ c.org }}</text>
      <text v-if="c.url" class="mil-link" @click="open(c.url)">查看 ↗</text>
      <text v-else class="mil-note">（公众号）</text>
    </view>
  </view>

  <!-- M4c 军校录取分（生长军官学员 × 选考科目） -->
  <view class="score-block">
    <text class="score-title">军校录取分查询（生长军官学员）</text>
    <text class="mil-src">按省份 × 年份 × 选考科目；最高/平均/最低/特控线，逐校可点来源</text>
    <view class="score-filters">
      <wd-input v-model="scoreQuery.province" placeholder="省份（如 湖南）" clearable size="small"></wd-input>
      <wd-input v-model="scoreQuery.year" placeholder="年份（如 2026）" clearable size="small"></wd-input>
    </view>
    <view v-if="milScoresLoading" class="empty">正在加载录取分…</view>
    <view v-else-if="!scoreRows.length" class="score-empty">
      <text>暂无经官方转录的录取分数据（当前 {{ milScores.coverage ? milScores.coverage.total : 0 }} 条）。</text>
      <text class="mil-note">官方逐校分数表多为图片/PDF，需人工转录并经存证后才标「官方」；未转录前不臆造分数。可从上方各校「院校详情/官网」入口查当年官方公布值。</text>
    </view>
    <view v-else class="score-table">
      <view v-for="(r, i) in scoreRows" :key="i" class="score-row">
        <text class="score-school">{{ r.code }} · {{ r.province }} {{ r.year }}</text>
        <text class="score-line">{{ r.candidate_type }} · {{ r.subject_combo || '未标注选科' }}</text>
        <text class="score-nums">最高 {{ r.max_score }} / 平均 {{ r.avg_score }} / 最低 {{ r.min_score }} / 特控线 {{ r.control_line }}</text>
        <view class="score-flags">
          <wd-tag v-if="r.official_display" type="success" plain size="small">官方</wd-tag>
          <wd-tag v-else type="warning" plain size="small">参考</wd-tag>
          <wd-tag v-if="r.control_line_check && r.control_line_check.status === 'mismatch'" type="danger" plain size="small">特控线存疑</wd-tag>
        </view>
        <text v-if="r.source_url" class="mil-link" @click="open(r.source_url)">分数来源 ↗</text>
      </view>
    </view>
  </view>
  <text class="mil-disclaimer">军校在提前批录取，须通过政审/体检/面试；位次仅供参考，不构成录取结论。以当年官方公布为准。</text>
  <wd-toast />
</template>

<script setup lang="ts">
import { ref, computed, reactive } from "vue";
import { onLoad } from "@dcloudio/uni-app";
import { useToast } from "wot-design-uni";
import { api } from "@/utils/api";

const toast = useToast();
const milGraph = ref<Record<string, any>>({});
const milLoading = ref(false);
const milScores = ref<Record<string, any>>({});
const milScoresLoading = ref(false);
const scoreQuery = reactive({ year: "", province: "" });
const scoreRows = computed(() => {
  let rows = milScores.value.rows || [];
  if (scoreQuery.year) rows = rows.filter((r: any) => String(r.year) === String(scoreQuery.year));
  if (scoreQuery.province) rows = rows.filter((r: any) => r.province === scoreQuery.province);
  return rows;
});

async function loadMilitary() {
  milLoading.value = true;
  try {
    const r: any = await api.militaryGraph();
    if (r && r.ok) milGraph.value = r;
  } catch (e) {
    milGraph.value = {};
  } finally {
    milLoading.value = false;
  }
}
async function loadMilitaryScores() {
  milScoresLoading.value = true;
  try {
    const r: any = await api.militaryScores();
    if (r && r.ok) milScores.value = r;
  } catch (e) {
    milScores.value = {};
  } finally {
    milScoresLoading.value = false;
  }
}
function open(u: any) {
  // #ifdef H5
  window.open(u, "_blank");
  // #endif
  // #ifndef H5
  uni.setClipboardData({ data: u, success: () => toast.show("链接已复制，请在浏览器打开") });
  // #endif
}

onLoad(() => {
  loadMilitary();
  loadMilitaryScores();
});
</script>

<style scoped>
.empty { margin-top: 40rpx; text-align: center; font-size: 24rpx; color: var(--xf-text-4); }
.mil-hero { padding: 8rpx 4rpx 18rpx; border-bottom: 1px solid var(--xf-line); margin-bottom: 18rpx; }
.mil-count { font-size: 30rpx; font-weight: 700; color: var(--xf-gold); }
.mil-src { display: block; margin-top: 8rpx; font-size: 21rpx; color: var(--xf-text-3); }
.mil-qual { display: block; margin-top: 10rpx; font-size: 21rpx; color: var(--xf-danger); line-height: 1.6; }
.mil-group { margin-bottom: 22rpx; }
.mil-group-head { display: flex; align-items: baseline; gap: 12rpx; margin-bottom: 12rpx; }
.mil-group-name { font-size: 27rpx; font-weight: 600; color: var(--xf-reach); }
.mil-group-count { font-size: 20rpx; color: var(--xf-text-4); }
.mil-grid { display: flex; flex-direction: column; gap: 12rpx; }
.mil-card { background: var(--xf-surface); border: 1px solid var(--xf-line); padding: 18rpx 20rpx; }
.mil-card-head { display: flex; align-items: center; gap: 10rpx; }
.mil-name { font-size: 26rpx; font-weight: 600; color: var(--xf-text); }
.mil-meta { display: flex; flex-wrap: wrap; gap: 14rpx; margin-top: 8rpx; }
.mil-city { font-size: 21rpx; color: var(--xf-text-3); }
.mil-alias { font-size: 20rpx; color: var(--xf-match); }
.mil-note { display: block; margin-top: 8rpx; font-size: 20rpx; color: var(--xf-est); line-height: 1.5; }
.mil-acts { display: flex; flex-wrap: wrap; gap: 20rpx; margin-top: 12rpx; }
.mil-link { font-size: 21rpx; color: var(--xf-gold); text-decoration: underline; }
.mil-checks { margin-top: 24rpx; padding: 18rpx 20rpx; background: var(--xf-surface); border: 1px solid var(--xf-line); }
.mil-checks-title { display: block; font-size: 24rpx; font-weight: 600; color: var(--xf-gold); margin-bottom: 10rpx; }
.mil-check-item { display: flex; justify-content: space-between; align-items: center; gap: 12rpx; padding: 8rpx 0; font-size: 21rpx; color: var(--xf-text-3); }
.score-block { margin-top: 24rpx; padding: 18rpx 20rpx; background: var(--xf-surface); border: 1px solid var(--xf-line); }
.score-title { display: block; font-size: 26rpx; font-weight: 600; color: var(--xf-gold); margin-bottom: 8rpx; }
.score-filters { display: flex; gap: 14rpx; margin: 12rpx 0; }
.score-empty { display: flex; flex-direction: column; gap: 8rpx; padding: 16rpx 0; font-size: 22rpx; color: var(--xf-text-3); line-height: 1.5; }
.score-table { margin-top: 8rpx; }
.score-row { display: flex; flex-direction: column; gap: 6rpx; padding: 14rpx 0; border-bottom: 1px solid var(--xf-line); }
.score-school { font-size: 23rpx; font-weight: 600; color: var(--xf-text); }
.score-line { font-size: 21rpx; color: var(--xf-text-3); }
.score-nums { font-size: 22rpx; color: var(--xf-text-2); }
.score-flags { display: flex; gap: 10rpx; }
.mil-disclaimer { display: block; margin-top: 18rpx; font-size: 20rpx; color: var(--xf-text-4); line-height: 1.6; }
</style>
