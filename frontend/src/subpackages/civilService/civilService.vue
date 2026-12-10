<template>
  <wd-config-provider :theme="$theme.mode" :theme-vars="themeVars" :custom-style="$theme.style">
    <view class="page">
      <view class="xf-hero">
        <view class="xf-tile xf-tile--gold">
          <app-icon name="chart" color="gold" :size="36"></app-icon>
        </view>
        <view class="xf-hero-body">
          <text class="xf-h1">查考公</text>
          <text class="xf-sub">国考招录大盘、你的专业能报多少岗位。数字来自国家公务员局公告与职位表统计，均可溯源。</text>
        </view>
      </view>

      <!-- A1 可信度卡：考公数字口径（四档统一，来源逐条可点） -->
      <data-source-badge
        class="ov-badge"
        :data-source="overviewSource"
        :source-url="overviewSourceUrl"
        :year="2026"
      />

      <!-- 视图切换 -->
      <view class="seg">
        <view v-for="s in segs" :key="s.key" class="seg-item" :class="{ on: view === s.key }"
              @click="view = s.key">
          <text class="seg-text">{{ s.name }}</text>
        </view>
      </view>

      <!-- 屏1：总览 -->
      <block v-if="view === 'overview'">
        <view v-if="overviewLoading" class="xf-card">
          <view class="xf-empty"><text class="xf-empty-desc">加载中…</text></view>
        </view>
        <block v-else-if="overviewData && overviewData.ok">
          <view v-for="s in overviewData.summaries" :key="s.year" class="xf-card ov-card">
            <view class="ov-top">
              <text class="ov-year">{{ s.year }} 年度国考</text>
              <text class="src-badge" :class="'src-' + credOf(s.data_source).cls">
                {{ credOf(s.data_source).label }}
              </text>
            </view>
            <view class="ov-metrics">
              <view class="metric">
                <text class="m-v">{{ fmtNum(s.recruits) }}</text>
                <text class="m-k">招录人数</text>
              </view>
              <view class="metric">
                <text class="m-v">{{ s.ratio ? s.ratio + ':1' : '—' }}</text>
                <text class="m-k">报录比</text>
              </view>
              <view class="metric">
                <text class="m-v">{{ s.applicants ? fmtWan(s.applicants) : '待公布' }}</text>
                <text class="m-k">过审人数</text>
              </view>
            </view>
            <text class="ov-note">{{ s.note }}</text>
            <view v-if="s.source_url" class="foot-link" @click="open(s.source_url)">查看来源 ›</view>
          </view>
          <view class="xf-card">
            <text class="disclaim">{{ overviewData.note }}</text>
          </view>
        </block>
        <view v-else class="xf-card">
          <view class="xf-empty">
            <text class="xf-empty-title">暂无总览数据</text>
            <text class="xf-empty-desc">{{ overviewErr || '可在演示模式体验，或连接后端后重试。' }}</text>
          </view>
        </view>
      </block>

      <!-- 屏2：专业查询 -->
      <block v-if="view === 'major'">
        <view class="xf-card form">
          <text class="filter-k">输入你的专业名</text>
          <wd-input v-model="majorStr" placeholder="如：计算机科学与技术、会计学、法学" :clearable="false" />
          <view class="tag-row quick">
            <view v-for="q in quickMajors" :key="q" class="tag" @click="majorStr = q; doMajor()">{{ q }}</view>
          </view>
          <wd-button type="primary" block @click="doMajor" :loading="majorLoading">查考公出口</wd-button>
        </view>

        <view v-if="majorErr" class="err">{{ majorErr }}</view>

        <block v-if="majorData && majorData.ok">
          <view class="result-head">
            <text class="rh-title">{{ majorData.major }}</text>
            <text class="rh-sub">匹配到招录大类：{{ majorData.matched_category }}（{{ matchLabel(majorData.match_type) }}）</text>
          </view>
          <view v-for="s in majorData.stats" :key="s.year" class="xf-card mj-card">
            <view class="mj-top">
              <text class="mj-cat">{{ s.key }}</text>
              <text class="ease-badge" :class="'ease-' + easeKey(s.ease)">{{ s.ease }}</text>
            </view>
            <view class="mj-metrics">
              <view class="metric">
                <text class="m-v">{{ fmtNum(s.recruits) }}</text>
                <text class="m-k">该类招录人数</text>
              </view>
              <view class="metric">
                <text class="m-v">{{ s.share || '—' }}</text>
                <text class="m-k">备注</text>
              </view>
            </view>
            <view v-if="s.source_url" class="foot-link" @click="open(s.source_url)">查看来源 ›</view>
          </view>
          <view class="notes">
            <text v-for="(n, i) in majorData.notes" :key="i" class="note">· {{ n }}</text>
          </view>
        </block>
      </block>

      <!-- 屏3：易考度排行 -->
      <block v-if="view === 'ranking'">
        <view class="xf-card form">
          <view class="filter-row">
            <text class="filter-k">年份</text>
            <view class="tag-row">
              <view v-for="y in years" :key="y" class="tag" :class="{ on: rankYear === y }" @click="rankYear = y; doRanking()">{{ y }}</view>
            </view>
          </view>
          <view class="filter-row">
            <text class="filter-k">范围</text>
            <view class="tag-row">
              <view class="tag" :class="{ on: rankScope === 'major' }" @click="rankScope = 'major'; doRanking()">专业大类</view>
              <view class="tag" :class="{ on: rankScope === 'position' }" @click="rankScope = 'position'; doRanking()">热门岗位</view>
            </view>
          </view>
        </view>
        <view v-if="rankLoading" class="xf-card"><view class="xf-empty"><text class="xf-empty-desc">加载中…</text></view></view>
        <block v-else-if="rankData && rankData.ok">
          <view class="count">按招录人数排序 · 共 {{ rankData.count }} 个{{ rankScope === 'position' ? '热门岗位' : '专业大类' }}</view>
          <view v-for="(r, i) in rankData.rows" :key="r.key" class="xf-card rk-card">
            <view class="rk-top">
              <text class="rk-no">{{ i + 1 }}</text>
              <text class="rk-name">{{ r.key }}</text>
              <text class="ease-badge" :class="'ease-' + easeKey(r.ease)">{{ r.ease }}</text>
            </view>
            <view class="rk-bar"><view class="rk-bar-fill" :style="{ width: barWidth(r.recruits) }"></view></view>
            <view class="rk-foot">
              <text class="rk-num">招录 {{ fmtNum(r.recruits) }} 人</text>
              <text v-if="r.ratio_derived" class="rk-num">竞争比（估算）{{ r.ratio_derived }}:1</text>
              <text v-if="r.source_url" class="foot-link" @click="open(r.source_url)">来源 ›</text>
            </view>
          </view>
          <view class="xf-card"><text class="disclaim">{{ rankData.note }}</text></view>
        </block>
        <view v-else class="xf-card">
          <view class="xf-empty">
            <text class="xf-empty-title">{{ rankErr || '暂无排行数据' }}</text>
            <text class="xf-empty-desc">切换年份或连接后端后重试。</text>
          </view>
        </view>
      </block>
    </view>
  </wd-config-provider>
