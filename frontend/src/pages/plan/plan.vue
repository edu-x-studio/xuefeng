<template>
  <wd-config-provider :theme="$theme.mode" :theme-vars="themeVars" :custom-style="$theme.style">
    <view class="page">
      <!-- 打印专用页眉（屏幕上不显示，打印时替代 App 导航栏） -->
      <view class="print-head">
        <text class="print-title">志愿表草稿</text>
        <text class="print-meta">{{ printMeta }}</text>
      </view>

      <view v-if="!hasPlan" class="xf-hero">
        <view class="xf-tile xf-tile--gold">
          <app-icon name="list" color="gold" :size="36"></app-icon>
        </view>
        <view class="xf-hero-body">
          <text class="xf-h1">志愿表</text>
          <text class="xf-sub">按冲稳保整理成表，填好拟报专业后可直接打印或存成 PDF。全程只存本机。</text>
        </view>
      </view>

      <view v-if="isEmpty" class="empty-wrap">
        <view class="xf-card empty-card">
          <view class="xf-empty">
            <app-icon name="list" color="muted" :size="64"></app-icon>
            <text class="xf-empty-title">还没有志愿表</text>
            <text class="xf-empty-desc">先按位次生成一份冲稳保院校清单，再来这里调整顺序、填专业、导出。</text>
          </view>
          <view class="xf-action xf-action--primary" @click="goRecommend">
            <view class="xf-tile xf-tile--gold">
              <app-icon name="school" color="gold" :size="32"></app-icon>
            </view>
            <view class="xf-action-label">
              <text class="xf-action-title">去生成院校推荐</text>
              <text class="xf-action-desc">用你的位次算出冲稳保三档院校</text>
            </view>
            <app-icon name="chevron-right" color="goldDim" :size="26"></app-icon>
          </view>
          <view class="link-row" @click="goCompass">
            <app-icon name="calendar" color="muted" :size="28"></app-icon>
            <text class="link-row-t">查看历年省控线（2022–2026）</text>
            <app-icon name="chevron-right" color="subtle" :size="24"></app-icon>
          </view>
        </view>
      </view>

      <view v-if="hasPlan" class="section">
        <view class="xf-card meta-card">
          <view class="meta-row">
            <app-icon name="user" color="muted" :size="26"></app-icon>
            <text class="meta-line">{{ plan.province }} · {{ plan.subject }} · {{ plan.user_rank }} 名</text>
            <text class="meta-time">{{ timeLabel }}</text>
          </view>
          <view v-if="plan.major" class="meta-row">
            <app-icon name="bulb" color="muted" :size="26"></app-icon>
            <text class="meta-line">目标专业：{{ plan.major }}</text>
          </view>
        </view>
      </view>

      <!-- S10-B：志愿个数上限（各省本科批配额） -->
      <view v-if="hasPlan && volLimit" class="section">
        <VolLimitCard :vol-limit="volLimit" :rows="rows" @open-source="openVolLimitSource" />
      </view>

      <!-- 保底安全网 -->
      <view v-if="hasPlan" class="section">
        <SafeNetCard :breach="breach" :patch-diff="patchDiff" :patch-added-names="patchAddedNames" :patching="patching" @patch-safe="patchSafe" />
      </view>

      <!-- 三档明细 -->
      <view v-if="hasPlan" class="section">
        <view v-for="g in groups" :key="g.level" class="grp" :class="'grp--' + levelClass(g.level)">
          <view class="grp-head">
            <view class="grp-head-left">
              <app-icon :name="levelIcon(g.level)" :color="levelColor(g.level)" :size="28"></app-icon>
              <text class="grp-title" :class="levelClass(g.level)">{{ g.title }}</text>
              <text class="grp-count">{{ g.rows.length }}</text>
            </view>
            <view v-if="volLimit && volLimit.mode === '院校专业组'" class="grp-adjust no-print" @click="toggleAdjust(g.level)">
              <text class="adj-label">服从调剂</text>
              <view class="adj-switch" :class="adjust[g.level] ? 'on' : 'off'">
                <text class="adj-knob">{{ adjust[g.level] ? '是' : '否' }}</text>
              </view>
            </view>
            <text v-else-if="volLimit && volLimit.mode === '专业+院校'" class="grp-sub">专业+院校模式无调剂</text>
          </view>

          <view v-for="(r, i) in g.rows" :key="r.key" class="row">
            <text class="row-idx">{{ i + 1 }}</text>
            <view class="row-info">
              <view class="row-name-line">
                <text class="row-name">{{ r.name }}</text>
                <text v-if="rowBreach(r) === 'breach'" class="row-breach">失守</text>
              </view>
              <text class="row-meta">{{ r.tier }} · {{ r.province }}<text v-if="r.line"> · 去年 {{ r.line }} 分<text v-if="r.line_rank"> / 位次 {{ r.line_rank }}</text><text v-if="r.line_year">（{{ r.line_year }}）</text></text></text>
              <text v-if="rowBreach(r) === 'breach'" class="row-breach-tip">你的位次 {{ plan.user_rank }} 比该校最低投档位次 {{ r.line_rank }} 更靠后，够不上</text>
            </view>
            <view class="row-right">
              <input class="row-major" v-model="r.major" placeholder="拟报专业" />
              <view class="row-actions no-print">
                <view class="row-move" @click="move(r.key, 'up')">
                  <app-icon name="arrow-up" color="subtle" :size="26"></app-icon>
                </view>
                <view class="row-move" @click="move(r.key, 'down')">
                  <app-icon name="arrow-down" color="subtle" :size="26"></app-icon>
                </view>
              </view>
            </view>
          </view>
          <text v-if="isNoRow(g)" class="grp-empty">该档暂无院校，可回到院校池放宽条件。</text>
        </view>
      </view>

      <!-- 动作区 -->
      <view v-if="hasPlan" class="section">
        <text class="fill-stat">已填拟报专业 {{ stats.filled }} / {{ stats.total }}</text>

        <view class="actions no-print">
          <!-- #ifdef H5 -->
          <view class="xf-action xf-action--primary" @click="print">
            <view class="xf-tile xf-tile--gold">
              <app-icon name="printer" color="gold" :size="32"></app-icon>
            </view>
            <view class="xf-action-label">
              <text class="xf-action-title">打印 / 另存为 PDF</text>
              <text class="xf-action-desc">自动隐藏按钮，切浅色 A4 版式</text>
            </view>
            <app-icon name="chevron-right" color="goldDim" :size="26"></app-icon>
          </view>
          <!-- #endif -->
          <!-- #ifndef H5 -->
          <!-- S11：首发微信小程序端——canvas 绘制志愿表为图片，可存相册/转发 -->
          <view class="xf-action xf-action--primary" @click="exportImage">
            <view class="xf-tile xf-tile--gold">
              <app-icon name="download" color="gold" :size="32"></app-icon>
            </view>
            <view class="xf-action-label">
              <text class="xf-action-title">导出为图片</text>
              <text class="xf-action-desc">生成志愿表长图，可存相册或转发</text>
            </view>
            <app-icon name="chevron-right" color="goldDim" :size="26"></app-icon>
          </view>
          <!-- #endif -->

          <view class="xf-action" @click="copy">
            <view class="xf-tile">
              <app-icon name="copy" color="subtle" :size="30"></app-icon>
            </view>
            <view class="xf-action-label">
              <text class="xf-action-title">复制为文本</text>
              <text class="xf-action-desc">粘到微信 / 备忘录里继续改</text>
            </view>
            <app-icon name="chevron-right" color="subtle" :size="26"></app-icon>
          </view>

          <view class="xf-action" @click="toggleFillOrder">
            <view class="xf-tile">
              <app-icon name="trending-up" color="subtle" :size="30"></app-icon>
            </view>
            <view class="xf-action-label">
              <text class="xf-action-title">{{ showFillOrder ? "收起填报顺序" : "看填报顺序" }}</text>
              <text class="xf-action-desc">按往年投档位次的相对可及性排序</text>
            </view>
            <app-icon :name="showFillOrder ? 'chevron-down' : 'chevron-right'" color="subtle" :size="26"></app-icon>
          </view>

          <view class="xf-action" @click="copyFillOrder">
            <view class="xf-tile">
              <app-icon name="download" color="subtle" :size="30"></app-icon>
            </view>
            <view class="xf-action-label">
              <text class="xf-action-title">复制填报顺序</text>
              <text class="xf-action-desc">带序号的纯文本清单，可直接照抄</text>
            </view>
            <app-icon name="chevron-right" color="subtle" :size="26"></app-icon>
          </view>

          <view class="xf-action" @click="goRecommend">
            <view class="xf-tile">
              <app-icon name="refresh" color="subtle" :size="30"></app-icon>
            </view>
            <view class="xf-action-label">
              <text class="xf-action-title">重新生成</text>
              <text class="xf-action-desc">回到院校池换条件再出表</text>
            </view>
            <app-icon name="chevron-right" color="subtle" :size="26"></app-icon>
          </view>
        </view>

        <!-- S8-D：按可及性排序的填报顺序；S9-B 跨年/跨批次可比性标注 -->
        <FillOrderPanel v-if="showFillOrder && hasPlan" :fill-order="fillOrder" />

        <view class="disclaimer">
          <app-icon name="shield" color="subtle" :size="26"></app-icon>
          <text class="disclaimer-t">本表仅为学习参考：院校池不等于录取承诺，正式填报请以各省考试院与院校招生网为准。</text>
        </view>
      </view>
    </view>
    <!-- S11：小程序端导出图片用的离屏 canvas（移到屏幕外，不影响布局） -->
    <!-- #ifndef H5 -->
    <canvas canvas-id="plan-export-canvas" class="export-canvas" />
    <!-- #endif -->
    <wd-toast></wd-toast>
  </wd-config-provider>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { onLoad, onShow } from "@dcloudio/uni-app";
