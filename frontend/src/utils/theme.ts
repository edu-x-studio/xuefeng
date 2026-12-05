// 设计令牌与主题系统（P4）
// ---------------------------------------------------------------------------
// 一处定义，全站引用。本文件既是「设计令牌源」，也是「主题注册表」：
//   · THEMES         —— 全部可选主题（金榜·昼 / 青灯·夜），每套含
//                       vars(--xf-*) + 语义色 + wot themeVars 覆盖。
//                       配色取自「新中式五角色」体系（背景/主色/辅助/强调/文字），
//                       色值出处见 docs：in5.cn 新中式原型 + 传统色名，浅色对比度 12.86:1。
//   · themeState     —— 响应式当前主题（id / mode / style 字符串），供页面绑定。
//   · themeVars      —— 响应式 wot-design-uni 变量，随主题切换自动重渲染组件库。
//   · applyTheme / initTheme / setTheme —— 运行时切换与持久化。
//   · levelColor / credMeta —— 语义取色，跟随当前主题（不再写死深色值）。
//
// 页面里不要再用魔法值写 `#ffd24d`、`20rpx` 这类硬编码；改用 tokens 或
// App.vue 里注入的同名 CSS 变量（--xf-*），换肤只改这一个文件。

import { reactive } from "vue";

// ---- 主题注册表 ----
// 每套主题：
//   id / name / desc / mode(dark|light，喂给 wot) / swatch(选择器预览色)
//   vars   —— 全部 --xf-* 自定义属性（经 config-provider 的 :style 注入到页面根）
//   color  —— 语义色（冲稳保 / 危险 / 可信度 / 品牌），levelColor/credMeta 取这里
//   wot    —— 该主题下 wot-design-uni 的 themeVars 覆盖
export const THEMES = [
  {
    id: "dark",
    name: "青灯·夜",
    desc: "玄墨底 + 灰青泥金，寒窗夜读的沉静",
    mode: "dark",
    swatch: { bg: "#202827", surface: "#272F2E", accent: "#C65345" },
    vars: {
      // 五角色：背景(墨) / 主色(灰青) / 辅助(泥金) / 强调(提亮朱红) / 文字(暖白)
      "--xf-bg": "#202827",
      "--xf-surface": "#272F2E",
      "--xf-surface-2": "#2E3835",
      "--xf-surface-3": "#37423E",
      "--xf-line": "#3A4643",
      "--xf-line-soft": "#303A37",
      // soft：语义色的低透明背景（深色底上用更深的同色相块表达层级）
      "--xf-reach-soft": "#3A2E1E",
      "--xf-match-soft": "#243640",
      "--xf-safe-soft": "#223A2E",
      "--xf-danger-soft": "#3A2521",
      "--xf-gold-soft": "#37301F",
      "--xf-fill-2": "#272F2E",
      "--xf-fill-3": "#202827",
      "--xf-text": "#F1EDE2",
      "--xf-text-2": "#CDC7B7",
      "--xf-text-3": "#9FAE9B",
      "--xf-text-4": "#7A8882",
      // 新增别名令牌（五角色语义）
      "--xf-accent": "#6E8881", // 主色·灰青
      "--xf-assist": "#B79762", // 辅助·泥金
      "--xf-cinnabar": "#C65345", // 强调·提亮朱红（每页≤1处焦点）
      "--xf-danger": "#B06A55", // 危险·降饱和赭红（与朱印分离）
      "--xf-danger-text": "#D08C77",
      // 兼容别名：现有令牌映射到五角色
      "--xf-gold": "#B79762", // 泥金（原品牌金）
      "--xf-gold-dim": "#8F7449",
      "--xf-reach": "#B79762", // 冲→泥金
      "--xf-match": "#6E8881", // 稳→灰青
      "--xf-safe": "#8FAE92", // 保→浅灰绿（降饱和）
      "--xf-official": "#8FAE92", // 官方→浅灰绿
      "--xf-real": "#7E9FB0", // 真实→青蓝
      "--xf-est": "#9FAE9B", // 估算→沧浪灰绿
      "--xf-demo": "#B79762", // 演示→泥金
      "--xf-fill": "rgba(241,237,226,0.05)",
      "--xf-shimmer-1": "#27312F",
      "--xf-shimmer-2": "#303B38",
    },
  },
  {
    id: "light",
    name: "金榜·昼",
    desc: "暖纸底 + 鸦青缙云，金榜题名的笃定",
    mode: "light",
    swatch: { bg: "#F2EEE5", surface: "#FAF7EF", accent: "#B94A3D" },
    vars: {
      // 五角色：背景(缟·暖白纸) / 主色(鸦青) / 辅助(沧浪灰绿) / 强调(缙云朱) / 文字(玄灰)
      "--xf-bg": "#F2EEE5",
      "--xf-surface": "#FAF7EF",
      "--xf-surface-2": "#F0EBDD",
      "--xf-surface-3": "#E9E3D2",
      "--xf-line": "#D8D2C4",
      "--xf-line-soft": "#E6E0D0",
      // soft：语义色的低透明背景（浅色底上用极浅的同色相块表达层级）
      "--xf-reach-soft": "#F3E9D8",
      "--xf-match-soft": "#E4ECEA",
      "--xf-safe-soft": "#E4EBE0",
      "--xf-danger-soft": "#F2E2DB",
      "--xf-gold-soft": "#F1EAD9",
      "--xf-fill-2": "#F0EBDD",
      "--xf-fill-3": "#E9E3D2",
      "--xf-text": "#252826",
      "--xf-text-2": "#55584F",
      "--xf-text-3": "#5F6B5C", // 加深至 ≥4.5:1（原 #6E7A6B 仅 3.89:1）
      "--xf-text-4": "#7A8274", // 四级注文 ≥3:1
      // 新增别名令牌（五角色语义）
      "--xf-accent": "#334A4D", // 主色·鸦青
      "--xf-assist": "#9FAE9B", // 辅助·沧浪
      "--xf-cinnabar": "#B94A3D", // 强调·缙云朱（每页≤1处焦点）
      "--xf-danger": "#8C4A3A", // 危险·降饱和赭红（与朱印分离）
      "--xf-danger-text": "#8C4A3A",
      // 兼容别名：现有令牌映射到五角色
      "--xf-gold": "#9A7B4F", // 泥金（降饱和）
      "--xf-gold-dim": "#7A6039",
      "--xf-reach": "#A9752E", // 冲→赭金
      "--xf-match": "#334A4D", // 稳→鸦青
      "--xf-safe": "#5E7A5E", // 保→深灰绿
      "--xf-official": "#4E6B5A", // 官方→深黛绿
      "--xf-real": "#3E5F5B", // 真实→黛青
      "--xf-est": "#8A9185", // 估算→灰
      "--xf-demo": "#9A7B4F", // 演示→泥金
      "--xf-fill": "rgba(37,40,38,0.045)",
      "--xf-shimmer-1": "#EAE5D7",
      "--xf-shimmer-2": "#F4F0E6",
    },
  },
];

