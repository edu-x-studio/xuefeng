<template>
  <wd-config-provider :theme="$theme.mode" :theme-vars="themeVars" :custom-style="$theme.style">
    <view class="page">
      <view class="xf-hero">
        <view class="xf-tile xf-tile--gold">
          <app-icon name="chart" color="#ffd24d" :size="36"></app-icon>
        </view>
        <view class="xf-hero-body">
          <text class="xf-h1">同分去向</text>
          <text class="xf-sub">和你位次接近的人，去年实际去了哪些学校。基于院校投档线，可按位次范围放宽。</text>
        </view>
      </view>

      <!-- 查询表单 -->
      <view class="xf-card form">
        <view class="filter-row">
          <text class="filter-k">省份</text>
          <scroll-view class="chips" scroll-x="true">
            <view v-for="p in provinces" :key="p" class="chip" :class="{ on: p === province }" @click="province = p">{{ p }}</view>
          </scroll-view>
        </view>
        <view class="filter-row">
          <text class="filter-k">科类</text>
          <view class="tag-row">
            <view v-for="s in subjects" :key="s" class="tag" :class="{ on: s === subject }" @click="subject = s">{{ s }}</view>
          </view>
        </view>
        <view class="filter-row">
          <text class="filter-k">位次</text>
          <wd-input v-model="rankStr" type="number" placeholder="输入你的全省位次" :clearable="false" />
        </view>
        <view class="filter-row">
          <text class="filter-k">范围</text>
          <view class="tag-row">
            <view v-for="d in deltas" :key="d" class="tag" :class="{ on: delta === d }" @click="delta = d">±{{ d }}</view>
          </view>
        </view>
        <wd-button type="primary" block @click="doSearch" :loading="loading">看看同分的人去了哪</wd-button>
        <view class="form-hint">位次越小越靠前。留空年份时自动取该省最新有投档线的年份。</view>
      </view>

      <view v-if="err" class="err">
        <app-icon name="alert" color="#ff8787" :size="26"></app-icon>
        <text class="err-t">{{ err }}</text>
        <sync-action v-if="isMissingData" target="school_lines" :province="province" label="同步该校投档线" @done="onSynced"></sync-action>
      </view>

      <!-- 结果 -->
      <block v-if="result && result.ok">
        <view class="result-head">
          <text class="rh-title">{{ province }} · {{ subject }} · {{ result.year }} 年</text>
          <text class="rh-sub">在你位次 ±{{ result.delta }} 内匹配到 {{ result.count }} 所院校</text>
        </view>

        <!-- A1 可信度卡：按本批结果里是否含官方行聚合四档口径 -->
        <data-source-badge
          class="result-badge"
          :data-source="resultSource"
          :source-url="resultSourceUrl"
          :year="result.year"
        />

        <view class="legend">
          <text class="lg-item"><text class="dot dot-ahead"></text>冲（院校位次更靠前）</text>
          <text class="lg-item"><text class="dot dot-near"></text>稳（同档）</text>
          <text class="lg-item"><text class="dot dot-behind"></text>保（院校位次更靠后）</text>
        </view>

        <view v-for="row in result.rows" :key="row.university + row.group_code" class="xf-card school">
          <view class="school-top">
            <text class="school-name">{{ row.university }}</text>
            <text class="school-badge" :class="'band-' + row.band">{{ bandLabel(row.band) }}</text>
          </view>
          <view class="school-metrics">
            <view class="metric">
              <text class="m-v">{{ row.min_score || '—' }}</text>
              <text class="m-k">最低分</text>
            </view>
            <view class="metric">
              <text class="m-v">{{ fmtRank(row.min_rank) }}</text>
              <text class="m-k">最低位次</text>
            </view>
            <view class="metric">
              <text class="m-v" :class="gapCls(row.gap_rank)">{{ fmtGap(row.gap_rank) }}</text>
              <text class="m-k">与你的位次差</text>
            </view>
          </view>
          <view class="school-foot">
            <text class="src-badge" :class="'src-' + credOf(row.data_source).cls">
              {{ credOf(row.data_source).label }}
            </text>
            <text v-if="row.batch" class="foot-batch">{{ row.batch }}</text>
            <text v-if="row.source_url" class="foot-link" @click="open(row.source_url)">查看来源 ›</text>
          </view>
        </view>

        <view class="notes">
          <text v-for="(n, i) in result.notes" :key="i" class="note">· {{ n }}</text>
        </view>
      </block>

      <view v-else-if="!loading" class="xf-card">
        <view class="xf-empty">
          <app-icon name="info" color="#4b515b" :size="56"></app-icon>
          <text class="xf-empty-title">输入位次，看看同分去向</text>
          <text class="xf-empty-desc">数据来自院校投档线，未导入投档线的省份会提示暂无。</text>
        </view>
      </view>
    </view>
  </wd-config-provider>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from "vue";
