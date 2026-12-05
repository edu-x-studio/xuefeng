<template>
  <wd-popup v-model="inner" position="bottom" :safe-area-inset-bottom="true"
            custom-style="height:82vh;border-radius:0">
    <view class="cv">
      <view class="cv-head">
        <text class="cv-title">数据覆盖地图</text>
        <text class="cv-close" @click="inner = false">关闭 ✕</text>
      </view>
      <scroll-view class="cv-body" scroll-y="true">
        <view v-if="loading" class="cv-tip">加载中…</view>
        <view v-else-if="err" class="cv-tip cv-err">{{ err }}</view>
        <block v-else-if="data">
          <view class="cv-lead">
            <text class="cv-lead-t">覆盖概览（2022–2026 × 31 省）</text>
            <text class="cv-lead-v">省控线 {{ data.summary.control_line_pct }}% · 一分一段表 {{ data.summary.rank_table_pct }}%</text>
            <text class="cv-lead-s">数据版本 {{ data.data_date }}</text>
          </view>

          <view class="cv-legend">
            <view class="cv-lg"><view class="cv-dot cv-dot--both"></view><text>两项都有</text></view>
            <view class="cv-lg"><view class="cv-dot cv-dot--cl"></view><text>仅省控线</text></view>
            <view class="cv-lg"><view class="cv-dot cv-dot--none"></view><text>缺一分段</text></view>
          </view>

          <view v-for="row in data.matrix" :key="row.year" class="cv-year">
            <text class="cv-year-t">{{ row.year }} 年</text>
            <view class="cv-grid">
              <view v-for="prov in data.provinces" :key="prov" class="cv-cell"
                    :class="cellClass(row, prov)" @click="onCell(row, prov)">
                <text class="cv-cell-t">{{ prov }}</text>
              </view>
            </view>
          </view>

          <!-- 点缺口格：显示原因 + 可点考试院链接，人工可直接进去操作 -->
          <view v-if="pick" class="cv-pick">
            <text class="cv-pick-t">{{ pick.year }} 年 · {{ pick.province }}</text>
            <text class="cv-pick-r">缺口原因：{{ reasonLabel(pick.cell.rank_gap_reason) }}</text>
            <text v-if="pick.cell.source_url" class="cv-pick-link" @click="openLink(pick.cell.source_url)">
              打开考试院原表页 ↗
            </text>
            <text v-else class="cv-pick-n">该缺口暂无登记的可点链接</text>
            <text class="cv-pick-x" @click="pick = null">收起 ✕</text>
          </view>

          <view class="cv-sec">
            <text class="cv-h3">为什么有些省没有一分一段表？</text>
            <view v-for="(label, key) in data.gap_reason_labels" :key="key" class="cv-reason">
              <text class="cv-rk">{{ label }}</text>
            </view>
          </view>

          <view class="cv-sec cv-caveat">
            <text class="cv-p">{{ data.caveat }}</text>
          </view>
        </block>
      </scroll-view>
    </view>
  </wd-popup>
</template>

<script setup lang="ts">
import { ref, computed, watch } from "vue";
import { api } from "@/utils/api";

// B2 覆盖地图抽屉：由「我的 → 关于 → 内容可溯 → 数据覆盖地图」打开。
const props = defineProps<{ modelValue: boolean }>();
const emit = defineEmits<{ (e: "update:modelValue", v: boolean): void }>();

const inner = computed({
  get: () => props.modelValue,
  set: (v: boolean) => emit("update:modelValue", v),
});

const data = ref<any>(null);
const loading = ref(false);
const err = ref("");
const pick = ref<any>(null);

function reasonLabel(key: string): string {
  const labels = (data.value && data.value.gap_reason_labels) || {};
  return labels[key] || key || "未标注";
}

function onCell(row: any, prov: string) {
  const c = row.provinces[prov];
  // 只有缺一分一段表的格子才有「缺口详情 + 链接」价值
  if (c.rank_table && c.control_line) return;
  pick.value = { year: row.year, province: prov, cell: c };
}

function openLink(url: string) {
  // #ifdef H5
  // @ts-ignore
  if (typeof window !== "undefined") window.open(url, "_blank");
  // #endif
  // #ifndef H5
  uni.setClipboardData({ data: url, success: () => uni.showToast({ title: "链接已复制", icon: "none" }) });
  // #endif
}