export const THEME_IDS = THEMES.map((t) => t.id);
// 推荐方案：新用户默认「金榜·昼」（light）。存量 teal 用户经 themeById 兜底到 THEMES[0]（dark）。
export const DEFAULT_THEME = "light";
const STORAGE_KEY = "zhiyuan_theme";

function themeById(id: string) {
  return THEMES.find((t) => t.id === id) || THEMES[0];
}

// wot-design-uni 组件库变量：随主题切换，保证 picker/button/switch/collapse 等
// 原生组件也跟着换肤。状态色各主题一致，文字/背景色按 mode 取。
const STATUS = {
  // 新中式：状态色收敛到五角色色相（灰绿/泥金/赭红/黛青），圆角归零（方直素）
  colorSuccess: "#8FAE92",
  colorWarning: "#B79762",
  colorDanger: "#B94A3D",
  colorInfo: "#6E8881",
  colorPurple: "#7E7E92",
  colorYellow: "#B79762",
  colorBlue: "#6E8881",
  radiusBig: "0rpx",
  radiusNormal: "0rpx",
};

function buildWotVars(t: any) {
  const accent = t.vars["--xf-gold"];
  const base = { colorTheme: accent, ...STATUS };
  if (t.mode === "light") {
    return {
      ...base,
      colorTitle: t.vars["--xf-text"],
      colorContent: t.vars["--xf-text-2"],
      colorSecondary: t.vars["--xf-text-3"],
      colorAid: t.vars["--xf-text-4"],
      colorTip: t.vars["--xf-text-4"],
      colorBorder: t.vars["--xf-line"],
      colorBorderLight: t.vars["--xf-line-soft"],
      colorBg: t.vars["--xf-surface"],
      colorWhite: t.vars["--xf-surface"],
      colorBlack: "#000000",
      darkBackground: t.vars["--xf-surface"],
      darkBackground2: t.vars["--xf-surface-2"],
      darkBackground3: t.vars["--xf-surface-3"],
      darkBackground4: t.vars["--xf-bg"],
      darkBackground5: t.vars["--xf-surface"],
      darkBackground6: t.vars["--xf-surface-2"],
      darkBackground7: t.vars["--xf-surface"],
      darkColor: t.vars["--xf-text"],
      darkColor2: t.vars["--xf-text-2"],
      darkColor3: t.vars["--xf-text-3"],
      darkColorGray: t.vars["--xf-text-4"],
      darkBorderColor: t.vars["--xf-line"],
    };
  }
  // dark / teal：文字与背景取自本主题变量
  return {
    ...base,
    colorTitle: t.vars["--xf-text"],
    colorContent: t.vars["--xf-text-2"],
    colorSecondary: t.vars["--xf-text-3"],
    colorAid: t.vars["--xf-text-4"],
    colorTip: t.vars["--xf-text-4"],
    colorBorder: t.vars["--xf-line"],
    colorBorderLight: t.vars["--xf-line-soft"],
    colorBg: t.vars["--xf-bg"],
    colorWhite: "#ffffff",
    colorBlack: "#000000",
    darkBackground: t.vars["--xf-surface"],
    darkBackground2: t.vars["--xf-surface-2"],
    darkBackground3: t.vars["--xf-surface-3"],
    darkBackground4: t.vars["--xf-surface-3"],
    darkBackground5: t.vars["--xf-bg"],
    darkBackground6: t.vars["--xf-bg"],
    darkBackground7: t.vars["--xf-bg"],
    darkColor: t.vars["--xf-text"],
    darkColor2: t.vars["--xf-text-2"],
    darkColor3: t.vars["--xf-text-3"],
    darkColorGray: t.vars["--xf-text-4"],
    darkBorderColor: t.vars["--xf-line"],
  };
}

