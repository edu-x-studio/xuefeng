<template>
  <wd-search v-model="kw" placeholder="搜索专业名 / 标签，如：电气、天坑、考公" hide-cancel />

  <scroll-view class="filters" scroll-x="true">
    <view class="chips">
      <wd-tag v-for="c in cats" :key="c" :type="cur === c ? 'primary' : 'default'"
              :plain="cur !== c" round @click="cur = c">{{ c }}</wd-tag>
    </view>
  </scroll-view>

  <view class="count">共 {{ majors.length }} 个专业</view>

  <view class="grid">
    <view v-for="m in majors" :key="m.name" class="mcard" :class="'view-' + m.view">
      <view class="mhead">
        <text class="mname">{{ m.name }}</text>
        <wd-tag :type="tagType(m.view)" plain>{{ vlabel(m.view) }}</wd-tag>
      </view>
      <text class="mcat">{{ m.cat }}</text>
      <view class="mbody">
        <text class="k">定性观点：</text>
        <text class="t">{{ m.reason }}</text>
      </view>
      <view class="tags">
        <wd-tag v-for="t in m.tags" :key="t" type="default" plain>{{ t }}</wd-tag>
      </view>
      <view class="bias">
        <text class="k">⚖ 偏见校正：</text>
        <text class="t">{{ m.bias }}</text>
      </view>
      <view class="src">
        <text class="src-y">{{ m.source_year }} 年整理</text>
        <text class="src-n">{{ m.source_note }}</text>
      </view>
      <view class="verify" @click="copyVerify(m.verify)">
        <text>🔗 核验口径：{{ shortVerify(m.verify) }}</text>
        <text class="copy">复制</text>
      </view>
      <view class="emp-toggle" @click="toggleEmp(m.name)">
        <text class="k">💼 就业出口（{{ empOf(m.name).length ? empOf(m.name).length + ' 个职业族' : '暂未收录' }}）</text>
        <text class="emp-arrow">{{ empOpen[m.name] ? '收起 ▲' : '展开 ▼' }}</text>
      </view>
      <view v-if="empOpen[m.name]" class="emp-box">
        <block v-if="empOf(m.name).length">
          <view v-for="p in empOf(m.name)" :key="p.family" class="emp-family">
            <text class="emp-fname">{{ p.family }}</text>
            <view class="emp-jobs">
              <wd-tag v-for="j in p.jobs" :key="j" type="default" plain>{{ j }}</wd-tag>
            </view>
            <text class="emp-ev">{{ p.evidence }}（{{ p.source_year }} 年整理 · 通用推导）</text>
          </view>
        </block>
        <text v-else class="emp-none">该专业暂未收录出口数据（仅展示已整理映射的专业，不编造）。</text>
      </view>
      <view class="cs-toggle" @click="goCivil(m.name)">
        <text class="k">🏛 考公出口（该专业能报多少岗位）</text>
        <text class="emp-arrow">查看 ›</text>
      </view>
    </view>
  </view>

  <view v-if="!majors.length" class="empty">没有匹配的专业，试试其他关键词。</view>
  <wd-toast />
</template>

<script setup lang="ts">
import { ref, computed, reactive } from "vue";
import { onLoad } from "@dcloudio/uni-app";
import { useToast } from "wot-design-uni";
import { CATS, VIEW_LABEL, ensureContent } from "@/utils/content";
import { api } from "@/utils/api";

const toast = useToast();
const MAJORS_DATA = ref<any[]>([]);
const cats = ["全部", ...CATS];
const cur = ref("全部");
const kw = ref("");
const majors = computed(() =>
  MAJORS_DATA.value.filter(
    (m) =>
      (cur.value === "全部" || m.cat === cur.value) &&
      (!kw.value || (m.name + m.tags.join("") + m.reason).includes(kw.value))
  )
);
function vlabel(v: any) { return (VIEW_LABEL as any)[v]; }
function tagType(v: any) { return ({ recommend: "success", caution: "warning", avoid: "danger" } as any)[v] || "default"; }
function shortVerify(s: any) { return s.length > 32 ? s.slice(0, 32) + "…" : s; }
function copyVerify(s: any) {
  uni.setClipboardData({ data: s, success: () => toast.show("核验口径已复制") });
}

