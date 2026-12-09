// 设计令牌与主题系统（P4）
// ---------------------------------------------------------------------------
// 一处定义，全站引用。本文件既是「设计令牌源」，也是「主题注册表」：
//   · THEMES         —— 全部可选主题（未名·昼 / 博雅·夜），每套含
//                       vars(--xf-*) + 语义色 + wot themeVars 覆盖。
//                       配色 1:1 照搬北京大学官网（pku.edu.cn/Public/static/themes/css/global.css）：
//                       北大红 #94070a（CSS 中出现 100 次，主色）、官网藏蓝 #0c265a、
//                       官网浅蓝 #5b75a3、深灰褐文字阶 #333/#4a3d3e/#746562/#8c726e、
//                       白卡片 #fff + 浅灰底 #f5f5f5；透明度沿用官网 rgba(0,0,0,.1/.8)。
//                       暗色主题为北大红同色系派生（官网无暗色版，保留用户要的两种主题结构）。
//   · themeState     —— 响应式当前主题（id / mode / style 字符串），供页面绑定。
//   · themeVars      —— 响应式 wot-design-uni 变量，随主题切换自动重渲染组件库。
//   · applyTheme / initTheme / setTheme —— 运行时切换与持久化。
//   · levelColor / credMeta —— 语义取色，跟随当前主题（不再写死深色值）。
//
// 页面里不要再用魔法值写 `#ffd24d`、`20rpx` 这类硬编码；改用 tokens 或
// App.vue 里注入的同名 CSS 变量（--xf-*），换肤只改这一个文件。

import { reactive } from "vue";
import { STORAGE_KEYS } from "./storage";

