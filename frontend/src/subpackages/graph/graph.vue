<template>
  <wd-config-provider :theme="$theme.mode" :theme-vars="themeVars" :custom-style="$theme.style">
    <view class="page">
      <view class="hero">
        <text class="h1">图谱库</text>
        <text class="sub">专业图谱（观点 + 偏见校正）、学校图谱（层次圈层 × 高校联盟）、术语图谱（领域名词 ↔ 系统落点）三者合一。</text>
      </view>

      <view class="seg">
        <view v-for="s in segs" :key="s.key" class="seg-item" :class="{ on: view === s.key }"
              @click="view = s.key">
          <text class="seg-text">{{ s.name }}</text>
        </view>
      </view>

      <!-- S10：6 个图谱视图拆分为独立子组件，各自管理数据与状态 -->
      <MajorGraph v-if="view === 'major'" />
      <EmploymentGraph v-else-if="view === 'employment'" />
      <SchoolGraph v-else-if="view === 'school'" />
      <MilitaryGraph v-else-if="view === 'military'" />
      <PoliceGraph v-else-if="view === 'police'" />
      <TermGraph v-else-if="view === 'term'" />
    </view>
    <wd-toast />
  </wd-config-provider>
</template>

<script setup lang="ts">
import { ref } from "vue";
import { themeVars } from "@/utils/theme";
import MajorGraph from "./components/MajorGraph.vue";
import EmploymentGraph from "./components/EmploymentGraph.vue";
import SchoolGraph from "./components/SchoolGraph.vue";
import MilitaryGraph from "./components/MilitaryGraph.vue";
import PoliceGraph from "./components/PoliceGraph.vue";
import TermGraph from "./components/TermGraph.vue";

const segs = [
  { key: "major", name: "专业图谱" },
  { key: "employment", name: "按就业查" },
  { key: "school", name: "学校图谱" },
  { key: "military", name: "军校图谱" },
  { key: "police", name: "公安院校" },
  { key: "term", name: "术语图谱" },
];
const view = ref("major");
</script>

<style scoped>
.page { padding: 24rpx 24rpx 60rpx; }
.hero { padding: 16rpx 8rpx 20rpx; }
.h1 { font-size: 40rpx; font-weight: 700; color: var(--xf-gold); }
.sub { display: block; margin-top: 10rpx; font-size: 24rpx; color: var(--xf-text-3); line-height: 1.6; }
.seg { display: flex; gap: 12rpx; margin-bottom: 18rpx; }
.seg-item {
  flex: 1; text-align: center; padding: 16rpx 0; border-radius: 999rpx;
  background: var(--xf-surface); border: 1px solid var(--xf-line);
}
.seg-item.on { background: var(--xf-gold-soft); border-color: var(--xf-gold); }
.seg-text { font-size: 26rpx; color: var(--xf-text-3); }
.seg-item.on .seg-text { color: var(--xf-gold); font-weight: 600; }
</style>
