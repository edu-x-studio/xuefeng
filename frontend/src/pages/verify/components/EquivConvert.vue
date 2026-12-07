<template>
  <view class="section">
    <view class="section-head">
      <text class="h3">等位分换算（跨年）</text>
      <wd-tag type="primary" plain>C2</wd-tag>
    </view>
    <text class="small">用查专业页的省份/科类，把某一年的分数或位次换算到另一年；锚点是稀疏批次线，区间外为外推值。</text>
    <text v-if="eqHint" class="small warn-text">{{ eqHint }}</text>

    <wd-cell-group border>
      <wd-picker v-model="eq.year" label="源年份" :columns="yearLabels" placeholder="请选择" label-width="30%"></wd-picker>
      <wd-picker v-model="eq.target" label="目标年份" :columns="yearLabels" placeholder="请选择" label-width="30%"></wd-picker>
      <wd-input v-model="eq.score" label="源年分数" type="digit" placeholder="可空（默认用上方位次）" label-width="30%"></wd-input>
    </wd-cell-group>

    <view class="actions">
      <wd-button type="primary" plain block :loading="eqLoading" @click="runEquiv">换算等位分</wd-button>
    </view>
    <text v-if="eqErr" class="err">{{ eqErr }}</text>

    <view v-if="eqRes" class="eq-box">
      <view class="eq-line">
        <text class="eq-k">{{ eqRes.from.year }} 年</text>
        <text class="eq-v">≈{{ eqRes.from.score }} 分 / 位次 {{ eqRes.from.rank }}</text>
      </view>
      <view class="eq-line">
        <text class="eq-k">{{ eqRes.to.year }} 年</text>
        <text class="eq-v">≈{{ eqRes.to.score }} 分 / 位次 {{ eqRes.to.rank }}</text>
      </view>
      <view class="eq-line">
        <text class="eq-k">等效分差</text>
        <text class="eq-v">{{ deltaLabel }}</text>
      </view>
      <text class="small">换算方法：{{ methodLabel }}</text>
      <text v-if="eqRes.caveat" class="small warn-text">{{ eqRes.caveat }}</text>
      <text class="dsrc">{{ eqRes.note }}</text>

      <wd-collapse v-model="eqOpen">
        <wd-collapse-item title="查看目标年锚点（位次→分数）" name="anchors">
          <view class="anchor" v-for="a in eqRes.to.anchors" :key="a.tier">
            <text class="anchor-t">{{ a.tier }}</text>
            <text class="anchor-v">{{ a.score }} 分 / 位次 {{ a.rank }}</text>
          </view>
        </wd-collapse-item>
      </wd-collapse>
    </view>
  </view>
  <wd-toast />
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from "vue";
import { useToast } from "wot-design-uni";
import { api } from "@/utils/api";

const props = defineProps<{ p: { province: string; subject: string; user_rank: string | number } }>();
const toast = useToast();

const eq = reactive({ year: "", target: "", score: "" });
const years = ref<any[]>([]);
const eqRes = ref<any>(null);
const eqErr = ref("");
const eqLoading = ref(false);
const eqOpen = ref<string[]>([]);

const yearLabels = computed(() => years.value.map((y) => y.year + " · " + dsLabel(y.data_source)));
const eqHint = computed(() => {
  if (!props.p.province || !props.p.subject) return "";
  if (years.value.length === 1) {
    return `该省/科类目前只有 ${years.value[0].year} 年有可用锚点（${dsLabel(years.value[0].data_source)}），暂无法跨年换算。`;
  }
  if (!years.value.length) return "该省/科类暂无可用锚点（数据服务未连接或未覆盖），无法跨年换算。";
  return "";
});
const deltaLabel = computed(() => {
  const r = eqRes.value;
  if (!r) return "";
  const d = r.delta_score;
  const word = d > 0 ? "更高" : d < 0 ? "更低" : "持平";
  return (d > 0 ? "+" : "") + d + " 分（目标年" + word + "）";
});
const methodLabel = computed(() => {
  const m = eqRes.value && eqRes.value.method;
  return m === "percentile" ? "按考生规模归一（percentile）" : "同位次等效分（rank）";
});

function dsLabel(ds: any) {
  if (ds === "official") return "官方";
  if (ds === "official_table") return "一分一段表";
  if (ds === "estimated") return "估算";
  return "样例";
}
function yearOf(v: any) {
  const m = String(v || "").match(/\d{4}/);
  return m ? Number(m[0]) : 0;
}
async function loadYears() {
  if (!props.p.province || !props.p.subject) return;
  try {
    const j: any = await api.equivYears(props.p.province, props.p.subject);
    years.value = j.years || [];
    if (years.value.length >= 2 && !eq.year) {
      eq.year = yearLabels.value[0];
      eq.target = yearLabels.value[1];
    }
  } catch (e: any) {
    years.value = [];
  }
}
async function runEquiv() {
  eqErr.value = "";
  if (!props.p.province || !props.p.subject) {
    toast.show("请先选择省份 / 科类");
    return;
  }
  const y = yearOf(eq.year);
  const t = yearOf(eq.target);
  if (!y || !t) {
    toast.show("请先选择源年份与目标年份");
    return;
  }
  const params: any = { province: props.p.province, subject: props.p.subject, year: y, target_year: t };
  if (eq.score) params.score = Number(eq.score);
  else if (props.p.user_rank) params.rank = Number(props.p.user_rank);
  else {
    toast.show("请填写位次或分数");
    return;
  }
  eqLoading.value = true;
  try {
    eqRes.value = await api.equivConvert(params);
  } catch (e: any) {
    eqErr.value = (e && e.message) ? e.message : "数据服务未连接，可在「我的」开启演示模式先体验";
  } finally {
    eqLoading.value = false;
  }
}

watch(() => props.p.province + "|" + props.p.subject, loadYears, { immediate: true });
</script>

<style scoped>
.section { margin-bottom: 24rpx; }
.section-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 14rpx; }
.h3 { font-size: 30rpx; font-weight: 600; color: var(--xf-text); }
.small { display: block; font-size: 21rpx; color: var(--xf-text-3); line-height: 1.6; margin-bottom: 10rpx; }
.warn-text { color: var(--xf-reach); }
.err { display: block; color: var(--xf-danger); font-size: 22rpx; margin-top: 10rpx; }
.actions { margin-top: 18rpx; }
.dsrc { display: block; margin-top: 10rpx; font-size: 19rpx; color: var(--xf-text-4); line-height: 1.6; }
.eq-box { margin-top: 18rpx; padding: 18rpx 20rpx; background: var(--xf-surface); border: 1px solid var(--xf-line); }
.eq-line { display: flex; justify-content: space-between; align-items: baseline; padding: 8rpx 0; border-bottom: 1px solid var(--xf-line); }
.eq-k { font-size: 24rpx; color: var(--xf-text-3); }
.eq-v { font-size: 24rpx; font-weight: 600; color: var(--xf-text); }
.anchor { display: flex; justify-content: space-between; padding: 8rpx 0; font-size: 21rpx; color: var(--xf-text-2); }
.anchor-t { color: var(--xf-gold); }
.anchor-v { color: var(--xf-text-2); }
</style>
