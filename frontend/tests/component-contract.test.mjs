// wot-design-uni 组件契约静态校验（零依赖）
//
// 背景（2026-12-05 连续两次踩坑）：
//   1) <script setup> 里 ref<any>(null) 漏 lang="ts" → 小程序编译成 ref < any >(null)，运行时 ReferenceError: any is not defined；
//   2) wd-collapse 非手风琴模式 v-model 必须是 string[]，却用 ref("") → 点击报 value must be Array 且面板打不开。
// 这类问题 typecheck / 模板编译 / 单测全过，只有运行时才炸，靠用户截图才发现。
// 本测试扫描所有 .vue，用静态断言守住已知契约，把「运行时崩溃」提前到「提交前失败」。
//
// 运行：cd frontend && node tests/component-contract.test.mjs
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const srcDir = path.resolve(here, "..", "src");

function listVue(dir) {
  const out = [];
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) out.push(...listVue(p));
    else if (e.name.endsWith(".vue")) out.push(p);
  }
  return out;
}

function rel(p) { return path.relative(path.resolve(here, "..", ".."), p).replace(/\\/g, "/"); }

const files = listVue(srcDir);
let failed = 0;
let checked = 0;

const problems = [];

for (const file of files) {
  const src = fs.readFileSync(file, "utf8");
  checked++;

  // —— 规则 S4：app-icon 的 color 不得再写裸 hex（应传语义 token 名或 CSS 变量）——
  // 裸 hex 虽然 app-icon 旧映射能兜底，但源码纪律要求统一走语义 token，
  // 且部分残留色（#D35224/#A20000/#4A7A8C）在旧映射表未覆盖、不跟随主题。
  const iconTagRe = /<app-icon\b[^>]*>/g;
  let iconMatch;
  while ((iconMatch = iconTagRe.exec(src)) !== null) {
    if (/color\s*=\s*["'][^"']*#[0-9a-fA-F]{3,8}/.test(iconMatch[0])) {
      problems.push(`${rel(file)}: app-icon 仍使用裸 hex 色值（应改语义 token，如 color="gold"）`);
    }
  }

  // —— 规则 1：使用 TS 语法的 <script setup> 必须带 lang="ts" ——
  // 识别 sign: ref<any>, as any, : any, Partial<>, Record<>, string[] 等类型注解
  const scriptOpen = src.match(/<script\s*setup([^>]*)>/);
  if (scriptOpen) {
    const attrs = scriptOpen[1] || "";
    const scriptBody = src.slice(src.indexOf(scriptOpen[0]) + scriptOpen[0].length, src.indexOf("</script>"));
    const hasTsSyntax = /\bref\s*<\s*\w|ref<any>|as\s+\w|:\s*(any|string|number|boolean|Record|Partial|Array)\b|<string\[\]>|Promise<|\binterface\b|\btype\s+\w+\s*=/m.test(scriptBody);
    if (hasTsSyntax && !/\blang\s*=\s*["']ts["']/.test(attrs)) {
      problems.push(`${rel(file)}: <script setup> 含 TS 类型语法但未声明 lang="ts"（小程序会编译成 ref < any >(null) 导致白屏）`);
    }
  }

  // —— 规则 2：wd-collapse 的 v-model 必须绑定数组 ——
  // 找出所有 <wd-collapse v-model="xxx">，然后确认 xxx 在 script 里用 ref<T[]>([]) 或 reactive 数组初始化
  const collapseRe = /<wd-collapse\b[^>]*v-model\s*=\s*["']([^"']+)["']/g;
  let m;
  while ((m = collapseRe.exec(src)) !== null) {
    const varName = m[1];
    // 常见初始化：const open = ref("") / ref<string[]>([]) / ref([])
    const declRe = new RegExp(`(?:const|let|var)\\s+${varName}\\s*=\\s*ref\\s*(?:<[^>]*>)?\\s*\\(\\s*([^)]*)\\)`);
    const d = src.match(declRe);
    if (!d) {
      problems.push(`${rel(file)}: <wd-collapse v-model="${varName}"> 但找不到 ${varName} 的 ref 声明，无法确认类型`);
      continue;
    }
    const init = d[1].trim();
    // 合法：[] / new Array / 类型参数含 [] 或 Array
    const typeGenericOk = /ref\s*<[^>]*(\[\]|Array)/.test(d[0]);
    const isArrayInit = init === "[]" || /^\[[\s\S]*\]$/.test(init) || /Array/.test(init);
    if (!isArrayInit && !typeGenericOk) {
      problems.push(`${rel(file)}: <wd-collapse v-model="${varName}"> 初始化为 ${init}（字符串），非手风琴模式要求 string[]，点击报 value must be Array`);
    }
  }

  // —— 规则 3：wd-picker 的 :columns 必须绑定变量或数组，不能是空/undefined ——
  const pickerColumns = src.match(/<wd-picker\b[^>]*:columns\s*=\s*["']{2}/g);
  if (pickerColumns) {
    problems.push(`${rel(file)}: <wd-picker :columns=""> 空数组会导致选择器无选项`);
  }

  // —— 规则 4（C1）：wd-input 的 type 必须是 wot 合法值 ——
  // 非法 type（如写 date/number2）在小程序上不校验输入，也不会报错，静默失效。
  const VALID_INPUT_TYPES = new Set(["text", "number", "digit", "password", "textarea", "idcard"]);
  const inputTypeRe = /<wd-input\b[^>]*?\btype\s*=\s*["']([^"']+)["']/g;
  let it;
  while ((it = inputTypeRe.exec(src)) !== null) {
    if (!VALID_INPUT_TYPES.has(it[1])) {
      problems.push(`${rel(file)}: <wd-input type="${it[1]}"> 非法类型（合法：${[...VALID_INPUT_TYPES].join("/")}）`);
    }
  }

  // —— 规则 5（C1）：wd-picker 绑定的 columns 变量必须在 script 里初始化为数组 ——
  // 静态绑定 :columns="provinces" 却漏定义，运行时 picker 无选项且无编译错误。
  const boundCols = [...src.matchAll(/<wd-picker\b[^>]*:columns\s*=\s*["']([A-Za-z_$][\w$]*)["']/g)]
    .map((m) => m[1]);
  for (const varName of new Set(boundCols)) {
    // 只要 script 里有任意形式的声明即可（ref()/[]/常量别名/对象属性/props 解构）。
    // 我们要拦的是「完全没定义」这类静默失效，而不是去推断初始化表达式的形态
    // （例如 about.vue 的 `const provinces = PROFILE_OPTIONS.provinces` 是合法的别名）。
    const anyDecl = new RegExp(`(?:const|let|var)\\s+${varName}\\s*=|\\b${varName}\\s*:|\\b${varName}\\s*,`);
    if (!anyDecl.test(src)) {
      problems.push(`${rel(file)}: <wd-picker :columns="${varName}"> 但 script 中找不到 ${varName} 的声明（picker 会静默无选项）`);
    }
  }
}

if (problems.length) {
  failed = problems.length;
  console.log("FAIL  组件契约校验未通过：");
  problems.forEach((p) => console.log(`      ${p}`));
} else {
  console.log(`OK    ${checked} 个 .vue 文件组件契约校验通过`);
}

console.log("=".repeat(50));
console.log(`结果：${checked - failed} 通过 / ${failed} 失败`);
console.log("=".repeat(50));
process.exit(failed ? 1 : 0);