// 当前主题的状态（响应式，供页面模板绑定 $theme.mode / $theme.style）
export const themeState = reactive({ id: DEFAULT_THEME, mode: "light", style: "" });

// wot 组件库变量（响应式，config-provider 自动重渲染）
export const themeVars = reactive(buildWotVars(THEMES[0]));

let _active = DEFAULT_THEME;

function buildStyle(t: any) {
  return Object.entries(t.vars)
    .map(([k, v]) => `${k}:${v}`)
    .join(";");
}

export function applyTheme(id: string) {
  const t = themeById(id);
  _active = id;
  themeState.id = id;
  themeState.mode = t.mode;
  themeState.style = buildStyle(t);
  // 组件库变量：原地赋值，保持响应式引用，config-provider 自动重渲染
  Object.assign(themeVars, buildWotVars(t));
  // H5：同步到 <html>，覆盖页面最外层背景，避免切换瞬间闪白/闪黑
  // #ifdef H5
  try {
    const root = document.documentElement;
    Object.entries(t.vars).forEach(([k, v]) => root.style.setProperty(k, v as string));
    root.setAttribute("data-theme", id);
  } catch (e) {}
  // #endif
  // 持久化到端侧
  try {
    uni.setStorageSync(STORAGE_KEY, id);
  } catch (e) {}
}

export function initTheme() {
  let id = DEFAULT_THEME;
  try {
    id = uni.getStorageSync(STORAGE_KEY) || DEFAULT_THEME;
  } catch (e) {}
  applyTheme(themeById(id).id);
}

export function setTheme(id: string) {
  if (!THEME_IDS.includes(id)) return;
  applyTheme(id);
}

