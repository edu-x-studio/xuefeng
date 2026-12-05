<script lang="ts">
// 应用启动：静默探测后端可用性（不弹窗、不打断），结果存端侧供各页判断是否提示「演示模式」。
import { api } from "@/utils/api";
import { initTheme } from "@/utils/theme";
import { STORAGE_KEYS } from "@/utils/storage";
export default {
  onLaunch() {
    // 在页面渲染前把主题变量铺到 <html>，避免明暗切换首帧闪烁
    initTheme();
    if (api.isDemo()) {
      try { uni.setStorageSync(STORAGE_KEYS.BACKEND_OK, false); } catch (e: any) {}
      return;
    }
    api.health()
      .then(() => { try { uni.setStorageSync(STORAGE_KEYS.BACKEND_OK, true); } catch (e: any) {} })
      .catch(() => { try { uni.setStorageSync(STORAGE_KEYS.BACKEND_OK, false); } catch (e: any) {} });
  },
};
</script>

<style>
/* wot-design-uni 图标字体自托管（base64 内嵌）。
   ⚠️ 必须在所有规则之前 @import：小程序 WXSS 不支持远程 @font-face，
   wot 自带的远程地址会让 wd-icon 的字形全部空白（放大镜/箭头/关闭按钮消失）。
   生成方式见 scripts/gen_wd_icons_font.py，升级 wot 后重跑。 */
@import "./styles/wd-icons-font.css";

/* ===========================================================================
   全局视觉层（P3-A）
   ---------------------------------------------------------------------------
   这里的样式是**全局**的（App.vue 的 style 不带 scoped），因此：
     · 只放令牌与可复用工具类（.xf-*），不放任何单页布局；
     · 单页仍用自己的 scoped style 做布局，视觉值一律取自这里的变量。
   变量定义在 page 上（H5 会映射到 uni-page-body，小程序同样支持自定义属性），
   子节点全部继承，所以页面里写 var(--xf-gold) 即可，不必再硬编码色值。
   =========================================================================== */
/* 变量挂 :root（H5 编译成 <html>，小程序即页面根节点）。
   运行时主题切换会把 --xf-* 写到 <html>/config-provider 根，覆盖这里的默认值，
   所以这里只留默认主题「未名·昼」(light) 作为首屏与无 JS 时的兜底。
   配色 1:1 照搬北京大学官网：北大红 #94070a / 藏蓝 #0c265a / 浅灰底 #f5f5f5 / 白卡片。 */
:root {
  /* 面 */
  --xf-bg: #F5F5F5;
  --xf-surface: #FFFFFF;
  --xf-surface-2: #FAFAFA;
  --xf-surface-3: #F0F0F0;
  --xf-line: #DDDDDD;
  --xf-line-soft: #EAEAEA;
  /* soft 背景（语义色低透明，浅色） */
  --xf-reach-soft: #FBEDEF;
  --xf-match-soft: #EAEFF6;
  --xf-safe-soft: #E9F1F4;
  --xf-danger-soft: #FBEDEF;
  --xf-gold-soft: #FBEDEF;
  --xf-fill-2: #FAFAFA;
  --xf-fill-3: #F0F0F0;
  /* 字（4 级，官网深灰褐阶） */
  --xf-text: #333333;
  --xf-text-2: #4A3D3E;
  --xf-text-3: #746562;
  --xf-text-4: #8C726E;
  /* 五角色语义 */
  --xf-accent: #94070A;
  --xf-assist: #0C265A;
  --xf-cinnabar: #CA0D0D;
  /* 品牌与语义（兼容别名，官网色板） */
  --xf-gold: #94070A;
  --xf-gold-dim: #A20000;
  --xf-reach: #94070A;
  --xf-match: #0C265A;
  --xf-safe: #4A7A8C;
  --xf-danger: #A20000;
  --xf-danger-text: #A20000;
  /* 数据可信度 */
  --xf-official: #0C265A;
  --xf-real: #5B75A3;
  --xf-est: #746562;
  --xf-demo: #8C726E;
  /* 主题相关（随主题切换覆盖） */
  --xf-fill: rgba(51, 51, 51, 0.04);
  --xf-shimmer-1: #F0F0F0;
  --xf-shimmer-2: #FAFAFA;
  /* 北大官网设计语言：卡片底部 4px 红边 + 轻量阴影 rgba(0,0,0,.1) */
  --xf-card-edge: #94070A;
  --xf-shadow: 0 8rpx 30rpx rgba(0,0,0,0.10);
  /* 圆角 / 动效：官网 border-radius:0，圆角归零（pill 保留给头像/圆点） */
  --xf-r-sm: 0rpx;
  --xf-r-md: 0rpx;
  --xf-r-lg: 0rpx;
  --xf-r-pill: 999rpx;
  --xf-ease: cubic-bezier(0.22, 0.61, 0.36, 1);
}