// ---- 主题注册表 ----
// 每套主题：
//   id / name / desc / mode(dark|light，喂给 wot) / swatch(选择器预览色)
//   vars   —— 全部 --xf-* 自定义属性（经 config-provider 的 :style 注入到页面根）
//   color  —— 语义色（冲稳保 / 危险 / 可信度 / 品牌），levelColor/credMeta 取这里
//   wot    —— 该主题下 wot-design-uni 的 themeVars 覆盖
export const THEMES = [
  {
    id: "dark",
    name: "博雅·夜",
    desc: "北大红同色系暗底派生，博雅塔影的沉静（官网无暗色版）",
    mode: "dark",
    swatch: { bg: "#1E1A1A", surface: "#282222", accent: "#DC1A2A" },
    vars: {
      // 五角色：背景(深褐近黑) / 主色(提亮北大红) / 辅助(官网浅蓝) / 强调(亮红) / 文字(暖白)
      "--xf-bg": "#1E1A1A",
      "--xf-surface": "#282222",
      "--xf-surface-2": "#312828",
      "--xf-surface-3": "#3B3030",
      "--xf-line": "#463737",
      "--xf-line-soft": "#332828",
      // soft：语义色的低透明背景（深色底上用更深的同色相块表达层级）
      "--xf-reach-soft": "#3E1C20",
      "--xf-match-soft": "#1E2736",
      "--xf-safe-soft": "#1E2C36",
      "--xf-danger-soft": "#3E1C1C",
      "--xf-gold-soft": "#3E2A20",
      "--xf-fill-2": "#312828",
      "--xf-fill-3": "#282222",
      "--xf-text": "#F6F1EF",
      "--xf-text-2": "#D6C8C4",
      "--xf-text-3": "#B49E98",
      "--xf-text-4": "#9C888A", // 官网 #9c888a
      // 新增别名令牌（五角色语义）
      "--xf-accent": "#DC1A2A", // 主色·提亮北大红（暗底需提亮保对比）
      "--xf-assist": "#7E9FB0", // 辅助·官网浅蓝（提亮）
      "--xf-cinnabar": "#E02222", // 强调·亮红（每页≤1处焦点）
      "--xf-danger": "#D05252", // 危险·提亮赭红（与主红分离）
      "--xf-danger-text": "#E08C8C",
      // 兼容别名：现有令牌映射到五角色
      "--xf-gold": "#DC1A2A", // 北大红（原品牌金）
      "--xf-gold-dim": "#9E0C24",
      "--xf-reach": "#D01834", // 冲→提亮北大红
      "--xf-match": "#7E9FB0", // 稳→官网浅蓝
      "--xf-safe": "#8FB8C4", // 保→浅青蓝
      "--xf-official": "#8FB8C4", // 官方→浅青蓝
      "--xf-real": "#7E9FB0", // 真实→官网浅蓝
      "--xf-est": "#B49E98", // 估算→灰褐
      "--xf-demo": "#DC1A2A", // 演示→北大红
      "--xf-fill": "rgba(246,241,239,0.05)",
      "--xf-shimmer-1": "#2A2222",
      "--xf-shimmer-2": "#352B2B",
      // 北大官网设计语言（暗底派生）：卡片底部 4px 红边 + 阴影 rgba(0,0,0,.1)
      "--xf-card-edge": "#94070A",
      "--xf-shadow": "0 8rpx 30rpx rgba(0,0,0,0.35)",
    },
  },
  {
    id: "light",
    name: "未名·昼",
    desc: "白底 + 北大红 + 官网藏蓝，照搬北京大学官网的克制",
    mode: "light",
    swatch: { bg: "#F5F5F5", surface: "#FFFFFF", accent: "#94070A" },
    vars: {
      // 五角色：背景(官网浅灰#f5f5f5) / 主色(北大红#94070a) / 辅助(官网藏蓝#0c265a) / 强调(亮红#ca0d0d) / 文字(深灰褐)
      "--xf-bg": "#F5F5F5",
      "--xf-surface": "#FFFFFF",
      "--xf-surface-2": "#FAFAFA",
      "--xf-surface-3": "#F0F0F0",
      "--xf-line": "#DDDDDD",
      "--xf-line-soft": "#EAEAEA",
      // soft：语义色的低透明背景（浅色底上用极浅的同色相块表达层级）
      "--xf-reach-soft": "#FBEDEF", // 北大红极淡
      "--xf-match-soft": "#EAEFF6", // 藏蓝极淡
      "--xf-safe-soft": "#E9F1F4", // 浅蓝极淡
      "--xf-danger-soft": "#FBEDEF",
      "--xf-gold-soft": "#FBEDEF",
      "--xf-fill-2": "#FAFAFA",
      "--xf-fill-3": "#F0F0F0",
      "--xf-text": "#333333", // 官网正文 #333
      "--xf-text-2": "#4A3D3E", // 官网深褐 #4a3d3e
      "--xf-text-3": "#746562", // 官网次要褐 #746562，对比 ≥4.5:1
      "--xf-text-4": "#8C726E", // 官网浅褐 #8c726e
      // 新增别名令牌（五角色语义）
      "--xf-accent": "#94070A", // 主色·北大红（官网绝对主色）
      "--xf-assist": "#0C265A", // 辅助·官网藏蓝 rgba(12,38,90)
      "--xf-cinnabar": "#CA0D0D", // 强调·官网亮红（leader 条同色，每页≤1处焦点）
      "--xf-danger": "#A20000", // 危险·官网深红 #a20000
      "--xf-danger-text": "#A20000",
      // 兼容别名：现有令牌映射到官网色板
      "--xf-gold": "#94070A", // 北大红（原品牌金）
      "--xf-gold-dim": "#A20000", // 官网深红
      "--xf-reach": "#94070A", // 冲→北大红
      "--xf-match": "#0C265A", // 稳→官网藏蓝
      "--xf-safe": "#4A7A8C", // 保→官网蓝绿（降饱和）
      "--xf-official": "#0C265A", // 官方→官网藏蓝
      "--xf-real": "#5B75A3", // 真实→官网浅蓝 #5b75a3
      "--xf-est": "#746562", // 估算→官网灰褐
      "--xf-demo": "#8C726E", // 演示→官网浅褐
      "--xf-fill": "rgba(51,51,51,0.04)", // 官网 rgba(0,0,0,.1) 的轻质版
      "--xf-shimmer-1": "#F0F0F0",
      "--xf-shimmer-2": "#FAFAFA",
      // 北大官网设计语言：卡片底部 4px 红边（官网 .home5/.home8 的 border-bottom:4px solid #94070a）
      "--xf-card-edge": "#94070A",
      "--xf-shadow": "0 8rpx 30rpx rgba(0,0,0,0.10)", // 官网 box-shadow 0 0 10px rgba(0,0,0,.1)
    },
  },
];

export const THEME_IDS = THEMES.map((t) => t.id);
// 默认「未名·昼」（light，照搬北大官网）。存量 teal 用户经 themeById 兜底到 THEMES[0]（dark）。
export const DEFAULT_THEME = "light";
const STORAGE_KEY = STORAGE_KEYS.THEME;