</template>

<script setup lang="ts">
import { ref, onMounted } from "vue";
import { onLoad } from "@dcloudio/uni-app";
import { api } from "@/utils/api";
import { computed } from "vue";
import { useToast } from "wot-design-uni";
import { themeVars, credMeta } from "@/utils/theme";

const toast = useToast();

// A1：四档口径统一走 theme.credMeta
function credOf(ds: string) { return credMeta(ds); }
// 页首汇总可信度卡：总览里只要有官方公告行即标官方档，来源取第一条官方链接
const overviewSource = computed(() => {
  const ss = (overviewData.value && overviewData.value.summaries) || [];
  if (ss.some((s: any) => s.data_source === "official")) return "official";
  if (ss.some((s: any) => s.data_source === "real" || s.data_source === "third_party_text")) return "real";
  return "estimated";
});
const overviewSourceUrl = computed(() => {
  const ss = (overviewData.value && overviewData.value.summaries) || [];
  const hit = ss.find((s: any) => s.data_source === "official" && s.source_url);
  return hit ? hit.source_url : "";
});

const segs = [
  { key: "overview", name: "招录大盘" },
  { key: "major", name: "专业能报" },
  { key: "ranking", name: "易考排行" },
];
const view = ref("overview");
const years = ref([2026, 2027, 2025, 2022]);
const quickMajors = ref(["计算机科学与技术", "软件工程", "会计学", "法学", "经济学", "财政学"]);

