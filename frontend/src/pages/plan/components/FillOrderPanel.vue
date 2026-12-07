<template>
  <view class="fill-order">
    <text class="fo-title">填报顺序建议（{{ fillOrder.total }} 所）</text>
    <view v-if="fillOrder.reference_year" class="fo-ref">
      <text class="fo-ref-tag">位次余量参考口径</text>
      <text class="fo-ref-text">年份 {{ fillOrder.reference_year }}{{ fillOrder.reference_batch ? ' · 批次「' + fillOrder.reference_batch + '」' : '' }}</text>
    </view>
    <text class="fo-basis">排序依据：{{ fillOrder.basis }}</text>
    <view v-for="it in fillOrder.items" :key="it.seq" :class="foRowClass(it)">
      <text class="fo-seq">{{ it.seq }}.</text>
      <view class="fo-main">
        <text class="fo-name">[{{ it.level }}] {{ it.name }}</text>
        <text class="fo-meta">{{ it.margin_label }}</text>
        <text v-if="it.has_line_data && !it.comparable" class="fo-warn">余量仅供参考</text>
      </view>
    </view>
    <text v-if="fillOrder.unknown_count" class="fo-note">
      其中 {{ fillOrder.unknown_count }} 所缺往年投档位次，附在同档末尾，顺序不代表可及性判断。
    </text>
    <text v-if="fillOrder.incomparable_count" class="fo-note warn">
      另有 {{ fillOrder.incomparable_count }} 所投档线与参考年份/批次口径不同，其位次余量仅供参考。
    </text>
    <text class="fo-note">顺序仅反映往年投档位次的相对关系，不构成录取承诺。</text>
  </view>
</template>

<script setup lang="ts">
defineProps<{ fillOrder: any }>();
function foRowClass(it: any) {
  return it && it.has_line_data && !it.comparable ? "fo-row fo-row-warn" : "fo-row";
}
</script>

<style scoped>
.fill-order { margin-top: 18rpx; padding: 18rpx 20rpx; background: var(--xf-surface); border: 1px solid var(--xf-line); }
.fo-title { display: block; font-size: 26rpx; font-weight: 600; color: var(--xf-gold); margin-bottom: 12rpx; }
.fo-ref { display: flex; flex-wrap: wrap; gap: 10rpx; align-items: center; margin-bottom: 10rpx; }
.fo-ref-tag { font-size: 19rpx; padding: 3rpx 10rpx; color: var(--xf-match); background: var(--xf-match-soft); }
.fo-ref-text { font-size: 20rpx; color: var(--xf-text-3); }
.fo-basis { display: block; font-size: 20rpx; color: var(--xf-text-3); line-height: 1.6; margin-bottom: 10rpx; }
.fo-row { display: flex; gap: 12rpx; padding: 12rpx 0; border-bottom: 1px solid var(--xf-line); }
.fo-row-warn { background: var(--xf-reach-soft); }
.fo-seq { font-size: 22rpx; color: var(--xf-gold); font-weight: 600; }
.fo-main { flex: 1; display: flex; flex-direction: column; gap: 4rpx; }
.fo-name { font-size: 23rpx; color: var(--xf-text); font-weight: 600; }
.fo-meta { font-size: 20rpx; color: var(--xf-text-3); }
.fo-warn { font-size: 19rpx; color: var(--xf-reach); }
.fo-note { display: block; margin-top: 10rpx; font-size: 19rpx; color: var(--xf-text-4); line-height: 1.6; }
.fo-note.warn { color: var(--xf-reach); }
</style>