// 就业出口映射
const empMap = ref<Record<string, any[]>>({});
const empOpen = reactive<Record<string, boolean>>({});
function toggleEmp(name: string) { empOpen[name] = !empOpen[name]; }
function empOf(name: string): any[] { return empMap.value[name] || []; }
function goCivil(name: string) {
  uni.navigateTo({ url: "/subpackages/civilService/civilService?major=" + encodeURIComponent(name) });
}

onLoad(async () => {
  const data = await ensureContent();
  MAJORS_DATA.value = data.MAJORS || [];
  // 就业出口映射按需加载（失败静默降级）
  try {
    const r: any = await api.employmentPaths();
    if (r && r.ok) {
      const map: Record<string, any[]> = {};
      for (const p of r.paths || []) {
        if (!map[p.major]) map[p.major] = [];
        map[p.major].push(p);
      }
      empMap.value = map;
    }
  } catch (e) { /* 后端未连接时静默降级 */ }
});
</script>

<style scoped>
.filters { white-space: nowrap; margin: 18rpx 0 14rpx; }
.chips { display: inline-flex; gap: 12rpx; padding: 2rpx 2rpx 6rpx; }
.count { font-size: 22rpx; color: var(--xf-text-4); margin: 6rpx 0 14rpx; }
.grid { display: flex; flex-direction: column; gap: 20rpx; }
.empty { margin-top: 40rpx; text-align: center; font-size: 24rpx; color: var(--xf-text-4); }
.mcard { background: var(--xf-surface); border: 1px solid var(--xf-line); border-radius: 0; padding: 22rpx; }
.mhead { display: flex; justify-content: space-between; align-items: center; gap: 12rpx; }
.mname { font-size: 28rpx; font-weight: 600; color: var(--xf-text); }
.mcat { display: block; font-size: 21rpx; color: var(--xf-text-4); margin-top: 6rpx; }
.mbody { margin-top: 14rpx; }
.k { font-size: 23rpx; color: var(--xf-gold); }
.t { font-size: 23rpx; color: var(--xf-text-2); line-height: 1.7; }
.tags { display: flex; flex-wrap: wrap; gap: 10rpx; margin: 14rpx 0; }
.bias { background: var(--xf-bg); border-radius: 0; padding: 14rpx; }
.src { display: flex; justify-content: space-between; margin-top: 14rpx; gap: 12rpx; }
.src-y { font-size: 20rpx; color: var(--xf-text-3); }
.src-n { font-size: 20rpx; color: var(--xf-text-4); flex: 1; text-align: right; }
.verify { display: flex; justify-content: space-between; align-items: center; gap: 12rpx; margin-top: 14rpx; padding-top: 14rpx; border-top: 1px solid var(--xf-line); font-size: 21rpx; color: var(--xf-match); }
.copy { color: var(--xf-gold); }
.emp-toggle { display: flex; justify-content: space-between; align-items: center; gap: 12rpx; margin-top: 14rpx; padding-top: 14rpx; border-top: 1px solid var(--xf-line); }
.emp-arrow { font-size: 20rpx; color: var(--xf-gold); }
.emp-box { margin-top: 12rpx; background: var(--xf-bg); border-radius: 0; padding: 14rpx; }
.emp-family { padding: 8rpx 0; }
.emp-family + .emp-family { border-top: 1px solid var(--xf-line); }
.emp-fname { display: block; font-size: 23rpx; font-weight: 600; color: var(--xf-match); margin-bottom: 8rpx; }
.emp-jobs { display: flex; flex-wrap: wrap; gap: 10rpx; }
.emp-ev { display: block; margin-top: 8rpx; font-size: 19rpx; color: var(--xf-text-4); line-height: 1.6; }
.emp-none { font-size: 21rpx; color: var(--xf-text-4); line-height: 1.6; }
.cs-toggle { display: flex; justify-content: space-between; align-items: center; gap: 12rpx; margin-top: 14rpx; padding-top: 14rpx; border-top: 1px solid var(--xf-line); }
</style>