const overviewData = ref<any>(null);
const overviewLoading = ref(false);
const overviewErr = ref("");
const majorStr = ref("");
const majorData = ref<any>(null);
const majorLoading = ref(false);
const majorErr = ref("");
const rankYear = ref(2026);
const rankScope = ref<"major" | "position">("major");
const rankData = ref<any>(null);
const rankLoading = ref(false);
const rankErr = ref("");

function fmtNum(n: any) { return n ? Number(n).toLocaleString() : "—"; }
function fmtWan(n: any) {
  const v = Number(n);
  return v >= 10000 ? (v / 10000).toFixed(1) + " 万" : v.toLocaleString();
}
function matchLabel(t: any) {
  return ({ exact: "精确命中", category: "专业大类映射", fuzzy: "模糊匹配" } as any)[t] || t;
}
function easeKey(e: any) {
  return ({ "岗位充裕": "ample", "较易": "easy", "中等": "mid", "竞争集中": "hard" } as any)[e] || "mid";
}
function barWidth(recruits: any) {
  const max = (rankData.value && rankData.value.rows && rankData.value.rows[0] && rankData.value.rows[0].recruits) || 1;
  return Math.max(4, Math.round(100 * Number(recruits) / max)) + "%";
}
function open(url: any) {
  // #ifdef H5
  window.open(url, "_blank");
  // #endif
  // #ifndef H5
  uni.setClipboardData({ data: url, success: () => toast.show("链接已复制") });
  // #endif
}

async function loadOverview() {
  overviewLoading.value = true;
  overviewErr.value = "";
  try {
    const r = await api.civilOverview();
    overviewData.value = r as any;
    if (!r || !(r as any).ok) overviewErr.value = ((r as any) && (r as any).error) || "暂无数据";
  } catch (e) {
    overviewErr.value = (e as any).message || "加载失败";
  } finally {
    overviewLoading.value = false;
  }
}

async function doMajor() {
  majorErr.value = "";
  majorData.value = null;
  const m = (majorStr.value || "").trim();
  if (!m) { majorErr.value = "请输入专业名"; return; }
  majorLoading.value = true;
  try {
    const r = await api.civilByMajor(m);
    if (r && (r as any).ok) majorData.value = r as any;
    else majorErr.value = ((r as any) && (r as any).error) || "暂无该专业的考公数据";
  } catch (e) {
    majorErr.value = (e as any).message || "加载失败";
  } finally {
    majorLoading.value = false;
  }
}

async function doRanking() {
  rankErr.value = "";
  rankData.value = null;
  rankLoading.value = true;
  try {
    const r = await api.civilRanking({ scope: rankScope.value, year: rankYear.value, limit: 15 });
    if (r && (r as any).ok) rankData.value = r as any;
    else rankErr.value = ((r as any) && (r as any).error) || "暂无排行数据";
  } catch (e) {
    rankErr.value = (e as any).message || "加载失败";
  } finally {
    rankLoading.value = false;
  }
}

onMounted(() => {
  loadOverview();
  doRanking();
});
// 从图谱页「考公出口」带专业名进入：直接切到专业查询屏并自动查
onLoad((opts) => {
  const m = opts && opts.major ? decodeURIComponent(opts.major) : "";
  if (m) {
    majorStr.value = m;
    view.value = "major";
    doMajor();
  }
});
</script>

