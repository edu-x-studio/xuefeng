<template>
  <view class="mil-hero">
    <text class="mil-count">2026 · {{ polGraph.police_count || 36 }} 所公安 + {{ polGraph.justice_count || 17 }} 所司法</text>
    <text class="mil-src">名单：教育部全国高等学校名单 · 公安部公安院校目录</text>
    <text v-if="polGraph.qualification_note" class="mil-qual">⚠ {{ polGraph.qualification_note }}</text>
  </view>

  <view v-if="polLoading" class="empty">正在加载公安院校图谱…</view>
  <view v-else-if="!polGraph.groups || !polGraph.groups.length" class="empty">公安院校图谱暂不可用，稍后再试。</view>

  <view v-for="g in polGraph.groups" :key="g.key" class="mil-group">
    <view class="mil-group-head">
      <text class="mil-group-name">{{ g.label }}</text>
      <text class="mil-group-count">{{ g.count }} 所</text>
    </view>
    <view class="mil-grid">
      <view v-for="m in g.military" :key="m.code" class="mil-card">
        <view class="mil-card-head">
          <text class="mil-name">{{ m.name }}</text>
          <wd-tag v-if="m.police_type === '司法'" type="warning" plain size="small">司法</wd-tag>
        </view>
        <view class="mil-meta">
          <text class="mil-city">{{ m.province }}{{ m.city ? ' · ' + m.city : '' }}</text>
          <text class="mil-city">{{ m.belong }}</text>
          <text v-if="m.aliases && m.aliases.length" class="mil-alias">旧名：{{ m.aliases.join(' / ') }}</text>
        </view>
        <text v-if="m.note" class="mil-note">{{ m.note }}</text>
        <view class="mil-acts">
          <text v-if="m.website" class="mil-link" @click="open(m.website)">院校官网 ↗</text>
          <text v-if="m.links && m.links.length" class="mil-link" @click="open(m.links[0].url)">官方链接 ↗</text>
        </view>
      </view>
    </view>
  </view>
  <text class="mil-disclaimer">{{ polGraph.caveat }}</text>
  <wd-toast />
</template>

<script setup lang="ts">
import { ref } from "vue";
import { onLoad } from "@dcloudio/uni-app";
import { useToast } from "wot-design-uni";
import { api } from "@/utils/api";

const toast = useToast();
const polGraph = ref<Record<string, any>>({});
const polLoading = ref(false);

async function loadPolice() {
  polLoading.value = true;
  try {
    const r: any = await api.policeGraph();
    if (r && r.ok) polGraph.value = r;
  } catch (e) {
    polGraph.value = {};
  } finally {
    polLoading.value = false;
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

onLoad(() => { loadPolice(); });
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
.mil-disclaimer { display: block; margin-top: 18rpx; font-size: 20rpx; color: var(--xf-text-4); line-height: 1.6; }
</style>