import { useToast } from "wot-design-uni";
import { themeVars, levelColor, levelIcon } from "@/utils/theme";
import { api } from "@/api";
import { PLAN_KEY, applyMajors, breachStats, breachStatus, buildFillOrderText, buildPlanText, collectMajors, diffSafePatch, fillOrder as buildFillOrder, fillStats, flattenPlan, formatTime, groupRows, selectBackstops } from "@/utils/plan";
import VolLimitCard from "./components/VolLimitCard.vue";
import SafeNetCard from "./components/SafeNetCard.vue";
import FillOrderPanel from "./components/FillOrderPanel.vue";

const toast = useToast();
const plan = ref<any>(null);
const rows = ref<any[]>([]);
const patching = ref(false);
const patchDiff = ref<any>(null);   // S7-E 补位前后对比
const showFillOrder = ref(false);   // S8-D 填报顺序展开开关
const volLimit = ref<any>(null);   // S10-B：本省志愿个数上限（本科批配额）
const adjust = ref<Record<string, boolean>>({ 冲: true, 稳: true, 保: true });  // S10-B：各组服从专业调剂

const patchAddedNames = computed(() => (patchDiff.value?.added || []).map((s: any) => s.name).join("、"));
const hasPlan = computed(() => !!plan.value);
const isEmpty = computed(() => !plan.value);
const groups = computed(() => groupRows(rows.value));
const stats = computed(() => fillStats(rows.value));
const timeLabel = computed(() => formatTime(plan.value && plan.value.at));

