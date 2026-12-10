<template>
  <wd-popup v-model="inner" position="bottom" :safe-area-inset-bottom="true"
            custom-style="height:78vh;border-radius:0">
    <view class="ld">
      <view class="ld-head">
        <text class="ld-title">本省数据溯源</text>
        <text class="ld-close" @click="inner = false">关闭 ✕</text>
      </view>
      <scroll-view class="ld-body" scroll-y="true">
        <view v-if="loading" class="ld-tip">加载中…</view>
        <view v-else-if="err" class="ld-tip ld-err">{{ err }}</view>
        <block v-else-if="data">
          <view class="ld-lead">
            <text class="ld-lead-t">一句话结论</text>
            <text class="ld-lead-v">{{ data.school_lines.official }} 行官方校线 · {{ data.school_lines.estimated_real }} 行真实抓取 · 数据版本 {{ data.data_date }}</text>
          </view>

          <view class="ld-sec">
            <text class="ld-h3">来源分布</text>
            <view class="ld-kv" v-for="t in breakdownTiers" :key="t.key">
              <text class="ld-k">{{ t.label }}</text><text class="ld-v">{{ t.rows }} 行 · {{ t.pct }}%</text>
            </view>
          </view>

          <view class="ld-sec">
            <text class="ld-h3">各板块规模</text>
            <view class="ld-kv" v-for="d in datasetRows" :key="d.key">
              <text class="ld-k">{{ d.label }}</text>
              <text class="ld-v">{{ d.rows }} 行<text v-if="d.pct"> · 官方 {{ d.pct }}%</text></text>
            </view>
          </view>

          <view class="ld-sec">
            <text class="ld-h3">官方省控线覆盖</text>
            <text class="ld-p">{{ data.official_provinces.length }} 省已接入官方省控线（2022–2026，逐年可溯源）。</text>
            <text v-if="province" class="ld-p">{{ province }}：{{ data.province_scope.official_control_line ? '已覆盖官方省控线' : '未覆盖官方省控线' }}。</text>
          </view>

          <view v-if="province && data.sources.files" class="ld-sec">
            <text class="ld-h3">{{ province }} 官方投档表台账</text>
            <view v-for="(l, i) in data.sources.links" :key="i" class="ld-link" @click="open(l.source_url)">
              <text class="ld-link-t">{{ l.file || '原始文件' }} · {{ l.rows }} 行</text>
              <text class="ld-link-u">{{ l.source_org || '官方来源' }} ↗</text>
            </view>
          </view>

          <view v-if="data.province_scope.missing_official_hint" class="ld-sec ld-missing">
            <text class="ld-p">{{ data.province_scope.missing_official_hint }}</text>
          </view>

          <view class="ld-sec" v-if="data.health.available">
            <text class="ld-h3">数据体检摘要</text>
            <text class="ld-p">交叉校验 {{ data.health.cross_check.checked }} 行 / 告警 {{ data.health.cross_check.warnings }} 行；确定性错误 {{ data.health.control_line_violations }} 行；种子 {{ data.health.seed.ok ? '完整' : '缺失' }}。</text>
          </view>

          <view class="ld-sec ld-caveat">
            <text class="ld-p">{{ data.caveat }}</text>
          </view>
        </block>
      </scroll-view>
    </view>
  </wd-popup>
</template>

<script setup lang="ts">
import { ref, computed, watch } from "vue";
import { api } from "@/utils/api";
import { useToast } from "wot-design-uni";

// A2 溯源明细抽屉：由「我的 → 关于这个工具 → 内容可溯」打开。
// 展示该省数据来源 / 官方覆盖 / 台账链接 / 体检摘要，全部来自 /api/data-lineage。
const props = withDefaults(defineProps<{
  modelValue: boolean;
  province?: string;
  subject?: string;
}>(), { province: "", subject: "" });
const emit = defineEmits<{ (e: "update:modelValue", v: boolean): void }>();

const inner = computed({
  get: () => props.modelValue,
  set: (v: boolean) => emit("update:modelValue", v),
});

const toast = useToast();
const data = ref<any>(null);
const loading = ref(false);
const err = ref("");

function sourceLabel(k: string | number) {
  const key = String(k);
  return ({ official: "官方发布", official_transcribed: "官方原件转录",
           estimated_real: "真实抓取·公开整理", third_party_transcribed: "第三方文本转录",
           estimated: "模型估算", derived: "算法派生", demo: "演示数据",
           real: "真实抓取", unknown: "未登记来源（需排查）" } as any)[key] || key;
}

