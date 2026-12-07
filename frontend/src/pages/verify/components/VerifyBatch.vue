<template>
  <view v-if="batchMode" class="section">
    <view class="section-head">
      <text class="h3">批量核验（画布推荐方向）</text>
      <wd-tag type="primary" plain>一次算完</wd-tag>
    </view>
    <text class="small">点按可增删待核验专业；结果按「不可及 → 低位次 → 一本 → 高层次」排序（风险优先），先看最受限项。</text>
    <view class="tags">
      <wd-tag v-for="n in candidates" :key="n"
              :type="selected.includes(n) ? 'success' : 'default'"
              :plain="!selected.includes(n)" @click="toggle(n)">{{ n }}</wd-tag>
    </view>
    <view class="actions">
      <wd-button type="primary" block size="large" :loading="batchLoading" @click="runBatch">
        {{ batchLoading ? "批量核验中…" : "批量核验 " + selected.length + " 个专业" }}
      </wd-button>
    </view>
    <text v-if="batchErr" class="err">{{ batchErr }}</text>
  </view>

  <view v-if="batch" class="section">
    <view class="section-head">
      <text class="h3">批量核验结果</text>
      <text class="bk-sub">{{ batch.province }} · {{ batch.subject }} · 位次 {{ batch.user_rank }}</text>
    </view>
    <view class="sum">
      <text class="sum-i out_of_reach">不可及 {{ batch.summary.out_of_reach }}</text>
      <text class="sum-i low">低位次 {{ batch.summary.low }}</text>
      <text class="sum-i mid">一本 {{ batch.summary.mid }}</text>
      <text class="sum-i high">高层次 {{ batch.summary.high }}</text>
    </view>
    <view class="sum align-sum">
      <text class="sum-i refuted">数据不可及 {{ batch.summary.alignment.refuted }}</text>
      <text class="sum-i unverified">数据未覆盖 {{ batch.summary.alignment.unverified }}</text>
      <text class="sum-i supported">数据可及 {{ batch.summary.alignment.supported }}</text>
    </view>
    <view v-for="r in batch.results" :key="r.major" class="brow" @click="emit('openOne', r.major)">
      <view class="brow-head">
        <text class="brow-name">{{ r.major }}</text>
        <view class="brow-tags">
          <wd-tag :type="alignType(r.alignment)" plain>{{ r.alignment_label }}</wd-tag>
          <wd-tag :type="reachType(r.reachability)" plain>{{ r.reachability_label }}</wd-tag>
        </view>
      </view>
      <text class="brow-meta">
        {{ r.view_label }} · 最易触及 {{ r.best_reachable ? r.best_reachable.tier : "不可及" }}
        <text v-if="r.best_reachable">（位次 {{ r.best_reachable.min_rank }}，判定{{ r.best_reachable.level }}）</text>
      </text>
    </view>
    <text v-if="unknownLabel" class="small">未收录专业：{{ unknownLabel }}</text>
    <text class="small">点击任一专业可展开完整核验详情（定性观点 / 偏见校正 / 各批次门槛 / 建议动作）。</text>
  </view>
  <wd-toast />
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { useToast } from "wot-design-uni";
import { api } from "@/utils/api";

const props = defineProps<{
  p: { province: string; subject: string; user_rank: string | number };
  majorNames: any[];
  canvasPicks: any[];
  active: boolean;
}>();
const emit = defineEmits<{ openOne: [name: string] }>();
const toast = useToast();

const batchMode = ref(false);
const candidates = ref<any[]>([]);
const selected = ref<any[]>([]);
const batch = ref<any>(null);
const batchErr = ref("");
const batchLoading = ref(false);

const unknownLabel = computed(() => {
  const b = batch.value;
  return b && b.unknown && b.unknown.length ? b.unknown.join("、") : "";
});

function alignType(alignment: any) {
  return ({ refuted: "danger", unverified: "warning", supported: "success" } as any)[alignment] || "default";
}
function reachType(reach: any) {
  return ({ out_of_reach: "danger", low: "warning", mid: "primary", high: "success" } as any)[reach] || "default";
}
function toggle(n: any) {
  const i = selected.value.indexOf(n);
  if (i >= 0) selected.value.splice(i, 1);
  else selected.value.push(n);
}

async function runBatch() {
  if (!selected.value.length) {
    batchErr.value = "请至少勾选一个专业";
    toast.show(batchErr.value);
    return;
  }
  batchErr.value = "";
  batchLoading.value = true;
  try {
    batch.value = await api.verifyBatch(props.p.province, props.p.subject, Number(props.p.user_rank), selected.value);
  } catch (e: any) {
    batchErr.value = (e && e.message) ? e.message : "数据服务未连接，可在「我的」开启演示模式先体验";
  } finally {
    batchLoading.value = false;
  }
}

// 父组件切换到 batch tab 时激活批量模式并预填候选
watch(() => props.active, (on) => {
  if (!on) return;
  batchMode.value = true;
  if (!candidates.value.length) {
    candidates.value = (props.canvasPicks.length ? props.canvasPicks : props.majorNames).slice(0, 20);
  }
  if (!selected.value.length) selected.value = candidates.value.slice();
}, { immediate: true });

// 暴露给父组件：pending 直达时自动跑批量
defineExpose({
  activateAndRun() {
    batchMode.value = true;
    if (!candidates.value.length) {
      candidates.value = (props.canvasPicks.length ? props.canvasPicks : props.majorNames).slice(0, 20);
    }
    if (!selected.value.length) selected.value = candidates.value.slice();
    if (props.p.province && props.p.subject && props.p.user_rank) runBatch();
  },
});
</script>

<style scoped>
.section { margin-bottom: 24rpx; }
.section-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 14rpx; }
.h3 { font-size: 30rpx; font-weight: 600; color: var(--xf-text); }
.bk-sub { font-size: 21rpx; color: var(--xf-text-3); }
.small { display: block; font-size: 21rpx; color: var(--xf-text-3); line-height: 1.6; margin-bottom: 10rpx; }
.err { display: block; color: var(--xf-danger); font-size: 22rpx; margin-top: 10rpx; }
.actions { margin-top: 18rpx; }
.tags { display: flex; flex-wrap: wrap; gap: 12rpx; margin-top: 14rpx; }
.sum { display: flex; flex-wrap: wrap; gap: 12rpx; margin-bottom: 12rpx; }
.align-sum { margin-bottom: 16rpx; }
.sum-i { font-size: 20rpx; padding: 4rpx 10rpx; border-radius: 0; background: var(--xf-fill-2); }
.sum-i.out_of_reach, .sum-i.refuted { color: var(--xf-danger); }
.sum-i.low { color: var(--xf-reach); }
.sum-i.mid, .sum-i.unverified { color: var(--xf-match); }
.sum-i.high, .sum-i.supported { color: var(--xf-safe); }
.brow { padding: 16rpx 0; border-bottom: 1px solid var(--xf-line); }
.brow-head { display: flex; align-items: center; justify-content: space-between; gap: 12rpx; }
.brow-name { font-size: 26rpx; font-weight: 600; color: var(--xf-text); }
.brow-tags { display: flex; gap: 8rpx; }
.brow-meta { display: block; margin-top: 8rpx; font-size: 21rpx; color: var(--xf-text-3); }
</style>
