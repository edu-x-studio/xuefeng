<template>
  <view class="xf-card cap-card" :class="'cap--' + capCls">
    <view class="cap-head">
      <view class="cap-num-wrap">
        <text class="cap-num" :class="capCls">{{ filledCount }}</text>
        <text class="cap-den">/ {{ volLimit.undergrad }}</text>
      </view>
      <view class="cap-head-body">
        <text class="cap-title">本科批志愿上限</text>
        <text class="cap-sub">{{ modeLabel }} · 最多 {{ volLimit.undergrad }} 个</text>
      </view>
      <view :class="['xf-chip', capChipCls]">{{ capText }}</view>
    </view>

    <view class="cap-bar">
      <view class="cap-fill" :class="capCls" :style="{ width: fillPct + '%' }"></view>
    </view>

    <view class="cap-levels">
      <text class="cap-lvl reach">冲 {{ levelCounts.reach }}</text>
      <text class="cap-lvl match">稳 {{ levelCounts.match }}</text>
      <text class="cap-lvl safe">保 {{ levelCounts.safe }}</text>
      <text v-if="volLimit.split" class="cap-suggest">建议 冲{{ volLimit.split.reach }} 稳{{ volLimit.split.match }} 保{{ volLimit.split.safe }}</text>
    </view>

    <text class="cap-note">专科批上限 {{ volLimit.junior }} 个；提前批 / 艺术体育类另计。{{ volLimit.note || '每年可能调整，正式填报以本省教育考试院为准。' }}</text>
    <view v-if="volLimit.source_url" class="cap-source" @click="emit('openSource')">
      <text class="cap-source-t">{{ volLimit.source_is_official ? '查看本省考试院官方规定' : '查看志愿数来源' }} ›</text>
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed } from "vue";

const props = defineProps<{ volLimit: any; rows: any[] }>();
const emit = defineEmits<{ openSource: [] }>();

const modeLabel = computed(() => {
  const m = props.volLimit?.mode;
  if (m === "院校专业组") return "院校专业组模式";
  if (m === "专业+院校") return "专业+院校模式";
  return "旧高考院校志愿模式";
});
const filledCount = computed(() => props.rows.length);
const levelCounts = computed(() => {
  const c = { reach: 0, match: 0, safe: 0 };
  props.rows.forEach((r) => {
    if (r.level === "冲") c.reach++;
    else if (r.level === "稳") c.match++;
    else if (r.level === "保") c.safe++;
  });
  return c;
});
const overLimit = computed(() => props.volLimit && filledCount.value > props.volLimit.undergrad);
const minSafe = computed(() => (props.volLimit?.split ? props.volLimit.split.safe : 0));
const fillPct = computed(() => {
  if (!props.volLimit) return 0;
  return Math.min(100, Math.round((filledCount.value / props.volLimit.undergrad) * 100));
});
const capCls = computed(() => {
  if (overLimit.value) return "over";
  if (filledCount.value === 0) return "empty";
  if (filledCount.value < minSafe.value) return "low";
  return "ok";
});
const capText = computed(() => {
  if (capCls.value === "over") return "已超出";
  if (capCls.value === "empty") return "尚未填写";
  if (capCls.value === "low") return "偏少";
  return "数量合理";
});
const capChipCls = computed(() => {
  if (capCls.value === "over") return "xf-chip--reach";
  if (capCls.value === "ok") return "xf-chip--safe";
  return "xf-chip--est";
});
</script>

<style scoped>
.cap-card { padding: 22rpx; }
.cap-head { display: flex; align-items: center; gap: 16rpx; }
.cap-num-wrap { display: flex; align-items: baseline; gap: 4rpx; }
.cap-num { font-size: 48rpx; font-weight: 700; color: var(--xf-text); }
.cap-num.over { color: var(--xf-danger); }
.cap-num.ok { color: var(--xf-safe); }
.cap-num.low { color: var(--xf-reach); }
.cap-den { font-size: 24rpx; color: var(--xf-text-4); }
.cap-head-body { flex: 1; display: flex; flex-direction: column; gap: 4rpx; }
.cap-title { font-size: 26rpx; font-weight: 600; color: var(--xf-text); }
.cap-sub { font-size: 21rpx; color: var(--xf-text-3); }
.xf-chip { font-size: 20rpx; padding: 6rpx 14rpx; border-radius: 999rpx; background: var(--xf-fill-2); color: var(--xf-text-2); }
.xf-chip--reach { color: var(--xf-danger); background: var(--xf-danger-soft); }
.xf-chip--safe { color: var(--xf-safe); background: var(--xf-safe-soft); }
.xf-chip--est { color: var(--xf-est); background: var(--xf-fill-2); }
.cap-bar { height: 12rpx; background: var(--xf-fill-2); margin: 18rpx 0; border-radius: 999rpx; overflow: hidden; }
.cap-fill { height: 100%; background: var(--xf-match); }
.cap-fill.over { background: var(--xf-danger); }
.cap-fill.ok { background: var(--xf-safe); }
.cap-fill.low { background: var(--xf-reach); }
.cap-levels { display: flex; flex-wrap: wrap; gap: 14rpx; align-items: center; }
.cap-lvl { font-size: 21rpx; }
.cap-lvl.reach { color: var(--xf-reach); }
.cap-lvl.match { color: var(--xf-match); }
.cap-lvl.safe { color: var(--xf-safe); }
.cap-suggest { font-size: 20rpx; color: var(--xf-text-4); margin-left: auto; }
.cap-note { display: block; margin-top: 14rpx; font-size: 20rpx; color: var(--xf-text-3); line-height: 1.6; }
.cap-source { margin-top: 12rpx; }
.cap-source-t { font-size: 21rpx; color: var(--xf-match); text-decoration: underline; }
</style>