function themeById(id: string): { id: string; name: string; desc: string; mode: string; swatch: any; vars: Record<string, string>; wot?: any } {
  return THEMES.find((t) => t.id === id) || THEMES[0];
}

// wot-design-uni 组件库变量：随主题切换，保证 picker/button/switch/collapse 等
// 原生组件也跟着换肤。状态色各主题一致，文字/背景色按 mode 取。
const STATUS = {
  // 北大官网：状态色取官网色板（北大红/藏蓝/浅蓝/灰褐），圆角归零（官网 border-radius:0）
  colorSuccess: "#4A7A8C", // 官网蓝绿
  colorWarning: "#A20000", // 官网深红
  colorDanger: "#94070A", // 北大红
  colorInfo: "#0C265A", // 官网藏蓝
  colorPurple: "#5B75A3", // 官网浅蓝
  colorYellow: "#8C726E", // 官网浅褐
  colorBlue: "#0C265A", // 官网藏蓝
  // wot 按钮圆角：正确键是 button{Small,Medium,Large}Radius（对应 --wot-button-*-radius），
  // 此前的 radiusBig/radiusNormal 并非 wot 合法键，未生效，导致主 CTA 仍是胶囊圆角。
  // 北大官网按钮方直，统一归零。
  buttonSmallRadius: "0rpx",
  buttonMediumRadius: "0rpx",
  buttonLargeRadius: "0rpx",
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
  // 静态兜底值对齐默认主题「未名·昼」（light，照搬北大官网）；运行时取色走 levelColor/credMeta/themeVars
  color: {
    bg: "#F5F5F5",
    surface: "#FFFFFF",
    surface2: "#FAFAFA",
    surface3: "#F0F0F0",
    line: "#DDDDDD",
    lineSoft: "#EAEAEA",
    text: "#333333",
    text2: "#4A3D3E",
    text3: "#746562",
    text4: "#8C726E",
    accent: "#94070A",
    assist: "#0C265A",
    cinnabar: "#CA0D0D",
    gold: "#94070A",
    goldDim: "#A20000",
    reach: "#94070A",
    match: "#0C265A",
    safe: "#4A7A8C",
    danger: "#A20000",
    dangerText: "#A20000",
    official: "#0C265A",
    real: "#5B75A3",
    est: "#746562",
    demo: "#8C726E",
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
  "#9aa0aa": "--xf-text-4", "#4b515b": "--xf-text-2", "#9aa3b2": "--xf-text-3",
  "#6b7280": "--xf-text-3",
  "#5fd87f": "--xf-safe", "#f0ad4e": "--xf-reach", "#6db3f2": "--xf-match",
  "#e5484d": "--xf-danger", "#ff6b6b": "--xf-danger", "#ff8787": "--xf-danger-text",
  // S4：补全此前未覆盖、写死后不跟随主题的残留色值
  "#d35224": "--xf-reach", "#a20000": "--xf-danger",
  "#4a7a8c": "--xf-safe", "#94070a": "--xf-gold",
  "#333": "--xf-text", "#333333": "--xf-text",
  "#555": "--xf-text-2", "#555555": "--xf-text-2",
  "#444": "--xf-text-2", "#444444": "--xf-text-2",
};

// S4：语义 token 名——页面改用 color="gold" 这样的语义名，彻底不再写裸 hex。
const ICON_TOKENS: Record<string, string> = {
  gold: "--xf-gold", goldDim: "--xf-gold-dim", reach: "--xf-reach",
  match: "--xf-match", safe: "--xf-safe", danger: "--xf-danger",
  dangerText: "--xf-danger-text", official: "--xf-official",
  muted: "--xf-text-3", subtle: "--xf-text-4", onSurface: "--xf-text",
};

export function resolveIconColor(color: string): string {
  const key = (color || "").toLowerCase();
  // 1) 语义 token 名优先（S4 新写法）
  const tokenName = ICON_TOKENS[color];
  if (tokenName) return themeById(_active).vars[tokenName] || color;
  // 2) 旧 hex 兼容映射（含 S4 补全的残留色）
  const token = ICON_COLOR_MAP[key];
  if (token) return themeById(_active).vars[token] || color;
  // 3) 中性色白名单：浅深主题均成立，无需映射
  if (["#fff", "#ffffff", "#111", "#111111"].includes(key)) return color;
  return color;
}

// 档位归一：后端 bands[].key 用英文 reach/match/safe，推荐/计划用中文 冲/稳/保。
// 两套都先归一再映射，否则结论页图标退化成 unknown、配色变灰（P1 修复）。
export function normalizeLevel(level: string): "冲" | "稳" | "保" | "" {
  if (level === "冲" || level === "reach") return "冲";
  if (level === "稳" || level === "match") return "稳";
  if (level === "保" || level === "safe") return "保";
  return "";
}

// 档位 → 语义色（冲/稳/保 全站统一，跟随当前主题）
export function levelColor(level: string) {
  const c = themeById(_active).vars;
  const k = normalizeLevel(level);
  if (k === "冲") return c["--xf-reach"];
  if (k === "稳") return c["--xf-match"];
  if (k === "保") return c["--xf-safe"];
  return c["--xf-text-3"];
}

// 档位 → 图标名（icons.js 语义别名）
export function levelIcon(level: string) {
  const k = normalizeLevel(level);
  if (k === "冲") return "reach";
  if (k === "稳") return "match";
  if (k === "保") return "safe";
  return "unknown";
}

// ---- 数据可信度四档口径（A1：一处定义，全站复用）----
// 档位固定为四档，verdict/recommend/DataSourceBadge 逐字对齐；
// 关键边界：真实抓取与官方必须分档，estimated_real 永远不进「官方」档。
export type CredGrade = "official" | "real" | "estimated" | "demo";
export const CRED_GRADES: Record<CredGrade, {
  label: string; desc: string; cls: string; colorVar: string; icon: string;
}> = {
  // 施工图四档：官方可溯源 / 真实抓取·公开整理 / 模型估算 / 演示数据
  official:  { label: "官方可溯源", desc: "考试院官方发布，可点开原始来源核验", cls: "official", colorVar: "--xf-official", icon: "check" },
  real:      { label: "真实抓取",   desc: "公开数据整理或经核实转录，非考试院官方发布", cls: "real", colorVar: "--xf-real", icon: "info" },
  estimated: { label: "模型估算",   desc: "基于参数/抓取样本估算，仅供定位参考", cls: "est", colorVar: "--xf-est", icon: "info" },
  demo:      { label: "演示数据",   desc: "离线样例，非真实数据", cls: "demo", colorVar: "--xf-demo", icon: "sparkle" },
};

// 后端 data_contract.SOURCE_TIERS 的前端镜像（P0 契约对齐，逐字一致）
export const SOURCE_TIERS = ["official", "official_transcribed", "derived", "estimated", "demo"] as const;

// data_source → 四档。estimated_real / school_line / 其余一律落「模型估算」档。
// official_transcribed：后端写库时已校验 source_url + sha256，此处可落官方档；
// 未校验的转录不应以该值入库（后端 can_be_official 守护）。
export function credGrade(dataSource: string): CredGrade {
  const ds = String(dataSource || "");
  if (ds === "demo" || ds === "sample") return "demo";
  if (ds === "official" || ds === "official_overlay" || ds === "official_table" ||
      ds === "static_official_moe" || ds === "moe_official" ||
      ds === "official_transcribed" || ds === "transcribed_official") return "official";
  if (ds === "real" || ds === "third_party_text") return "real";
  return "estimated";
}

// 数据来源 → 可信度展示（徽章文案 + 口径说明 + 色 + 图标），跟随当前主题。
// 保留 label/cls/color/icon 四个历史字段，新增 grade/desc；verdict/recommend 原样复用。
export function credMeta(dataSource: string) {
  const c = themeById(_active).vars;
  const grade = credGrade(dataSource);
  const g = CRED_GRADES[grade];
  return {
    label: g.label,
    desc: g.desc,
    grade,
    cls: g.cls,
    color: c[g.colorVar],
    icon: g.icon,
    ds: String(dataSource || ""),
  };
}

// 同步后档位标注（A1 / 纪律 6）：按 target 固定映射，与四档口径同源，
// 杜绝「同步 = 官方」的误读——同步只提升可用性，不提升权威等级。
export function syncGradeTip(target: string): string {
  if (target === "rank_table") return "已同步，来源见原始链接";
  if (target === "school_lines" || target === "admission") {
    return "已同步公开整理/估算数据，非考试院官方发布";
  }
  return "已同步数据（来源见原始链接）";
}

export default themeVars;