/* #ifdef MP */
/* 小程序端根节点兜底（2026-10-23）
   WXSS 对 `:root` 的支持不如 H5 稳定；一旦 `:root` 未命中，
   下面 `page{background:var(--xf-bg);color:var(--xf-text)}` 会整体解析失败，
   于是根节点回落成「白底 + 黑字」——暗色内容里出现黑字、回弹时露白边。
   内容区的 --xf-* 由各页 wd-config-provider 的 custom-style 注入（见下），
   这里只兜 page 这一层的底色与继承文字色。 */
page {
  background: #F5F5F5;
  color: #333333;
}
/* #endif */

page {
  background: var(--xf-bg);
  color: var(--xf-text);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC",
    "Microsoft YaHei", sans-serif;
  -webkit-font-smoothing: antialiased;
}

view, text, input, textarea, picker, scroll-view {
  box-sizing: border-box;
}

/* ---- 版心与标题 ---- */
.xf-page { padding: 28rpx 28rpx 80rpx; min-height: 100vh; background: var(--xf-bg); }
.xf-hero { padding: 20rpx 4rpx 24rpx; display: flex; align-items: flex-start; gap: 18rpx; }
.xf-hero-body { flex: 1; min-width: 0; }
.xf-h1 { display: block; font-size: 44rpx; font-weight: 700; color: var(--xf-text); letter-spacing: 1rpx; line-height: 1.35; }
.xf-h2 { display: block; font-size: 34rpx; font-weight: 700; color: var(--xf-text); line-height: 1.4; }
.xf-h3 { display: block; font-size: 28rpx; font-weight: 600; color: var(--xf-text); line-height: 1.4; }
.xf-sub { display: block; margin-top: 10rpx; font-size: 24rpx; color: var(--xf-text-3); line-height: 1.65; }
.xf-tiny { display: block; font-size: 22rpx; color: var(--xf-text-3); line-height: 1.7; }
.xf-micro { display: block; font-size: 20rpx; color: var(--xf-text-4); line-height: 1.7; }

/* ---- 卡片 ---- */
.xf-card {
  background: var(--xf-surface);
  border: 1rpx solid var(--xf-line);
  border-radius: var(--xf-r-md);
  padding: 22rpx;
  box-shadow: var(--xf-shadow); /* 官网 box-shadow 0 0 10px rgba(0,0,0,.1) */
}
.xf-card + .xf-card { margin-top: 18rpx; }
/* 北大官网重点卡片：底部 4px 红边（官网 .home5/.home8 的 border-bottom:4px solid #94070a） */
.xf-card--edge { border-bottom: 8rpx solid var(--xf-card-edge); }
/* 左侧语义色条：冲/稳/保/危险一眼可分，不靠读文字 */
.xf-strip { border-left: 6rpx solid var(--xf-line); border-radius: 0 var(--xf-r-md) var(--xf-r-md) 0; }
.xf-strip--reach { border-left-color: var(--xf-reach); }
.xf-strip--match { border-left-color: var(--xf-match); }
.xf-strip--safe { border-left-color: var(--xf-safe); }
.xf-strip--danger { border-left-color: var(--xf-danger); }
.xf-strip--gold { border-left-color: var(--xf-gold); }