import { api } from "@/utils/api";
import { useToast } from "wot-design-uni";
import { themeVars, credMeta } from "@/utils/theme";
import { getProfile, PROFILE_OPTIONS } from "@/utils/profile";

const toast = useToast();

// 省份复用全局 31 省口径（与八连问、我的档案一致），避免未列出的省份选不到
const provinces = ref<string[]>([...PROFILE_OPTIONS.provinces]);
const subjects = ref(["物理类", "历史类", "综合/未改革"]);
const deltas = ref([1000, 3000, 5000, 10000]);
const province = ref("河南");
const subject = ref("物理类");
const rankStr = ref("");
const delta = ref(3000);
const loading = ref(false);
const err = ref("");
const result = ref<any>(null);

// 错误文案判定为「数据缺失」时才显示同步按钮（而非输入错误/网络错误）
const isMissingData = computed(() =>
  /暂无|未导入|没有|未收录|未覆盖|无数据/.test(err.value));
function onSynced() { doSearch(); }

// A1：行内/汇总四档口径统一走 theme.credMeta
function credOf(ds: string) { return credMeta(ds); }
const resultSource = computed(() => {
  const rows = (result.value && result.value.rows) || [];
  // 汇总取最高档：任一官方行 → official；否则真实抓取 → real；否则估算
  if (rows.some((r: any) => r.data_source === "official")) return "official";
  if (rows.some((r: any) => r.data_source === "real")) return "real";
  return "estimated_real";
});
const resultSourceUrl = computed(() => {
  const rows = (result.value && result.value.rows) || [];
  const official = rows.find((r: any) => r.data_source === "official" && r.source_url);
  return official ? official.source_url : "";
});

function bandLabel(b: any) {
  return ({ ahead: "冲", near: "稳", behind: "保" } as any)[b] || b;
}
function fmtRank(n: any) {
  return n ? Number(n).toLocaleString() : "—";
}
function fmtGap(g: any) {
  const n = Number(g);
  return n === 0 ? "同位次" : (n < 0 ? "靠前 " : "靠后 ") + Math.abs(n).toLocaleString();
}
function gapCls(g: any) {
  const n = Number(g);
  return n < 0 ? "gap-ahead" : n > 0 ? "gap-behind" : "gap-near";
}
function open(url: any) {
  // #ifdef H5
  window.open(url, "_blank");
  // #endif
  // #ifndef H5
  uni.setClipboardData({ data: url, success: () => toast.show("链接已复制") });
  // #endif
}

async function doSearch() {
  err.value = "";
  result.value = null;
  const rank = Number(rankStr.value);
  if (!rank || rank < 1) {
    err.value = "请输入有效的全省位次（正整数）";
    return;
  }
  loading.value = true;
  try {
    const r = await api.sameRankSchools({
      province: province.value,
      subject: subject.value,
      rank,
      delta: delta.value,
    });
    if (r && (r as any).ok) {
      result.value = r;
    } else {
      err.value = ((r as any) && (r as any).error) || "暂未匹配到同分院校";
    }
  } catch (e) {
    err.value = e && (e as any).message ? (e as any).message : "查询失败，请稍后重试";
  } finally {
    loading.value = false;
  }
}

onMounted(() => {
  try {
    const p = getProfile();
    if (p && p.province) province.value = p.province;
    if (p && p.subject) {
      const s = String(p.subject);
      subject.value = s.indexOf("综合") >= 0 ? "综合/未改革" : (s.indexOf("历史") >= 0 ? "历史类" : "物理类");
    }
    if (p && p.rank) rankStr.value = String(p.rank);
  } catch (e) { /* 无档案时用默认值 */ }
});
</script>

