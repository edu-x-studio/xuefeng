<template>
  <view class="emp-note">从职业族反查可对应的专业。<text v-if="empOfficialUniversities > 0">其中 {{ empOfficialPaths }} 条来自 {{ empOfficialUniversities }} 所高校《就业质量报告》原文（标「官方」可点开核验）</text><text v-else>当前为通用职业分类推导，非官方逐专业就业统计。</text></view>
  <scroll-view class="filters" scroll-x="true">
    <view class="chips">
      <wd-tag v-for="f in familyOptions" :key="f" :type="curFamily === f || (!curFamily && f === '全部职业族') ? 'primary' : 'default'"
              :plain="!(curFamily === f || (!curFamily && f === '全部职业族'))" round
              @click="curFamily = f === '全部职业族' ? '' : f">{{ f }}</wd-tag>
    </view>
  </scroll-view>
  <view class="count">共 {{ reverseMajors.length }} 个专业{{ !empLoaded ? '（数据加载中或后端未连接）' : '' }}</view>
  <view class="grid">
    <view v-for="m in reverseMajors" :key="m.major" class="rmcard">
      <view class="mhead">
        <text class="mname">{{ m.major }}</text>
        <text v-if="m.hasOfficial" class="emp-official-chip">官方报告</text>
      </view>
      <view class="tags">
        <wd-tag v-for="j in m.jobs" :key="j.label" :type="j.official ? 'success' : 'default'" plain>{{ j.label }}</wd-tag>
      </view>
      <view v-if="m.officialSource" class="emp-src" @click="open(m.officialSource)">
        {{ m.officialUniversity }} · 查看报告 ↗
      </view>
    </view>
  </view>
  <view v-if="!reverseMajors.length" class="empty">暂无该职业族的专业映射。</view>
  <wd-toast />
</template>

<script setup lang="ts">
import { ref, computed } from "vue";
import { onLoad } from "@dcloudio/uni-app";
import { useToast } from "wot-design-uni";
import { api } from "@/utils/api";

const toast = useToast();
const empMap = ref<Record<string, any[]>>({});
const empLoaded = ref(false);
const empFamilies = ref<{ family: string; major_count: number }[]>([]);
const empOfficialPaths = ref(0);
const empOfficialUniversities = ref(0);
const curFamily = ref("");
const familyOptions = computed(() => ["全部职业族", ...empFamilies.value.map((f) => f.family)]);
const reverseMajors = computed(() => {
  const paths = Object.values(empMap.value).flat();
  const filtered = curFamily.value && curFamily.value !== "全部职业族"
    ? paths.filter((p) => p.family === curFamily.value)
    : paths;
  const map = new Map<string, Map<string, { label: string; official: boolean }>>();
  const sources = new Map<string, { url: string; university: string }>();
  for (const p of filtered) {
    if (!map.has(p.major)) map.set(p.major, new Map());
    const isOfficial = p.data_source === "official" && !!p.source_url;
    p.jobs.forEach((j: string) => {
      const key = j + (isOfficial ? "#o" : "");
      map.get(p.major)!.set(key, { label: j, official: isOfficial });
    });
    if (isOfficial && !sources.has(p.major)) {
      sources.set(p.major, { url: p.source_url, university: p.university || p.source_org || "高校" });
    }
  }
  return Array.from(map, ([major, jobs]) => {
    const src = sources.get(major);
    return {
      major,
      jobs: Array.from(jobs.values()),
      hasOfficial: !!src,
      officialSource: src?.url || "",
      officialUniversity: src?.university || "",
    };
  }).sort((a, b) => a.major.localeCompare(b.major, "zh"));
});

function open(u: any) {
  // #ifdef H5
  window.open(u, "_blank");
  // #endif
  // #ifndef H5
  uni.setClipboardData({ data: u, success: () => toast.show("链接已复制，请在浏览器打开") });
  // #endif
}

onLoad(async () => {
  try {
    const r: any = await api.employmentPaths();
    if (r && r.ok) {
      const map: Record<string, any[]> = {};
      for (const p of r.paths || []) {
        if (!map[p.major]) map[p.major] = [];
        map[p.major].push(p);
      }
      empMap.value = map;
      empOfficialPaths.value = Number(r.official_count || 0);
      empOfficialUniversities.value = Number(r.official_universities || 0);
      const famSet: Record<string, Set<string>> = {};
      for (const p of r.paths || []) {
        if (!famSet[p.family]) famSet[p.family] = new Set();
        famSet[p.family].add(p.major);
      }
      empFamilies.value = Object.keys(famSet)
        .map((f) => ({ family: f, major_count: famSet[f].size }))
        .sort((a, b) => b.major_count - a.major_count || a.family.localeCompare(b.family, "zh"));
      empLoaded.value = true;
    }
  } catch (e) {
    empLoaded.value = false;
  }
});
</script>

<style scoped>
.filters { white-space: nowrap; margin: 18rpx 0 14rpx; }
.chips { display: inline-flex; gap: 12rpx; padding: 2rpx 2rpx 6rpx; }
.count { font-size: 22rpx; color: var(--xf-text-4); margin: 6rpx 0 14rpx; }
.grid { display: flex; flex-direction: column; gap: 20rpx; }
.empty { margin-top: 40rpx; text-align: center; font-size: 24rpx; color: var(--xf-text-4); }
.emp-note { font-size: 21rpx; color: var(--xf-est); line-height: 1.6; background: var(--xf-surface); border-left: 4rpx solid var(--xf-gold); border-radius: 0; padding: 12rpx 16rpx; margin-bottom: 16rpx; }
.rmcard { background: var(--xf-surface); border: 1px solid var(--xf-line); border-radius: 0; padding: 18rpx 22rpx; }
.mhead { display: flex; justify-content: space-between; align-items: center; gap: 12rpx; }
.mname { font-size: 28rpx; font-weight: 600; color: var(--xf-text); }
.emp-official-chip { font-size: 18rpx; color: var(--xf-official); border: 1px solid var(--xf-official); padding: 2rpx 10rpx; border-radius: 0; flex-shrink: 0; }
.tags { display: flex; flex-wrap: wrap; gap: 10rpx; margin: 14rpx 0; }
.emp-src { font-size: 20rpx; color: var(--xf-official); margin-top: 10rpx; }
</style>