/* ---- 芯片/徽章 ---- */
.xf-chip {
  display: inline-flex; align-items: center; gap: 8rpx;
  padding: 5rpx 14rpx; border-radius: var(--xf-r-pill);
  font-size: 21rpx; line-height: 1.3;
  border: 1rpx solid var(--xf-line);
  color: var(--xf-text-3); background: var(--xf-fill);
}
.xf-chip--official { color: var(--xf-official); border-color: var(--xf-safe); background: var(--xf-safe-soft); }
.xf-chip--real { color: var(--xf-real); border-color: var(--xf-match); background: var(--xf-match-soft); }
.xf-chip--est { color: var(--xf-est); border-color: var(--xf-text-4); background: var(--xf-fill-2); }
.xf-chip--demo { color: var(--xf-demo); border-color: var(--xf-reach); background: var(--xf-reach-soft); }
.xf-chip--reach { color: var(--xf-reach); border-color: var(--xf-reach); }
.xf-chip--match { color: var(--xf-match); border-color: var(--xf-match); }
.xf-chip--safe { color: var(--xf-safe); border-color: var(--xf-safe); }

/* ---- 动作行（替代一屏三四个等权按钮：主次分明，且能带图标）---- */
.xf-action {
  display: flex; align-items: center; gap: 18rpx;
  padding: 22rpx 20rpx; min-height: 96rpx;
  background: var(--xf-surface); border: 1rpx solid var(--xf-line);
  border-radius: var(--xf-r-md);
  transition: transform var(--xf-ease) 140ms, border-color var(--xf-ease) 140ms;
}
.xf-action:active { transform: scale(0.985); border-color: var(--xf-gold-dim); }
.xf-action--primary { background: var(--xf-reach-soft); border-color: var(--xf-gold); border-left: 8rpx solid var(--xf-card-edge); }
.xf-action--primary .xf-action-title { color: var(--xf-gold); }
.xf-action-label { flex: 1; min-width: 0; }
.xf-action-title { display: block; font-size: 27rpx; font-weight: 600; color: var(--xf-text); }
.xf-action-desc { display: block; margin-top: 4rpx; font-size: 21rpx; color: var(--xf-text-3); line-height: 1.5; }
/* 图标底座：让线条图标有落点，不飘在文字旁 */
.xf-tile {
  flex: 0 0 auto; width: 64rpx; height: 64rpx; border-radius: 0;
  display: flex; align-items: center; justify-content: center;
  background: var(--xf-fill); border: 1rpx solid var(--xf-line);
}
.xf-tile--gold { background: var(--xf-gold-soft); border-color: var(--xf-gold); }
.xf-tile--reach { background: var(--xf-reach-soft); border-color: var(--xf-reach); }
.xf-tile--match { background: var(--xf-match-soft); border-color: var(--xf-match); }
.xf-tile--safe { background: var(--xf-safe-soft); border-color: var(--xf-safe); }
.xf-tile--danger { background: var(--xf-danger-soft); border-color: var(--xf-danger); }

/* ---- 空状态：永远给「下一步做什么」，而不是一句「暂无数据」---- */
.xf-empty { padding: 56rpx 24rpx; text-align: center; }
.xf-empty-title { display: block; font-size: 27rpx; font-weight: 600; color: var(--xf-text-2); }
.xf-empty-desc { display: block; margin-top: 10rpx; font-size: 22rpx; color: var(--xf-text-3); line-height: 1.7; }

/* ---- 骨架屏：替代白屏 loading ---- */
.xf-skel {
  background: linear-gradient(100deg, var(--xf-shimmer-1) 20%, var(--xf-shimmer-2) 38%, var(--xf-shimmer-1) 56%);
  background-size: 260% 100%;
  border-radius: 0;
  animation: xf-shimmer 1.25s ease-in-out infinite;
}
.xf-skel-line { height: 24rpx; margin-bottom: 14rpx; }
.xf-skel-line--w70 { width: 70%; }
.xf-skel-line--w40 { width: 40%; }
@keyframes xf-shimmer {
  0% { background-position: 130% 0; }
  100% { background-position: -30% 0; }
}

/* ---- 入场动效：只做轻微上浮，不做花哨位移 ---- */
.xf-fade { animation: xf-rise 260ms var(--xf-ease) both; }
@keyframes xf-rise {
  from { opacity: 0; transform: translateY(10rpx); }
  to { opacity: 1; transform: translateY(0); }
}

.xf-divider { height: 1rpx; background: var(--xf-line-soft); margin: 20rpx 0; }

/* 尊重系统「减弱动态效果」：动效全部退化为静态 */
@media (prefers-reduced-motion: reduce) {
  .xf-fade, .xf-skel { animation: none; }
  .xf-action { transition: none; }
}
</style>