// 打印页眉：把「谁的表、什么条件、什么时候生成」印在纸上，脱离手机也能对上人
const printMeta = computed(() => {
  const p = plan.value;
  if (!p) return "";
  return `${p.province} · ${p.subject} · 位次 ${p.user_rank}${p.major ? " · 目标专业 " + p.major : ""} · ${timeLabel.value}`;
});

const capInfo = computed(() => (volLimit.value ? {
  volLimit: volLimit.value, adjust: adjust.value,
  filledCount: rows.value.length,
} : null));

// S8-D：按可及性排序的填报顺序（纯函数，随 rows 变动实时重算）
const fillOrder = computed(() => buildFillOrder(plan.value, rows.value));
// S4 验收点：保底安全网红灯数可见。
const breach = computed(() => {
  const s = breachStats(plan.value, rows.value);
  if (s.breach > 0) {
    return {
      cls: "danger",
      text: `保底失守 ${s.breach} 所`,
      desc: `${s.breach} 所「保底」院校的最低投档位次比你更靠前，按当前位次实际够不上。请补充更低层次的保底院校，或下调保底预期，避免滑档。`,
    };
  }
  if (s.covered > 0) {
    return {
      cls: "ok",
      text: `保底安全（${s.covered} 所已核验）`,
      desc: "所有带投档线的保底院校，你的位次均优于其最低投档位次。",
    };
  }
  return {
    cls: "muted",
    text: `保底未核验（${s.total} 所缺投档线）`,
    desc: "保底院校暂无院校级投档线，无法判定是否真能兜底；请以本省考试院/院校招生网公布的往年投档位次为准。",
  };
});
function rowBreach(r: any) {
  return breachStatus(plan.value && plan.value.user_rank, r);
}

