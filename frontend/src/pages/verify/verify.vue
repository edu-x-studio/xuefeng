<template>
  <wd-config-provider :theme="$theme.mode" :theme-vars="themeVars" :custom-style="$theme.style">
    <view class="page">
      <view class="hero">
        <text class="h1">查专业 · 你能上哪档</text>
        <text class="sub">选一个专业，看以你的位次够不够得着、落在冲 / 稳 / 保哪一档；下方还能做跨年等位分换算。</text>
      </view>

      <!-- 分段导航：把三种用法拆开，一次只做一件事（吸顶，滚动时不丢） -->
      <view class="segbar">
        <view class="segbar-item" :class="{ on: tab === 'one' }" @click="tab = 'one'">查专业</view>
        <view class="segbar-item" :class="{ on: tab === 'eq' }" @click="tab = 'eq'">等位分</view>
        <view class="segbar-item" :class="{ on: tab === 'batch' }" @click="switchBatch">批量核验</view>
      </view>

      <!-- S10：三段拆为独立子组件，档案 p 由父持有共享，跨段跳转经 emit 协调 -->
      <VerifySingle
        v-if="tab === 'one'"
        ref="singleRef"
        :p="p"
        :major-names="majorNames"
        :canvas-picks="canvasPicks"
        @import-canvas="switchBatch"
        @go-recommend="goRecommend"
      />
      <EquivConvert v-else-if="tab === 'eq'" :p="p" />
      <VerifyBatch
        v-else-if="tab === 'batch'"
        ref="batchRef"
        :p="p"
        :major-names="majorNames"
        :canvas-picks="canvasPicks"
        :active="true"
        @open-one="openOne"
      />
    </view>
    <wd-toast />
  </wd-config-provider>
</template>

<script setup lang="ts">
import { reactive, ref, nextTick } from "vue";
import { onLoad, onShow } from "@dcloudio/uni-app";
import { useToast } from "wot-design-uni";
import { MAJORS, ensureContent } from "@/utils/content";
import { themeVars } from "@/utils/theme";
import { applyProfile, setProfile } from "@/utils/profile";
import { STORAGE_KEYS } from "@/utils/storage";
import VerifySingle from "./components/VerifySingle.vue";
import EquivConvert from "./components/EquivConvert.vue";
import VerifyBatch from "./components/VerifyBatch.vue";

const toast = useToast();
const singleRef = ref<InstanceType<typeof VerifySingle> | null>(null);
const batchRef = ref<InstanceType<typeof VerifyBatch> | null>(null);

const p = reactive({ province: "", subject: "", user_rank: "", major_name: "" });
const tab = ref("one");
const majorNames = ref<any[]>([]);
const canvasPicks = ref<any[]>([]);

// 统一分段入口：外链 ?tab=eq|batch|one、端侧标记、分段栏点击都走这里。
function enterTab(t: any) {
  if (t === "eq") { tab.value = "eq"; return; }
  if (t === "batch" || t === "1" || t === 1) { tab.value = "batch"; return; }
  tab.value = "one";
}
function switchBatch() {
  enterTab("batch");
}

// 从批量结果点开某专业：写入档案 → 切回单次核验 → 触发核验
async function openOne(name: any) {
  p.major_name = name;
  tab.value = "one";
  await nextTick();
  singleRef.value?.run();
}

// 带条件进入院校推荐页
function goRecommend() {
  if (!p.province || !p.subject || !p.user_rank) {
    toast.show("请先填写省份 / 科类 / 位次");
    return;
  }
  setProfile({ province: p.province, subject: p.subject as any, rank: p.user_rank, major: p.major_name });
  uni.switchTab({ url: "/pages/recommend/recommend" });
}

// 读取端侧画布结果（诊断页写入，仅存本机）
function loadCanvas() {
  try {
    const saved = uni.getStorageSync(STORAGE_KEYS.CANVAS);
    if (saved && Array.isArray(saved.picks) && saved.picks.length) canvasPicks.value = saved.picks;
  } catch (e: any) { /* ignore */ }
}

onLoad(async (q) => {
  await ensureContent();
  majorNames.value = MAJORS.map((m) => m.name);
  loadCanvas();
  Object.assign(p, applyProfile(p));
  if (q) {
    if (q.province) p.province = q.province;
    if (q.subject) p.subject = q.subject;
    if (q.user_rank) p.user_rank = q.user_rank;
    if (q.major_name) p.major_name = q.major_name;
    const want = q.tab || ((q.batch === "1" || q.batch === 1) ? "batch" : "");
    if (want) {
      enterTab(want);
      if (tab.value === "batch" && p.province && p.subject && p.user_rank) {
        await nextTick();
        batchRef.value?.activateAndRun();
      }
    }
  }
});

onShow(async () => {
  Object.assign(p, applyProfile(p));
  let pendingTab = "";
  let pendingBatch = 0;
  try { pendingTab = uni.getStorageSync(STORAGE_KEYS.PENDING_TAB) || ""; } catch (e: any) {}
  try { pendingBatch = uni.getStorageSync(STORAGE_KEYS.PENDING_BATCH); } catch (e: any) {}
  const want = pendingTab || (pendingBatch ? "batch" : "");
  if (want) {
    try { uni.removeStorageSync(STORAGE_KEYS.PENDING_TAB); } catch (e: any) {}
    try { uni.removeStorageSync(STORAGE_KEYS.PENDING_BATCH); } catch (e: any) {}
    enterTab(want);
    if (tab.value === "batch" && p.province && p.subject && p.user_rank) {
      await nextTick();
      batchRef.value?.activateAndRun();
    }
  }
});
</script>

<style scoped>
.page { padding: 24rpx 24rpx 80rpx; min-height: 100vh; background: var(--xf-bg); }
.hero { padding: 16rpx 8rpx 16rpx; }
.h1 { font-size: 40rpx; font-weight: 700; color: var(--xf-gold); }
.sub { display: block; margin-top: 10rpx; font-size: 24rpx; color: var(--xf-text-3); line-height: 1.6; }
/* z-index 必须低于 wd-picker 弹窗遮罩（默认 15），否则弹出选择器时吸顶栏浮在遮罩之上不被变暗 */
.segbar { position: sticky; top: 0; z-index: 10; display: flex; gap: 8rpx; margin: 0 -24rpx 20rpx; padding: 12rpx 24rpx; background: var(--xf-surface); border-bottom: 1rpx solid var(--xf-line); backdrop-filter: blur(8px); }
.segbar-item { flex: 1; text-align: center; padding: 14rpx 0; min-height: 76rpx; display: flex; align-items: center; justify-content: center; font-size: 25rpx; color: var(--xf-text-3); border-radius: var(--xf-r-sm); border: 1rpx solid transparent; }
.segbar-item.on { color: var(--xf-gold); font-weight: 600; background: var(--xf-gold-soft); border-color: var(--xf-gold); }
</style>
