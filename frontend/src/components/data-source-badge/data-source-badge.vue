<template>
  <view class="dsb" :class="'dsb--' + meta.cls">
    <view class="dsb-head">
      <view :class="['xf-chip', 'xf-chip--' + meta.cls]">
        <app-icon :name="meta.icon" :color="meta.color" :size="20"></app-icon>
        <text class="dsb-label">{{ meta.label }}</text>
        <text v-if="year" class="dsb-year">{{ year }}</text>
      </view>
      <text v-if="sourceUrl" class="dsb-src" @click="openSource">来源 ↗</text>
    </view>
    <text class="dsb-desc">{{ meta.desc }}</text>
  </view>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { credMeta } from "@/utils/theme";

// A1 全局「数据可信度卡」：入参 data_source + source_url + year，
// 统一输出四档徽章 + 一句话口径说明 + 可点开的原始来源（复用 webview 分包）。
// 口径全部来自 theme.credMeta / CRED_GRADES，一处定义全站复用。
const props = withDefaults(defineProps<{
  dataSource: string;
  sourceUrl?: string;
  year?: number | string;
}>(), { sourceUrl: "", year: 0 });

const meta = computed(() => credMeta(props.dataSource));

function openSource() {
  const u = String(props.sourceUrl || "");
  if (!u) return;
  // H5 与小程序都用 webview 分包打开，避免外链在小程序内被拦截；
  // webview 页对 window.open 也做了同源兼容（见 subpackages/webview）。
  // #ifdef H5
  window.open(u, "_blank");
  // #endif
  // #ifndef H5
  uni.navigateTo({ url: "/subpackages/webview/webview?src=" + encodeURIComponent(u) });
  // #endif
}
</script>

<style scoped>
.dsb {
  display: flex;
  flex-direction: column;
  gap: 8rpx;
  padding: 14rpx 18rpx;
  border: 1rpx solid var(--xf-line-soft);
  border-left: 6rpx solid var(--xf-line);
  border-radius: var(--xf-r-sm);
  background: var(--xf-fill-2);
}
.dsb--official { border-left-color: var(--xf-official); }
.dsb--real { border-left-color: var(--xf-real); }
.dsb--est { border-left-color: var(--xf-est); }
.dsb--demo { border-left-color: var(--xf-demo); }
.dsb-head { display: flex; align-items: center; justify-content: space-between; gap: 12rpx; }
.dsb-label { font-size: 21rpx; }
.dsb-year { font-size: 19rpx; opacity: 0.75; margin-left: 4rpx; }
.dsb-src { font-size: 21rpx; color: var(--xf-real); padding: 4rpx 8rpx; }
.dsb-desc { font-size: 20rpx; color: var(--xf-text-3); line-height: 1.55; }
</style>