function loadPlanFromStorage() {
  const p = uni.getStorageSync(PLAN_KEY);
  if (!p) return;
  plan.value = p;
  if (p.adjust) adjust.value = { 冲: true, 稳: true, 保: true, ...p.adjust };
  // 回填上次手填的拟报专业，避免离开页面后全部丢失
  rows.value = applyMajors(flattenPlan(p), p.majors);
  // S10-B：拉取本省志愿个数上限（缺数据不阻断志愿表使用）
  if (p.province) {
    api.volunteerLimit(p.province)
      .then((r) => { volLimit.value = r; })
      .catch(() => { /* 上限数据缺失时静默降级，仅不显示上限卡片 */ });
  }
}

onLoad(loadPlanFromStorage);
// tab 页：从「我能上哪 / 院校池」switchTab 过来时草稿可能已更新，重新载入
onShow(loadPlanFromStorage);

// 拟报专业改动即写入本机草稿（仅本地存储，不上传）
watch(rows, () => {
  if (!plan.value) return;
  try {
    uni.setStorageSync(PLAN_KEY, { ...plan.value, majors: collectMajors(rows.value) });
  } catch (e: any) {
    // 存储失败（配额/隐私模式）不应打断填写
  }
}, { deep: true });

function levelClass(level: any) {
  if (level === "冲") return "reach";
  if (level === "稳") return "match";
  return "safe";
}

function isNoRow(g: any) {
  return g.rows.length === 0;
}

// S10-B：各组「服从专业调剂」开关（仅院校专业组模式有意义）。
function toggleAdjust(level: any) {
  adjust.value = { ...adjust.value, [level]: !adjust.value[level] };
  if (plan.value) {
    plan.value.adjust = adjust.value;
    try {
      uni.setStorageSync(PLAN_KEY, { ...plan.value, majors: collectMajors(rows.value) });
    } catch (e: any) { /* 存储失败不阻断 */ }
  }
}

// S10-B：组内专业排序——在同档（冲/稳/保）内上下移动某行，调整填报顺序显示与导出顺序。
function move(key: any, dir: any) {
  const p = plan.value;
  if (!p || !Array.isArray(p.tiers)) return;
  for (const t of p.tiers) {
    const schools = t.schools || [];
    const idx = schools.findIndex((s: any) => (t.tier + "-" + s.name) === key);
    if (idx >= 0) {
      const j = dir === "up" ? idx - 1 : idx + 1;
      if (j < 0 || j >= schools.length) return;
      const arr = schools.slice();
      const tmp = arr[idx]; arr[idx] = arr[j]; arr[j] = tmp;
      t.schools = arr;
      break;
    }
  }
  rows.value = applyMajors(flattenPlan(p), p.majors);
}

function buildText() {
  return buildPlanText(plan.value, groups.value, timeLabel.value, capInfo.value);
}

function copy() {
  const text = buildText();
  uni.setClipboardData({
    data: text,
    success: () => toast.show("已复制志愿表文本"),
  });
}

function toggleFillOrder() {
  showFillOrder.value = !showFillOrder.value;
}

function copyFillOrder() {
  if (!fillOrder.value.total) {
    toast.show("志愿表为空，暂无顺序建议");
    return;
  }
  uni.setClipboardData({
    data: buildFillOrderText(plan.value, fillOrder.value, timeLabel.value, capInfo.value),
    success: () => toast.show("已复制填报顺序清单"),
  });
}

function goRecommend() {
  uni.switchTab({ url: "/pages/recommend/recommend" });
}
function goCompass() {
  uni.navigateTo({ url: "/subpackages/compass/compass" });
}