<style scoped>
.page { padding: 32rpx 28rpx 80rpx; min-height: 100vh; background: var(--xf-bg); }
.xf-hero { display: flex; gap: 24rpx; align-items: flex-start; margin-bottom: 32rpx; }
.xf-hero-body { flex: 1; }
.xf-h1 { display: block; font-size: 48rpx; font-weight: 700; color: var(--xf-text); }
.xf-sub { display: block; margin-top: 12rpx; font-size: 25rpx; color: var(--xf-text-3); line-height: 1.6; }
.xf-card { background: var(--xf-surface); border: 1rpx solid var(--xf-line); border-radius: var(--xf-r-md); padding: 28rpx; margin-bottom: 24rpx; }
.form { display: flex; flex-direction: column; gap: 20rpx; }
.filter-row { display: flex; align-items: center; gap: 16rpx; min-height: 64rpx; }
.filter-k { width: 88rpx; flex-shrink: 0; font-size: 26rpx; color: var(--xf-text-3); }
.chips { flex: 1; white-space: nowrap; }
.chip { display: inline-block; padding: 10rpx 24rpx; margin-right: 12rpx; font-size: 26rpx; color: var(--xf-text-2); border: 1rpx solid var(--xf-line); border-radius: 100rpx; }
.chip.on { color: #FFFFFF; background: var(--xf-accent); border-color: var(--xf-accent); font-weight: 600; }
.tag-row { display: flex; flex-wrap: wrap; gap: 12rpx; }
.tag { padding: 10rpx 24rpx; font-size: 26rpx; color: var(--xf-text-2); border: 1rpx solid var(--xf-line); border-radius: 100rpx; }
.tag.on { color: #FFFFFF; background: var(--xf-accent); border-color: var(--xf-accent); font-weight: 600; }
.form-hint { font-size: 23rpx; color: var(--xf-text-3); line-height: 1.5; }
.err { display: flex; align-items: center; gap: 12rpx; padding: 24rpx; margin-bottom: 24rpx; background: var(--xf-danger-soft); border: 1rpx solid var(--xf-danger); border-radius: var(--xf-r-md); }
.err-t { font-size: 26rpx; color: #A20000; line-height: 1.5; }
.result-head { margin: 8rpx 0 20rpx; }
.rh-title { display: block; font-size: 32rpx; font-weight: 700; color: var(--xf-text); }
.rh-sub { display: block; margin-top: 8rpx; font-size: 24rpx; color: var(--xf-text-3); }
.legend { display: flex; flex-wrap: wrap; gap: 20rpx; margin-bottom: 20rpx; }
.lg-item { display: flex; align-items: center; gap: 8rpx; font-size: 23rpx; color: var(--xf-text-3); }
.dot { width: 16rpx; height: 16rpx; border-radius: 50%; }
.dot-ahead { background: #D35224; }
.dot-near { background: var(--xf-gold); }
.dot-behind { background: var(--xf-safe); }
.school-top { display: flex; align-items: center; justify-content: space-between; margin-bottom: 20rpx; }
.school-name { font-size: 30rpx; font-weight: 600; color: var(--xf-text); }
.school-badge { font-size: 22rpx; padding: 6rpx 18rpx; border-radius: 100rpx; }
.band-ahead { color: #D35224; background: var(--xf-danger-soft); }
.band-near { color: var(--xf-gold); background: var(--xf-gold-soft); }
.band-behind { color: var(--xf-safe); background: var(--xf-safe-soft); }
.school-metrics { display: flex; gap: 12rpx; }
.metric { flex: 1; background: var(--xf-bg); border-radius: 0; padding: 16rpx 8rpx; text-align: center; }
.m-v { display: block; font-size: 30rpx; font-weight: 700; color: var(--xf-text); }
.m-k { display: block; margin-top: 6rpx; font-size: 22rpx; color: var(--xf-text-3); }
.gap-ahead { color: #D35224; }
.gap-near { color: var(--xf-gold); }
.gap-behind { color: var(--xf-safe); }
.school-foot { display: flex; align-items: center; flex-wrap: wrap; gap: 16rpx; margin-top: 20rpx; }
.src-badge { font-size: 21rpx; padding: 6rpx 16rpx; border-radius: 0; }
.src-official { color: var(--xf-official); background: var(--xf-safe-soft); }
.src-real { color: var(--xf-real); background: var(--xf-match-soft); }
.src-est { color: var(--xf-text-3); background: var(--xf-fill-2); }
.result-badge { display: block; margin-bottom: 18rpx; }
.foot-batch { font-size: 22rpx; color: var(--xf-text-3); }
.foot-link { font-size: 22rpx; color: var(--xf-match); margin-left: auto; }
.notes { margin-top: 8rpx; }
.note { display: block; font-size: 22rpx; color: var(--xf-text-3); line-height: 1.6; margin-bottom: 8rpx; }
.xf-empty { display: flex; flex-direction: column; align-items: center; padding: 60rpx 20rpx; gap: 16rpx; }
.xf-empty-title { font-size: 30rpx; color: var(--xf-text-2); font-weight: 600; }
.xf-empty-desc { font-size: 24rpx; color: var(--xf-text-3); text-align: center; line-height: 1.5; }
</style>
