<template>
  <view class="panel">
    <view class="panel-h">
      <text class="h3">层次圈层</text>
      <text class="rel">985 ⊂ 211 ⊂ 双一流（本图谱标注口径）</text>
    </view>
    <view v-for="t in tiers" :key="t.key" class="tier" @click="pick(t.key)">
      <view class="tier-top">
        <text class="tier-name">{{ t.name }}</text>
        <view class="tier-tags">
          <text class="tag" :class="'tag-' + natClass(t.nature)">{{ t.nature }}</text>
          <text v-if="t.incomplete" class="tag tag-warn">标注不完整</text>
        </view>
      </view>
      <text class="tier-desc">{{ t.desc }}</text>
      <text class="tier-note">{{ t.note }}</text>
      <text class="tier-count">{{ t.count }} 所</text>
    </view>
  </view>

  <scroll-view class="filters" scroll-x="true">
    <view class="chips">
      <wd-tag v-for="g in groups" :key="g.key" :type="curGroup === g.key ? 'primary' : 'default'"
              :plain="curGroup !== g.key" round @click="curGroup = g.key">{{ g.name }} {{ g.count }}</wd-tag>
    </view>
  </scroll-view>

  <view v-if="activeGroup" class="panel">
    <view class="panel-h">
      <text class="h3">{{ activeGroup.name }}</text>
      <text class="tag" :class="'tag-' + natClass(activeGroup.nature)">{{ activeGroup.nature }}</text>
    </view>
    <text class="p">{{ activeGroup.desc }}</text>
    <text v-if="activeGroup.composition_text" class="p dim">构成：{{ activeGroup.composition_text }}</text>
    <text v-if="activeGroup.source_note" class="p dim">{{ activeGroup.source_note }}</text>
    <view class="acts">
      <wd-button size="small" plain @click="open(activeGroup.source_url || meta.source_url)">查看来源 ↗</wd-button>
    </view>
  </view>

  <wd-search v-model="skw" placeholder="搜索校名 / 省份 / 主管部门" hide-cancel />

  <scroll-view class="filters" scroll-x="true">
    <view class="chips">
      <wd-tag v-for="p in provinces" :key="p" :type="curProv === p ? 'primary' : 'default'"
              :plain="curProv !== p" round @click="curProv = p">{{ p }}</wd-tag>
    </view>
  </scroll-view>

  <view class="filter-row">
    <text class="filter-k">主管部门</text>
    <view class="chips">
      <wd-tag v-for="c in supervisorOptions" :key="c" :type="curSupervisor === c ? 'primary' : 'default'"
              :plain="curSupervisor !== c" round @click="curSupervisor = c">{{ c }}</wd-tag>
    </view>
  </view>

  <view class="count">共 {{ schools.length }} 所院校</view>

  <view class="grid">
    <view v-for="s in schools" :key="s.name" class="scard">
      <view class="shead">
        <text class="sname">{{ s.name }}</text>
        <text class="sloc">{{ s.province }} · {{ s.city }}</text>
      </view>
      <view class="stags">
        <text v-for="g in groupNames(s)" :key="g.key" class="stag" :class="'stag-' + g.cls">{{ g.name }}</text>
      </view>
      <text class="smeta">{{ s.level }} · {{ s.nature }} · {{ s.supervisor }}<text v-if="s.category"> · {{ s.category }}</text></text>
    </view>
  </view>

  <view v-if="!schools.length" class="empty">没有匹配的院校，换个圈层或关键词试试。</view>

  <view class="panel warn">
    <text class="h3">口径提醒</text>
    <text class="p">{{ meta.caveat }}</text>
    <text class="p dim">底表：{{ meta.source }}</text>
    <view class="acts">
      <wd-button size="small" plain @click="open(meta.source_url)">教育部名单 ↗</wd-button>
      <wd-button size="small" plain @click="open(meta.dfc_source_url)">第二轮双一流名单 ↗</wd-button>
    </view>
  </view>
  <wd-toast />
</template>

<script setup lang="ts">
import { ref, computed } from "vue";
import { onLoad } from "@dcloudio/uni-app";
import { useToast } from "wot-design-uni";
import { ensureContent } from "@/utils/content";

const toast = useToast();
const meta = ref<Record<string, any>>({});
const tiers = ref<any[]>([]);
const leagues = ref<any[]>([]);
const allSchools = ref<any[]>([]);