// P2：打开本省考试院志愿规定原文（志愿个数官方核验入口）
function openVolLimitSource() {
  const u = String(volLimit.value?.source_url || "");
  if (!u) return;
  // #ifdef H5
  window.open(u, "_blank");
  // #endif
  // #ifndef H5
  uni.navigateTo({ url: "/subpackages/webview/webview?src=" + encodeURIComponent(u) });
  // #endif
}

// S5-C 保底失守一键补位：拉取更低层次、用户位次可稳够的兜底院校并入「保」档。
async function patchSafe() {
  if (patching.value || !plan.value) return;
  patching.value = true;
  try {
    const rec = await api.recommendSchools({
      province: plan.value.province, subject: plan.value.subject,
      user_rank: plan.value.user_rank, limit: 50,
    });
    const picks = selectBackstops(rec, plan.value.user_rank, 6);
    if (!picks.length) {
      toast.show("暂无可补位的更低层次兜底院校（可能该省缺院校投档线）");
      return;
    }
    const d = diffSafePatch(plan.value, picks);
    if (!d.added.length) {
      toast.show("候选兜底院校都已在志愿表里，无需重复补位");
      return;
    }
    const next = d.next;
    plan.value = next;
    patchDiff.value = d;
    rows.value = applyMajors(flattenPlan(next), next.majors || collectMajors(rows.value));
    uni.setStorageSync(PLAN_KEY, next);
    toast.show(d.text);
  } catch (e: any) {
    toast.show("没连上服务，重试一次");
  } finally {
    patching.value = false;
  }
}

function print() {
  // #ifdef H5
  window.print();
  // #endif
  // #ifndef H5
  toast.show("请在 H5 端使用打印导出");
  // #endif
}

// S11：小程序端把志愿表绘制成长图，保存到相册（首发平台也能导出）。
// 内容按「标题 + 条件 + 各档院校/拟报专业」逐行绘制；超过画布高度时提示分批。
// #ifndef H5
function exportImage() {
  if (!plan.value || !rows.value.length) {
    toast.show("志愿表为空，暂无可导出的内容");
    return;
  }
  const ctx = uni.createCanvasContext("plan-export-canvas");
  const W = 750;                       // 逻辑宽度（rpx 对齐）
  const PAD = 32, LINE = 52;
  const headerLines = 4;
  const maxLines = 60;                 // 单页最多行数，超出提示分批
  const total = rows.value.length;
  if (total > maxLines - headerLines) {
    toast.show(`志愿表共 ${total} 所，超出单图上限（${maxLines - headerLines} 所），请精简后再导出`);
    return;
  }
  const H = PAD * 2 + LINE * (headerLines + total) + 40;
  // 背景
  ctx.setFillStyle("#FFFFFF");
  ctx.fillRect(0, 0, W, H);
  // 标题
  ctx.setFillStyle("#94070A");
  ctx.setFontSize(34);
  ctx.fillText("志愿表草稿", PAD, PAD + 30);
  // 条件
  ctx.setFillStyle("#333333");
  ctx.setFontSize(22);
  const meta = `${plan.value.province} · ${plan.value.subject} · 位次 ${plan.value.user_rank} · ${timeLabel.value}`;
  ctx.fillText(meta, PAD, PAD + 30 + LINE);
  ctx.setFillStyle("#8C726E");
  ctx.setFontSize(19);
  ctx.fillText("本表仅为学习参考，正式填报以各省考试院为准。", PAD, PAD + 30 + LINE * 2);
  // 分隔线
  ctx.beginPath();
  ctx.moveTo(PAD, PAD + 30 + LINE * 3 - 10);
  ctx.lineTo(W - PAD, PAD + 30 + LINE * 3 - 10);
  ctx.setStrokeStyle("#DDDDDD");
  ctx.stroke();
  // 各档行
  let idx = 0;
  groups.value.forEach((g: any) => {
    (g.rows || []).forEach((r: any) => {
      const y = PAD + 30 + LINE * (headerLines + idx);
      ctx.setFillStyle("#94070A");
      ctx.setFontSize(22);
      ctx.fillText(`${idx + 1}. [${g.level}] ${r.name}`, PAD, y);
      ctx.setFillStyle("#4A3D3E");
      ctx.setFontSize(19);
      const detail = `${r.tier || ""} · ${r.province || ""}${r.line ? ` · 去年${r.line}分/位次${r.line_rank}` : ""} · 拟报：${r.major || "—"}`;
      ctx.fillText(detail.slice(0, 44), PAD + 8, y + 26);
      idx++;
    });
  });
  ctx.draw(false, () => {
    uni.canvasToTempFilePath({
      canvasId: "plan-export-canvas",
      success: (res: any) => {
        uni.saveImageToPhotosAlbum({
          filePath: res.tempFilePath,
          success: () => toast.show("志愿表图片已保存到相册"),
          fail: () => {
            // 相册权限被拒时引导到设置页
            uni.showModal({
              title: "需要相册权限",
              content: "请在设置中允许保存到相册后重试",
              success: (m) => { if (m.confirm) uni.openSetting({}); },
            });
          },
        });
      },
      fail: () => toast.show("图片生成失败，请重试"),
    });
  });
}
// #endif
</script>