async function load() {
  loading.value = true;
  err.value = "";
  data.value = null;
  try {
    const r: any = await api.dataCoverage();
    if (r && r.ok) data.value = r;
    else err.value = (r && r.message) || "暂无覆盖数据";
  } catch (e: any) {
    err.value = e && e.message ? e.message : "加载失败";
  } finally {
    loading.value = false;
  }
}

watch(inner, (v) => { if (v) load(); });

function cellClass(row: any, prov: string) {
  const c = row.provinces[prov];
  if (c.rank_table && c.control_line) return "cv-cell--both";
  if (c.control_line) return "cv-cell--cl";
  if (c.rank_table) return "cv-cell--rank";
  return "cv-cell--none";
}
</script>

<style scoped>
.cv { display: flex; flex-direction: column; height: 82vh; }
.cv-head { display: flex; align-items: center; justify-content: space-between; padding: 24rpx 28rpx; border-bottom: 1rpx solid var(--xf-line); }
.cv-title { font-size: 30rpx; font-weight: 700; color: var(--xf-text); }
.cv-close { font-size: 22rpx; color: var(--xf-text-3); padding: 8rpx 12rpx; }
.cv-body { flex: 1; padding: 12rpx 28rpx 60rpx; }
.cv-tip { padding: 40rpx 0; text-align: center; font-size: 24rpx; color: var(--xf-text-3); }
.cv-err { color: var(--xf-danger-text); }
.cv-lead { display: flex; flex-direction: column; gap: 6rpx; padding: 20rpx; margin-top: 16rpx; background: var(--xf-gold-soft); border-left: 6rpx solid var(--xf-gold); }
.cv-lead-t { font-size: 21rpx; color: var(--xf-text-3); }
.cv-lead-v { font-size: 27rpx; font-weight: 600; color: var(--xf-text); }
.cv-lead-s { font-size: 20rpx; color: var(--xf-text-3); }
.cv-legend { display: flex; flex-wrap: wrap; gap: 20rpx; margin-top: 20rpx; }
.cv-lg { display: flex; align-items: center; gap: 8rpx; font-size: 20rpx; color: var(--xf-text-2); }
.cv-dot { width: 18rpx; height: 18rpx; border-radius: 4rpx; }
.cv-dot--both { background: var(--xf-match); }
.cv-dot--cl { background: var(--xf-gold); }
.cv-dot--none { background: var(--xf-fill-2); border: 1rpx solid var(--xf-line); }
.cv-year { margin-top: 28rpx; }
.cv-year-t { display: block; font-size: 23rpx; font-weight: 600; color: var(--xf-gold); margin-bottom: 12rpx; }
.cv-grid { display: flex; flex-wrap: wrap; gap: 8rpx; }
.cv-cell { padding: 8rpx 10rpx; border-radius: 6rpx; min-width: 92rpx; text-align: center; }
.cv-cell-t { font-size: 19rpx; }
.cv-cell--both { background: var(--xf-match-soft); color: var(--xf-match); }
.cv-cell--cl { background: var(--xf-gold-soft); color: var(--xf-gold); }
.cv-cell--rank { background: var(--xf-match-soft); color: var(--xf-real); }
.cv-cell--none { background: var(--xf-fill-2); color: var(--xf-text-3); }
.cv-sec { margin-top: 30rpx; }
.cv-h3 { display: block; font-size: 24rpx; font-weight: 600; color: var(--xf-gold); margin-bottom: 12rpx; }
.cv-reason { padding: 8rpx 0 8rpx 20rpx; border-left: 4rpx solid var(--xf-line); margin-bottom: 6rpx; }
.cv-rk { font-size: 22rpx; color: var(--xf-text-2); }
.cv-caveat { padding: 18rpx; background: var(--xf-fill-2); }
.cv-p { font-size: 21rpx; color: var(--xf-text-3); line-height: 1.7; }
.cv-pick { position: relative; display: flex; flex-direction: column; gap: 10rpx; margin-top: 24rpx; padding: 20rpx; background: var(--xf-gold-soft); border-left: 6rpx solid var(--xf-gold); border-radius: 6rpx; }
.cv-pick-t { font-size: 25rpx; font-weight: 700; color: var(--xf-text); }
.cv-pick-r { font-size: 21rpx; color: var(--xf-text-2); }
.cv-pick-link { font-size: 23rpx; font-weight: 600; color: var(--xf-gold); text-decoration: underline; padding: 6rpx 0; }
.cv-pick-n { font-size: 21rpx; color: var(--xf-text-3); }
.cv-pick-x { position: absolute; top: 16rpx; right: 18rpx; font-size: 20rpx; color: var(--xf-text-3); }
</style>