const curGroup = ref("all");
const curProv = ref("全部省份");
const curSupervisor = ref("全部");
const skw = ref("");
function supCategory(s: any): string {
  const b = String(s.supervisor || "");
  if (/军委|解放军|武警部队|军队|部队/.test(b)) return "军校";
  if (b.includes("公安")) return "公安部";
  if (b.includes("司法")) return "司法部";
  if (b === "教育部" || b.includes("教育部直属")) return "教育部";
  if (b.includes("部")) return "其他部委";
  return "地方";
}
const supervisorOptions = computed(() => ["全部", "教育部", "其他部委", "地方", "军校"]);
const groupIndex = computed(() => {
  const map: Record<string, any> = {};
  tiers.value.forEach((t) => { map[t.key] = { ...t, kind: "tier" }; });
  leagues.value.forEach((l) => { map[l.key] = { ...l, kind: "league" }; });
  return map;
});
const groups = computed(() => [
  { key: "all", name: "全部", count: allSchools.value.length },
  ...tiers.value.map((t) => ({ key: t.key, name: t.name, count: t.count })),
  ...leagues.value.map((l) => ({ key: l.key, name: l.name, count: l.count })),
]);
const activeGroup = computed(() =>
  curGroup.value === "all" ? null : groupIndex.value[curGroup.value] || null
);
const schools = computed(() =>
  allSchools.value.filter(
    (s) =>
      (curGroup.value === "all" || s.groups.indexOf(curGroup.value) >= 0) &&
      (curProv.value === "全部省份" || s.province === curProv.value) &&
      (curSupervisor.value === "全部" || supCategory(s) === curSupervisor.value) &&
      (!skw.value ||
        (s.name + s.province + s.city + s.supervisor + s.category).indexOf(skw.value) >= 0)
  )
);
const provinces = computed(() => {
  const set: any[] = [];
  schools.value.forEach((s) => { if (s.province && set.indexOf(s.province) < 0) set.push(s.province); });
  return ["全部省份", ...set.sort()];
});
function pick(key: any) {
  curGroup.value = key;
  curProv.value = "全部省份";
  curSupervisor.value = "全部";
}
function natClass(nature: any) {
  if (nature === "官方工程" || nature === "官方口径") return "official";
  if (nature === "高校联盟") return "league";
  return "folk";
}
function groupNames(s: any) {
  const out: any[] = [];
  ["985", "211", "dfc"].forEach((k) => {
    if (s.groups.indexOf(k) >= 0) {
      const t = groupIndex.value[k];
      out.push({ key: k, name: k === "dfc" ? "双一流" : t.name.replace(" 工程", ""), cls: "tier" });
    }
  });
  leagues.value.forEach((l) => {
    if (s.groups.indexOf(l.key) >= 0) out.push({ key: l.key, name: l.name, cls: "league" });
  });
  return out;
}
function open(u: any) {
  // #ifdef H5
  window.open(u, "_blank");
  // #endif
  // #ifndef H5
  uni.setClipboardData({ data: u, success: () => toast.show("链接已复制，请在浏览器打开") });
  // #endif
}

onLoad(async () => {
  const data = await ensureContent();
  const sg = data.SCHOOL_GRAPH || {};
  meta.value = sg.meta || {};
  tiers.value = sg.tiers || [];
  leagues.value = sg.leagues || [];
  allSchools.value = sg.schools || [];
});
</script>

<style scoped>
.panel { background: var(--xf-surface); border: 1px solid var(--xf-line); border-radius: 0; padding: 22rpx; margin-bottom: 20rpx; }
.panel.warn { border-color: var(--xf-reach); background: var(--xf-fill-3); }
.panel-h { display: flex; align-items: center; justify-content: space-between; gap: 12rpx; margin-bottom: 12rpx; }
.h3 { font-size: 28rpx; font-weight: 600; color: var(--xf-text); }
.rel { font-size: 20rpx; color: var(--xf-text-4); }
.p { display: block; font-size: 23rpx; color: var(--xf-text-2); line-height: 1.7; }
.p.dim { color: var(--xf-text-3); font-size: 21rpx; margin-top: 8rpx; }
.tier { padding: 16rpx 0; border-top: 1px solid var(--xf-line); }
.tier:first-of-type { border-top: none; }
.tier-top { display: flex; align-items: center; justify-content: space-between; gap: 12rpx; }
.tier-name { font-size: 26rpx; font-weight: 600; color: var(--xf-text); }
.tier-tags { display: flex; gap: 8rpx; }
.tier-desc { display: block; margin-top: 8rpx; font-size: 22rpx; color: var(--xf-est); line-height: 1.65; }
.tier-note { display: block; margin-top: 6rpx; font-size: 20rpx; color: var(--xf-text-4); line-height: 1.6; }
.tier-count { display: block; margin-top: 8rpx; font-size: 22rpx; color: var(--xf-gold); }
.tag { font-size: 19rpx; padding: 3rpx 10rpx; border-radius: 999rpx; border: 1px solid var(--xf-line); color: var(--xf-text-3); }
.tag-official { color: var(--xf-safe); border-color: var(--xf-safe); }
.tag-league { color: var(--xf-match); border-color: var(--xf-match); }
.tag-folk { color: var(--xf-reach); border-color: var(--xf-reach); }
.tag-warn { color: var(--xf-danger); border-color: var(--xf-danger); }
.filters { white-space: nowrap; margin: 18rpx 0 14rpx; }
.chips { display: inline-flex; gap: 12rpx; padding: 2rpx 2rpx 6rpx; }
.filter-row { display: flex; align-items: flex-start; gap: 14rpx; margin: 6rpx 0 14rpx; }
.filter-k { flex: 0 0 auto; font-size: 21rpx; color: var(--xf-text-4); padding-top: 10rpx; }
.count { font-size: 22rpx; color: var(--xf-text-4); margin: 6rpx 0 14rpx; }
.grid { display: flex; flex-direction: column; gap: 20rpx; }
.empty { margin-top: 40rpx; text-align: center; font-size: 24rpx; color: var(--xf-text-4); }
.scard { background: var(--xf-surface); border: 1px solid var(--xf-line); border-radius: 0; padding: 20rpx; }
.shead { display: flex; align-items: baseline; justify-content: space-between; gap: 12rpx; }
.sname { font-size: 27rpx; font-weight: 600; color: var(--xf-text); }
.sloc { font-size: 21rpx; color: var(--xf-text-4); }
.stags { display: flex; flex-wrap: wrap; gap: 8rpx; margin: 12rpx 0; }
.stag { font-size: 19rpx; padding: 3rpx 10rpx; border-radius: 999rpx; }
.stag-tier { background: var(--xf-gold-soft); color: var(--xf-gold); }
.stag-league { background: var(--xf-match-soft); color: var(--xf-match); }
.smeta { font-size: 21rpx; color: var(--xf-text-4); }
.acts { display: flex; flex-wrap: wrap; gap: 12rpx; margin-top: 14rpx; }
</style>
