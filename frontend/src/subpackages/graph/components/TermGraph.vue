<template>
  <wd-search v-model="tkw" placeholder="搜索术语 / 别名 / 释义" hide-cancel />

  <scroll-view class="filters" scroll-x="true">
    <view class="chips">
      <wd-tag v-for="c in termCats" :key="c" :type="curTermCat === c ? 'primary' : 'default'"
              :plain="curTermCat !== c" round @click="curTermCat = c">{{ c }}</wd-tag>
    </view>
  </scroll-view>

  <view class="seg">
    <view v-for="s in termSegs" :key="s.key" class="seg-item" :class="{ on: termView === s.key }"
          @click="termView = s.key">
      <text class="seg-text">{{ s.name }}</text>
    </view>
  </view>

  <template v-if="termView === 'terms'">
    <view class="count">共 {{ filteredTerms.length }} 个术语</view>
    <view class="grid">
      <view v-for="n in filteredTerms" :key="n.id" class="tcard">
        <view class="mhead">
          <text class="mname">{{ n.term }}</text>
          <wd-tag plain>{{ n.category }}</wd-tag>
        </view>
        <text v-if="n.aka && n.aka.length" class="aka">别名：{{ n.aka.join('、') }}</text>
        <text class="mcat">{{ n.definition }}</text>
        <view v-if="n.system" class="sys" @click="toggleSys(n.id)">
          <text class="k">⚙ 系统落点（点击{{ openSys[n.id] ? '收起' : '展开' }}）</text>
          <text v-if="openSys[n.id]" class="sys-body">{{ sysText(n.system) }}</text>
        </view>
      </view>
    </view>
    <view v-if="!filteredTerms.length" class="empty">没有匹配的术语，换个关键词试试。</view>
  </template>

  <template v-else>
    <view class="count">共 {{ filteredEdges.length }} 条关系</view>
    <view class="grid">
      <view v-for="(e, i) in filteredEdges" :key="i" class="ecard" @click="jumpTo(e.source)">
        <text class="eterm">{{ termName(e.source) }}</text>
        <text class="erel">{{ e.relation }}</text>
        <text class="eterm">{{ termName(e.target) }}</text>
      </view>
    </view>
    <view v-if="!filteredEdges.length" class="empty">没有匹配的关系。</view>
  </template>
</template>

<script setup lang="ts">
import { ref, computed, reactive } from "vue";
import { onLoad } from "@dcloudio/uni-app";
import { ensureContent } from "@/utils/content";

const glossaryNodes = ref<any[]>([]);
const glossaryEdges = ref<any[]>([]);
const termCatData = ref<any[]>([]);

const termCats = computed(() => ["全部", ...termCatData.value]);
const curTermCat = ref("全部");
const tkw = ref("");
const termView = ref("terms");
const termSegs = [
  { key: "terms", name: "术语" },
  { key: "edges", name: "关系网络" },
];
const openSys = reactive<Record<string, any>>({});
const termIndex = computed(() => {
  const m: Record<string, any> = {};
  glossaryNodes.value.forEach((n) => { m[n.id] = n; });
  return m;
});
const filteredTerms = computed(() =>
  glossaryNodes.value.filter(
    (n) =>
      (curTermCat.value === "全部" || n.category === curTermCat.value) &&
      (!tkw.value || (n.term + (n.aka || []).join("") + n.definition).includes(tkw.value))
  )
);
const filteredEdges = computed(() =>
  glossaryEdges.value.filter((e) => {
    const s = termIndex.value[e.source];
    const t = termIndex.value[e.target];
    if (curTermCat.value !== "全部") {
      const okS = s && s.category === curTermCat.value;
      const okT = t && t.category === curTermCat.value;
      if (!okS && !okT) return false;
    }
    if (tkw.value) {
      const hay = (s ? s.term : e.source) + (t ? t.term : e.target) + e.relation;
      if (!hay.includes(tkw.value)) return false;
    }
    return true;
  })
);
function toggleSys(id: any) { openSys[id] = !openSys[id]; }
function sysText(sys: any) {
  if (!sys) return "";
  const parts: any[] = [];
  const push = (k: any, v: any) => { if (v != null) parts.push(k + "：" + (Array.isArray(v) ? v.join("、") : v)); };
  push("表", sys.tables);
  push("文件", sys.files);
  push("字段", sys.fields);
  push("模块", sys.modules);
  push("接口", sys.api);
  push("取值", sys.values);
  push("来源", sys.data_source);
  push("实践", sys.practice);
  push("规则", sys.rule);
  push("工具", sys.tool);
  push("缓解", sys.mitigation);
  push("计数", sys.counts);
  if (sys.note) parts.push("注：" + sys.note);
  return parts.join("；");
}
function termName(id: any) { const n = termIndex.value[id]; return n ? n.term : id; }
function jumpTo(id: any) {
  curTermCat.value = "全部";
  tkw.value = termName(id);
  termView.value = "terms";
}

onLoad(async () => {
  const data = await ensureContent();
  const gl = data.GLOSSARY || {};
  glossaryNodes.value = gl.nodes || [];
  glossaryEdges.value = gl.edges || [];
  termCatData.value = (gl.meta && gl.meta.categories) || [];
});
</script>

<style scoped>
.filters { white-space: nowrap; margin: 18rpx 0 14rpx; }
.chips { display: inline-flex; gap: 12rpx; padding: 2rpx 2rpx 6rpx; }
.seg { display: flex; gap: 12rpx; margin-bottom: 18rpx; }
.seg-item { flex: 1; text-align: center; padding: 16rpx 0; border-radius: 999rpx; background: var(--xf-surface); border: 1px solid var(--xf-line); }
.seg-item.on { background: var(--xf-gold-soft); border-color: var(--xf-gold); }
.seg-text { font-size: 26rpx; color: var(--xf-text-3); }
.seg-item.on .seg-text { color: var(--xf-gold); font-weight: 600; }
.count { font-size: 22rpx; color: var(--xf-text-4); margin: 6rpx 0 14rpx; }
.grid { display: flex; flex-direction: column; gap: 20rpx; }
.empty { margin-top: 40rpx; text-align: center; font-size: 24rpx; color: var(--xf-text-4); }
.tcard { background: var(--xf-surface); border: 1px solid var(--xf-line); border-radius: 0; padding: 22rpx; }
.mhead { display: flex; justify-content: space-between; align-items: center; gap: 12rpx; }
.mname { font-size: 28rpx; font-weight: 600; color: var(--xf-text); }
.aka { display: block; margin-top: 8rpx; font-size: 21rpx; color: var(--xf-match); }
.mcat { display: block; font-size: 21rpx; color: var(--xf-text-4); margin-top: 6rpx; }
.k { font-size: 23rpx; color: var(--xf-gold); }
.sys { margin-top: 14rpx; padding-top: 14rpx; border-top: 1px solid var(--xf-line); }
.sys .sys-body { display: block; margin-top: 10rpx; font-size: 21rpx; color: var(--xf-est); line-height: 1.7; }
.ecard { background: var(--xf-surface); border: 1px solid var(--xf-line); border-radius: 0; padding: 18rpx 20rpx; display: flex; flex-direction: column; gap: 8rpx; }
.eterm { font-size: 25rpx; font-weight: 600; color: var(--xf-text); }
.erel { font-size: 21rpx; color: var(--xf-gold); line-height: 1.6; }
</style>