// 固定四档 + unknown：即使某档为 0 也显示，避免「官方 0 行」被静默隐藏。
const ALWAYS_SHOW = ["official", "estimated", "unknown"];
const breakdownTiers = computed(() => {
  const breakdown = data.value?.school_lines?.breakdown;
  if (breakdown && breakdown.tiers) {
    return Object.keys(breakdown.tiers)
      .map((key) => ({
        key,
        label: sourceLabel(key),
        rows: breakdown.tiers[key] || 0,
        pct: breakdown.pct && breakdown.pct[key] != null ? breakdown.pct[key] : 0,
      }))
      // 8 档全渲染会让 0 行档位占屏；但 official 0 行必须可见（不能静默隐藏）
      .filter((t) => t.rows > 0 || ALWAYS_SHOW.includes(t.key));
  }
  return Object.entries(data.value?.school_lines?.by_source || {}).map(([key, rows]) => ({
    key, label: sourceLabel(key), rows: rows as number, pct: 0,
  }));
});

// B0：板块清单来自 /api/data-lineage 的 datasets（注册表派生），前端不再写死
const datasetRows = computed(() => {
  const datasets = data.value?.datasets || {};
  return Object.keys(datasets)
    .map((key) => {
      const d = datasets[key] || {};
      const sum = d.summary || {};
      return {
        key,
        label: d.label || key,
        rows: sum.rows || 0,
        pct: sum.official_pct || 0,
        mode: d.mode || "rows",
      };
    })
    .filter((d) => d.rows > 0);
});

async function load() {
  loading.value = true;
  err.value = "";
  data.value = null;
  try {
    const r: any = await api.dataLineage({ province: props.province, subject: props.subject });
    if (r && r.ok) data.value = r;
    else err.value = (r && r.message) || "暂无溯源数据";
  } catch (e: any) {
    err.value = e && e.message ? e.message : "加载失败";
  } finally {
    loading.value = false;
  }
}

watch(inner, (v) => { if (v) load(); });

function open(url: string) {
  if (!url) return;
  // #ifdef H5
  window.open(url, "_blank");
  // #endif
  // #ifndef H5
  uni.setClipboardData({ data: url, success: () => toast.show("链接已复制，请在浏览器打开") });
  // #endif
}
</script>

<style scoped>
.ld { display: flex; flex-direction: column; height: 78vh; }
.ld-head { display: flex; align-items: center; justify-content: space-between; padding: 24rpx 28rpx; border-bottom: 1rpx solid var(--xf-line); }
.ld-title { font-size: 30rpx; font-weight: 700; color: var(--xf-text); }
.ld-close { font-size: 22rpx; color: var(--xf-text-3); padding: 8rpx 12rpx; }
.ld-body { flex: 1; padding: 12rpx 28rpx 60rpx; }
.ld-tip { padding: 40rpx 0; text-align: center; font-size: 24rpx; color: var(--xf-text-3); }
.ld-err { color: var(--xf-danger-text); }
.ld-lead { display: flex; flex-direction: column; gap: 8rpx; padding: 20rpx; margin-top: 16rpx; background: var(--xf-gold-soft); border-left: 6rpx solid var(--xf-gold); }
.ld-lead-t { font-size: 21rpx; color: var(--xf-text-3); }
.ld-lead-v { font-size: 25rpx; font-weight: 600; color: var(--xf-text); line-height: 1.6; }
.ld-sec { margin-top: 26rpx; }
.ld-h3 { display: block; font-size: 24rpx; font-weight: 600; color: var(--xf-gold); margin-bottom: 12rpx; }
.ld-kv { display: flex; justify-content: space-between; padding: 10rpx 0; border-bottom: 1rpx solid var(--xf-line-soft); }
.ld-k { font-size: 23rpx; color: var(--xf-text-2); }
.ld-v { font-size: 23rpx; color: var(--xf-text); font-variant-numeric: tabular-nums; }
.ld-p { display: block; font-size: 22rpx; color: var(--xf-text-2); line-height: 1.7; margin-bottom: 8rpx; }
.ld-link { display: flex; flex-direction: column; gap: 4rpx; padding: 14rpx 0; border-bottom: 1rpx solid var(--xf-line-soft); }
.ld-link-t { font-size: 23rpx; color: var(--xf-text); }
.ld-link-u { font-size: 20rpx; color: var(--xf-real); }
.ld-missing { padding: 18rpx; background: var(--xf-reach-soft); border-left: 6rpx solid var(--xf-reach); }
.ld-missing .ld-p { color: var(--xf-danger-text); }
.ld-caveat { padding: 18rpx; background: var(--xf-fill-2); }
.ld-caveat .ld-p { color: var(--xf-text-3); }
</style>