<style scoped>
.page { padding: 24rpx 24rpx 80rpx; min-height: 100vh; background: var(--xf-bg); }

.print-head { display: none; }

.section { margin-bottom: 22rpx; }
.actions { display: flex; flex-direction: column; gap: 14rpx; margin-top: 16rpx; }

/* 空状态 */
.empty-wrap { margin-top: 12rpx; }
.empty-card { padding-bottom: 12rpx; }

/* 条件卡 */
.meta-card { padding: 18rpx 22rpx; }
.meta-row { display: flex; align-items: center; gap: 12rpx; min-height: 44rpx; }
.meta-line { flex: 1; font-size: 24rpx; color: var(--xf-text-2); line-height: 1.6; }
.meta-time { font-size: 20rpx; color: var(--xf-text-4); }

/* 志愿上限 */
.cap-card { padding: 22rpx; }
.cap--over { border-color: var(--xf-danger); }
.cap-head { display: flex; align-items: center; gap: 16rpx; }
.cap-num-wrap { display: flex; align-items: baseline; gap: 4rpx; }
.cap-num { font-size: 52rpx; font-weight: 700; line-height: 1; font-variant-numeric: tabular-nums; }
.cap-num.ok { color: var(--xf-safe); }
.cap-num.low { color: var(--xf-reach); }
.cap-num.over { color: var(--xf-danger-text); }
.cap-num.empty { color: var(--xf-text-3); }
.cap-den { font-size: 24rpx; color: var(--xf-text-4); }
.cap-head-body { flex: 1; min-width: 0; }
.cap-title { display: block; font-size: 25rpx; font-weight: 600; color: var(--xf-text); }
.cap-sub { display: block; margin-top: 2rpx; font-size: 20rpx; color: var(--xf-text-4); }