<style scoped>
.page { padding: 24rpx 24rpx 60rpx; }
.xf-hero { display: flex; gap: 18rpx; align-items: flex-start; padding: 12rpx 8rpx 24rpx; }
.xf-tile { width: 72rpx; height: 72rpx; border-radius: 0; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
.xf-tile--gold { background: var(--xf-gold-soft); border: 1px solid var(--xf-gold); }
.xf-hero-body { display: flex; flex-direction: column; gap: 6rpx; }
.xf-h1 { font-size: 40rpx; font-weight: 700; color: var(--xf-gold); }
.xf-sub { font-size: 23rpx; color: var(--xf-text-3); line-height: 1.6; }

.seg { display: flex; gap: 12rpx; margin-bottom: 18rpx; }
.seg-item { flex: 1; text-align: center; padding: 16rpx 0; border-radius: 999rpx; background: var(--xf-surface); border: 1px solid var(--xf-line); }
.seg-item.on { background: var(--xf-gold-soft); border-color: var(--xf-gold); }
.seg-text { font-size: 26rpx; color: var(--xf-text-3); }
.seg-item.on .seg-text { color: var(--xf-gold); font-weight: 600; }

.xf-card { background: var(--xf-surface); border: 1px solid var(--xf-line); border-radius: 0; padding: 22rpx; margin-bottom: 18rpx; }
.xf-empty { display: flex; flex-direction: column; align-items: center; gap: 12rpx; padding: 40rpx 0; }
.xf-empty-title { font-size: 26rpx; color: var(--xf-text-2); }
.xf-empty-desc { font-size: 22rpx; color: var(--xf-text-4); }
.form { display: flex; flex-direction: column; gap: 16rpx; }
.filter-row { display: flex; align-items: center; gap: 16rpx; flex-wrap: wrap; }
.filter-k { font-size: 23rpx; color: var(--xf-gold); flex-shrink: 0; }
.tag-row { display: flex; flex-wrap: wrap; gap: 12rpx; }
.tag-row.quick { margin: 4rpx 0; }
.tag { font-size: 21rpx; padding: 8rpx 18rpx; border-radius: 999rpx; border: 1px solid var(--xf-line); color: var(--xf-text-3); background: var(--xf-bg); }
.tag.on { border-color: var(--xf-accent); color: var(--xf-accent); background: var(--xf-gold-soft); }
.err { color: var(--xf-danger-text); font-size: 23rpx; padding: 12rpx; }

.ov-top, .mj-top, .rk-top { display: flex; align-items: center; justify-content: space-between; gap: 12rpx; }
.ov-year { font-size: 28rpx; font-weight: 600; color: var(--xf-text); }
.src-badge { font-size: 19rpx; padding: 4rpx 12rpx; border-radius: 999rpx; }
.src-official { color: var(--xf-official); border: 1px solid var(--xf-official); }
.src-real { color: var(--xf-real); border: 1px solid var(--xf-real); }
.src-est { color: var(--xf-est); border: 1px solid var(--xf-est); }
.ov-badge { display: block; margin-bottom: 18rpx; }
.ov-metrics, .mj-metrics { display: flex; gap: 24rpx; margin: 18rpx 0; }
.metric { display: flex; flex-direction: column; gap: 4rpx; }
.m-v { font-size: 32rpx; font-weight: 700; color: var(--xf-gold); }
.m-k { font-size: 19rpx; color: var(--xf-text-4); }
.ov-note { display: block; font-size: 21rpx; color: var(--xf-text-3); line-height: 1.65; }
.disclaim { display: block; font-size: 20rpx; color: var(--xf-text-4); line-height: 1.65; }
.foot-link { font-size: 21rpx; color: var(--xf-match); margin-top: 12rpx; }

.result-head { display: flex; flex-direction: column; gap: 6rpx; margin: 8rpx 0 18rpx; }
.rh-title { font-size: 28rpx; font-weight: 600; color: var(--xf-text); }
.rh-sub { font-size: 21rpx; color: var(--xf-text-3); }
.mj-cat { font-size: 26rpx; font-weight: 600; color: var(--xf-text); }
.ease-badge { font-size: 20rpx; padding: 4rpx 14rpx; border-radius: 999rpx; }
.ease-ample { color: var(--xf-safe); background: var(--xf-safe-soft); }
.ease-easy { color: #4A7A8C; background: var(--xf-safe-soft); }
.ease-mid { color: var(--xf-gold); background: var(--xf-gold-soft); }
.ease-hard { color: var(--xf-danger); background: var(--xf-danger-soft); }
.notes { display: flex; flex-direction: column; gap: 8rpx; margin-top: 16rpx; }
.note { font-size: 20rpx; color: var(--xf-text-4); line-height: 1.6; }

.count { font-size: 22rpx; color: var(--xf-text-4); margin: 6rpx 0 14rpx; }
.rk-no { font-size: 24rpx; color: var(--xf-gold); font-weight: 700; width: 44rpx; }
.rk-name { font-size: 25rpx; color: var(--xf-text); flex: 1; }
.rk-bar { height: 10rpx; background: var(--xf-bg); border-radius: 999rpx; margin: 14rpx 0 10rpx; overflow: hidden; }
.rk-bar-fill { height: 100%; background: linear-gradient(90deg, var(--xf-gold-dim), var(--xf-accent)); border-radius: 999rpx; }
.rk-foot { display: flex; justify-content: space-between; align-items: center; }
.rk-num { font-size: 21rpx; color: var(--xf-text-3); }
.rk-foot .foot-link { margin-top: 0; }
</style>
