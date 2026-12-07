<template>
  <view class="xf-card safe-net" :class="breach.cls">
    <view class="safe-head">
      <view class="xf-tile" :class="breachTile">
        <app-icon :name="breachIcon" :color="breachColor" :size="30"></app-icon>
      </view>
      <view class="safe-head-body">
        <text class="safe-title">保底安全网</text>
        <text class="safe-count" :class="breach.cls">{{ breach.text }}</text>
      </view>
    </view>
    <text class="safe-desc">{{ breach.desc }}</text>

    <view v-if="breach.cls === 'danger'" class="xf-action xf-action--primary no-print" @click="emit('patchSafe')">
      <view class="xf-tile xf-tile--gold">
        <app-icon name="refresh" :color="patching ? 'muted' : 'gold'" :size="30"></app-icon>
      </view>
      <view class="xf-action-label">
        <text class="xf-action-title">{{ patching ? "正在补位…" : "一键补位" }}</text>
        <text class="xf-action-desc">拉取更低层次、你能稳够的兜底院校</text>
      </view>
    </view>

    <!-- S7-E 补位前后对比 -->
    <view v-if="patchDiff" class="patch-diff no-print">
      <text class="patch-title">补位前后对比</text>
      <text class="patch-line">
        可稳够：{{ patchDiff.safe_before }} 所 →
        <text class="patch-good">{{ patchDiff.safe_after }} 所</text>
      </text>
      <text class="patch-line">
        失守院校：{{ patchDiff.before.breach }} 所 → {{ patchDiff.after.breach }} 所
        <text v-if="patchDiff.before.breach > patchDiff.after.breach" class="patch-good">
          （填平 {{ patchDiff.before.breach - patchDiff.after.breach }} 所）
        </text>
      </text>
      <text class="patch-line">新增兜底：{{ patchAddedNames }}</text>
      <text v-if="patchDiff.skipped" class="patch-line muted">
        {{ patchDiff.skipped }} 所候选已在志愿表中，未重复加入
      </text>
      <text v-if="patchDiff.still_breach.length" class="patch-line warn">
        仍失守：{{ patchDiff.still_breach.join("、") }}（位次够不上，建议继续下调保底预期）
      </text>
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed } from "vue";

const props = defineProps<{
  breach: { cls: string; text: string; desc: string };
  patchDiff: any;
  patchAddedNames: string;
  patching: boolean;
}>();
const emit = defineEmits<{ patchSafe: [] }>();

const breachTile = computed(() => {
  if (props.breach.cls === "danger") return "xf-tile--danger";
  if (props.breach.cls === "ok") return "xf-tile--safe";
  return "";
});
const breachIcon = computed(() => {
  if (props.breach.cls === "danger") return "alert";
  if (props.breach.cls === "ok") return "shield";
  return "info";
});
const breachColor = computed(() => {
  if (props.breach.cls === "danger") return "dangerText";
  if (props.breach.cls === "ok") return "safe";
  return "muted";
});
</script>

<style scoped>
.safe-net { padding: 22rpx; }
.safe-head { display: flex; align-items: center; gap: 14rpx; }
.safe-head-body { flex: 1; display: flex; flex-direction: column; gap: 4rpx; }
.safe-title { font-size: 26rpx; font-weight: 600; color: var(--xf-text); }
.safe-count { font-size: 24rpx; font-weight: 600; }
.safe-count.danger { color: var(--xf-danger); }
.safe-count.ok { color: var(--xf-safe); }
.safe-count.muted { color: var(--xf-text-3); }
.safe-desc { display: block; margin-top: 14rpx; font-size: 21rpx; color: var(--xf-text-2); line-height: 1.7; }
.xf-action { display: flex; align-items: center; gap: 14rpx; padding: 16rpx; margin-top: 16rpx; border: 1px solid var(--xf-line); }
.xf-action--primary { border-color: var(--xf-gold); background: var(--xf-gold-soft); }
.xf-action-label { flex: 1; display: flex; flex-direction: column; gap: 4rpx; }
.xf-action-title { font-size: 25rpx; font-weight: 600; color: var(--xf-text); }
.xf-action-desc { font-size: 20rpx; color: var(--xf-text-3); }
.patch-diff { margin-top: 16rpx; padding: 14rpx 16rpx; background: var(--xf-fill-2); border: 1px solid var(--xf-line); }
.patch-title { display: block; font-size: 23rpx; font-weight: 600; color: var(--xf-gold); margin-bottom: 8rpx; }
.patch-line { display: block; font-size: 21rpx; color: var(--xf-text-2); line-height: 1.7; }
.patch-good { color: var(--xf-safe); font-weight: 600; }
.patch-line.muted { color: var(--xf-text-4); }
.patch-line.warn { color: var(--xf-reach); }
</style>