/* 分段进度条：每 5% 一格，比纯色条更容易估出比例 */
.cap-bar {
  height: 16rpx; margin: 18rpx 0 12rpx; border-radius: 0; overflow: hidden;
  background: repeating-linear-gradient(90deg, var(--xf-surface-3) 0 5%, var(--xf-bg) 5% 5.6%);
}
.cap-fill { height: 100%; border-radius: 0; transition: width 260ms var(--xf-ease); }
.cap-fill.ok { background: linear-gradient(90deg, #4A7A8C, var(--xf-safe)); }
.cap-fill.low { background: linear-gradient(90deg, #A20000, var(--xf-reach)); }
.cap-fill.over { background: linear-gradient(90deg, #94070A, var(--xf-danger)); }
.cap-fill.empty { background: transparent; }

.cap-levels { display: flex; align-items: center; gap: 12rpx; flex-wrap: wrap; }
.cap-lvl { font-size: 20rpx; padding: 3rpx 12rpx; border-radius: 0; background: var(--xf-fill); }
.cap-lvl.reach { color: var(--xf-reach); }
.cap-lvl.match { color: var(--xf-match); }
.cap-lvl.safe { color: var(--xf-safe); }
.cap-suggest { font-size: 20rpx; color: var(--xf-text-4); }
.cap-note { display: block; margin-top: 10rpx; font-size: 19rpx; color: var(--xf-text-4); line-height: 1.6; }
.cap-source { display: inline-flex; align-items: center; margin-top: 12rpx; }
.cap-source-t { font-size: 20rpx; color: var(--xf-official); }

/* 保底安全网 */
.safe-net { padding: 20rpx; }
.safe-net.danger { border-color: var(--xf-danger); background: var(--xf-danger-soft); }
.safe-net.ok { border-color: var(--xf-safe); background: var(--xf-safe-soft); }
.safe-head { display: flex; align-items: center; gap: 14rpx; }
.safe-head-body { flex: 1; min-width: 0; }
.safe-title { display: block; font-size: 24rpx; color: var(--xf-text-3); }
.safe-count { display: block; margin-top: 2rpx; font-size: 28rpx; font-weight: 700; }
.safe-count.danger { color: var(--xf-danger-text); }
.safe-count.ok { color: var(--xf-safe); }
.safe-count.muted { color: var(--xf-text-3); }
.safe-desc { display: block; margin-top: 12rpx; font-size: 21rpx; color: var(--xf-text-3); line-height: 1.7; }

.patch-diff { margin-top: 16rpx; padding: 16rpx; border-radius: var(--xf-r-sm); background: var(--xf-safe-soft); border: 1rpx solid var(--xf-safe); }
.patch-title { display: block; font-size: 23rpx; font-weight: 600; color: var(--xf-text-2); margin-bottom: 6rpx; }
.patch-line { display: block; font-size: 21rpx; color: var(--xf-text-3); line-height: 1.7; }
.patch-good { color: var(--xf-safe); }
.patch-line.warn { color: var(--xf-danger-text); }
.patch-line.muted { color: var(--xf-text-4); }

/* 档位分组 */
.grp { margin-bottom: 22rpx; }
.grp-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 8rpx; }
.grp-head-left { display: flex; align-items: center; gap: 10rpx; }
.grp-title { font-size: 27rpx; font-weight: 700; }
.grp-title.reach { color: var(--xf-reach); }
.grp-title.match { color: var(--xf-match); }
.grp-title.safe { color: var(--xf-safe); }
.grp-count { font-size: 20rpx; color: var(--xf-text-4); background: var(--xf-fill); border-radius: 0; padding: 1rpx 10rpx; }
.grp-sub { font-size: 19rpx; color: var(--xf-text-4); }
.grp-empty { display: block; font-size: 21rpx; color: var(--xf-text-4); padding: 12rpx 0; line-height: 1.6; }

/* 行 */
.row { display: flex; align-items: center; gap: 10rpx; padding: 16rpx 0; border-bottom: 1rpx solid var(--xf-line-soft); }
.row-idx { width: 40rpx; font-size: 21rpx; color: var(--xf-text-4); font-variant-numeric: tabular-nums; }
.row-info { flex: 1; min-width: 0; }
.row-name-line { display: flex; align-items: center; gap: 8rpx; }
.row-name { font-size: 25rpx; color: var(--xf-text); font-weight: 600; }
.row-meta { display: block; font-size: 20rpx; color: var(--xf-text-4); margin-top: 3rpx; }
.row-breach { font-size: 18rpx; color: #fff; background: var(--xf-danger); border-radius: 0; padding: 1rpx 7rpx; }
.row-breach-tip { display: block; font-size: 19rpx; color: var(--xf-danger-text); margin-top: 4rpx; line-height: 1.5; }
.row-right { display: flex; align-items: center; gap: 8rpx; }
.row-major { width: 210rpx; font-size: 22rpx; color: var(--xf-text-2); border: 1rpx solid var(--xf-line); border-radius: var(--xf-r-sm); padding: 8rpx 12rpx; min-height: 56rpx; }
.row-actions { display: flex; flex-direction: column; gap: 2rpx; }
.row-move { width: 56rpx; height: 44rpx; display: flex; align-items: center; justify-content: center; border-radius: 0; }
.row-move:active { background: var(--xf-gold-soft); }

/* 服从调剂开关 */
.grp-adjust { display: flex; align-items: center; gap: 10rpx; min-height: 64rpx; padding-left: 12rpx; }
.adj-label { font-size: 20rpx; color: var(--xf-text-3); }
.adj-switch { min-width: 56rpx; height: 38rpx; padding: 0 6rpx; border-radius: 0; display: flex; align-items: center; justify-content: center; font-size: 18rpx; }
.adj-switch.on { background: var(--xf-safe-soft); color: var(--xf-safe); border: 1rpx solid var(--xf-safe); }
.adj-switch.off { background: var(--xf-danger-soft); color: var(--xf-danger-text); border: 1rpx solid var(--xf-danger); }

.fill-stat { display: block; font-size: 21rpx; color: var(--xf-text-4); margin-bottom: 12rpx; }

/* 填报顺序 */
.fill-order { margin-top: 18rpx; padding: 18rpx; border-radius: var(--xf-r-sm); background: var(--xf-surface); border: 1rpx solid var(--xf-line); }
.fo-title { display: block; font-size: 24rpx; font-weight: 600; color: var(--xf-text-2); }
.fo-ref { display: flex; align-items: center; gap: 10rpx; margin: 8rpx 0; }
.fo-ref-tag { font-size: 19rpx; color: var(--xf-real); background: var(--xf-match-soft); border-radius: 0; padding: 2rpx 10rpx; }
.fo-ref-text { font-size: 20rpx; color: var(--xf-text-3); }
.fo-basis { display: block; font-size: 20rpx; color: var(--xf-text-4); line-height: 1.6; margin: 6rpx 0 10rpx; }
.fo-row { display: flex; align-items: flex-start; padding: 7rpx 0; }
.fo-row-warn { background: var(--xf-reach-soft); border-radius: 0; }
.fo-seq { width: 44rpx; font-size: 21rpx; color: var(--xf-text-4); font-variant-numeric: tabular-nums; }
.fo-main { flex: 1; }
.fo-name { display: block; font-size: 22rpx; color: var(--xf-text-2); }
.fo-meta { display: block; font-size: 19rpx; color: var(--xf-text-4); margin-top: 2rpx; }
.fo-warn { display: inline-block; font-size: 18rpx; color: var(--xf-reach); background: var(--xf-reach-soft); border-radius: 0; padding: 1rpx 8rpx; margin-top: 4rpx; }
.fo-note { display: block; font-size: 19rpx; color: var(--xf-text-4); line-height: 1.6; margin-top: 8rpx; }
.fo-note.warn { color: var(--xf-reach); }

.disclaimer { display: flex; align-items: flex-start; gap: 10rpx; margin-top: 22rpx; }
.disclaimer-t { flex: 1; font-size: 20rpx; color: var(--xf-text-4); line-height: 1.7; }

/* ---------------- 打印：A4 浅色版式 ---------------- */
@media print {
  .no-print { display: none !important; }
  .page { padding: 0; background: #ffffff; }
  .print-head { display: block; margin-bottom: 18rpx; padding-bottom: 10rpx; border-bottom: 2px solid #111; }
  .print-title { display: block; font-size: 20pt; font-weight: 700; color: #111; }
  .print-meta { display: block; margin-top: 4rpx; font-size: 9pt; color: #444; }

  .xf-card, .cap-card, .safe-net, .fill-order {
    background: #fff !important; border: 1px solid #bbb !important;
    border-radius: 0 !important; box-shadow: none !important;
    break-inside: avoid; page-break-inside: avoid;
  }
  .meta-line, .cap-title, .cap-num, .safe-count, .grp-title,
  .row-name, .fo-title, .fo-name { color: #111 !important; }
  .meta-time, .cap-sub, .cap-note, .cap-suggest, .safe-desc, .row-meta,
  .row-idx, .fo-meta, .fo-basis, .fo-note, .disclaimer-t, .grp-count { color: #555 !important; }
  .row { border-bottom: 1px solid #ddd; break-inside: avoid; page-break-inside: avoid; }
  .row-major { border: none !important; border-bottom: 1px solid #999 !important; border-radius: 0 !important; width: 150px; }
  .grp { break-inside: avoid-page; }
  .cap-bar { height: 6px; }
  @page { size: A4; margin: 14mm 12mm; }
}
/* S11：离屏导出画布，移到屏幕外避免影响布局 */
.export-canvas { position: fixed; left: -9999rpx; top: -9999rpx; width: 750rpx; height: 1rpx; }
</style>