// ---- 语义令牌（保留，供个别脚本/测试引用）----
export const tokens = {
  // 静态兜底值对齐默认主题「金榜·昼」（light）；运行时取色走 levelColor/credMeta/themeVars
  color: {
    bg: "#F2EEE5",
    surface: "#FAF7EF",
    surface2: "#F0EBDD",
    surface3: "#E9E3D2",
    line: "#D8D2C4",
    lineSoft: "#E6E0D0",
    text: "#252826",
    text2: "#55584F",
    text3: "#6E7A6B",
    text4: "#939B8D",
    accent: "#334A4D",
    assist: "#9FAE9B",
    cinnabar: "#B94A3D",
    gold: "#9A7B4F",
    goldDim: "#7A6039",
    reach: "#A9752E",
    match: "#334A4D",
    safe: "#5E7A5E",
    danger: "#8C4A3A",
    dangerText: "#8C4A3A",
    official: "#4E6B5A",
    real: "#3E5F5B",
    est: "#8A9185",
    demo: "#9A7B4F",
  },
  font: {
    h1: "44rpx",
    h2: "34rpx",
    h3: "28rpx",
    body: "26rpx",
    sub: "24rpx",
    tiny: "22rpx",
    micro: "20rpx",
  },
  radius: { sm: "0rpx", md: "0rpx", lg: "0rpx", pill: "999rpx" }, // 新中式：方直素，圆角归零（pill 保留给头像/圆点等语义圆）
  space: { xs: "8rpx", sm: "12rpx", md: "18rpx", lg: "24rpx", xl: "36rpx" },
  motion: { fast: "140ms", base: "180ms" },
};

// 图标色跟随主题：app-icon 内部把 SVG data URI 里的旧硬编码色映射到当前令牌。
// （CSS 用 var(--xf-*) 即可跟随，无需此步；图标色因编码进 data URI 才需要运行时解析。）
const ICON_COLOR_MAP: Record<string, string> = {
  "#ffd24d": "--xf-gold", "#c9a53a": "--xf-gold-dim", "#e6e8ec": "--xf-text-2",
  "#c2c8d0": "--xf-text-2", "#8a909c": "--xf-text-2",
  "#8f96a2": "--xf-text-3", "#98a0ac": "--xf-text-3",
  "#6f7683": "--xf-text-4", "#7e8796": "--xf-text-4",
  "#5fd87f": "--xf-safe", "#f0ad4e": "--xf-reach", "#6db3f2": "--xf-match",
  "#e5484d": "--xf-danger", "#ff6b6b": "--xf-danger", "#ff8787": "--xf-danger-text",
};
export function resolveIconColor(color: string): string {
  const token = ICON_COLOR_MAP[(color || "").toLowerCase()];
  if (!token) return color;
  return themeById(_active).vars[token] || color;
}

// 档位 → 语义色（冲/稳/保 全站统一，跟随当前主题）
export function levelColor(level: string) {
  const c = themeById(_active).vars;
  if (level === "冲") return c["--xf-reach"];
  if (level === "稳") return c["--xf-match"];
  if (level === "保") return c["--xf-safe"];
  return c["--xf-text-3"];
}

// 档位 → 图标名（icons.js 语义别名）
export function levelIcon(level: string) {
  if (level === "冲") return "reach";
  if (level === "稳") return "match";
  if (level === "保") return "safe";
  return "unknown";
}

// 数据来源 → 可信度展示（徽章文案 + 色 + 图标），跟随当前主题
export function credMeta(dataSource: string) {
  const c = themeById(_active).vars;
  const ds = String(dataSource || "");
  if (ds === "demo") {
    return { label: "演示数据", cls: "demo", color: c["--xf-demo"], icon: "sparkle" };
  }
  if (ds === "official" || ds === "official_overlay" || ds === "official_table") {
    return { label: "官方数据", cls: "official", color: c["--xf-official"], icon: "check" };
  }
  if (ds === "real" || ds === "third_party_text") {
    return { label: "真实抓取", cls: "real", color: c["--xf-real"], icon: "info" };
  }
  return { label: "估算数据", cls: "est", color: c["--xf-est"], icon: "info" };
}

export default themeVars;
