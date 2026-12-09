// 跨端兼容性护栏（零依赖，Node ESM）。运行：npm run test:crossend
//
// 背景：uni-app 的【非 H5 平台】（微信小程序 / App）不支持 Node.js 模块系统：
//   - import.meta / import.meta.env 会被转译成 require('url')，小程序无该模块，
//     导致 app.js 启动即崩（module 'url.js' is not defined），并连锁报「页面未注册」；
//   - process / process.env 在小程序运行时未定义（加 typeof 保护只会让判断恒为 false）；
//   - URLSearchParams / new URL() 在部分小程序基础库上不可用。
// 本测试把这条铁律固化成【可执行的护栏】：任何人再把这些写法写进应用源码，
// 测试立刻变红，而不是等到小程序运行时崩溃才发现。
//
// 正确做法（对齐伯乐 Bole）：环境变量在 vite.config.js（Node 侧）用 loadEnv 读取，
// 经 define 以字面量注入 __APP_ENV__，应用代码只读这个普通对象。
import fs from 'node:fs';
import path from 'node:path';

let pass = 0,
  fail = 0;
const ok = (m) => { pass++; console.log('  ✔ ' + m); };
const no = (m) => { fail++; console.log('  ✘ ' + m); };
const eq = (a, b, m) => (a === b ? ok(m) : no(`${m}（期望 ${b}，实际 ${a}）`));

const ROOT = path.resolve(import.meta.dirname, '..');
const SRC = path.join(ROOT, 'src');

// 去掉注释后再扫描，避免把「警告大家别用 import.meta」的注释本身判为违规
function stripComments(code) {
  return code
    .replace(/\/\*[\s\S]*?\*\//g, '')
    .replace(/(^|[^:])\/\/[^\n]*/g, '$1');
}

function walk(dir) {
  const out = [];
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) out.push(...walk(p));
    else if (/\.(js|ts|vue)$/.test(e.name)) out.push(p);
  }
  return out;
}

// 应用源码里禁止出现的 Node / 浏览器专有语义
const BANNED = [
  { re: /import\s*\.\s*meta/, name: 'import.meta（小程序会转译成 require("url")）' },
  { re: /process\s*\.\s*env/, name: 'process.env（小程序运行时 process 未定义）' },
  { re: /\brequire\s*\(/, name: 'require()（小程序不支持 CommonJS）' },
  { re: /URLSearchParams/, name: 'URLSearchParams（小程序基础库不保证可用）' },
  { re: /from\s*['"]node:/, name: "node: 内置模块导入" },
];

console.log('\n▎应用源码跨端兼容性（src/**）');
const files = walk(SRC);
ok(`扫描 ${files.length} 个源码文件`);
const hits = [];
for (const f of files) {
  const code = stripComments(fs.readFileSync(f, 'utf8'));
  for (const b of BANNED) {
    if (b.re.test(code)) hits.push(`${path.relative(ROOT, f)} → ${b.name}`);
  }
}
eq(hits.length, 0, hits.length === 0 ? '无 Node / 浏览器专有语义' : `发现违规：\n    - ${hits.join('\n    - ')}`);

console.log('\n▎环境变量注入契约（vite.config.ts）');
const viteCfg = fs.readFileSync(path.join(ROOT, 'vite.config.ts'), 'utf8');
ok('存在配置文件');
// 必须走 define 注入，而不是让应用代码自己去读 import.meta.env
eq(/define\s*:/.test(viteCfg), true, 'vite.config.ts 使用 define 注入构建期常量');
eq(/__APP_ENV__/.test(viteCfg), true, '注入键为 __APP_ENV__');
eq(/loadEnv/.test(viteCfg), true, '环境变量由 Node 侧 loadEnv 读取');
// 配置文件自身也不该出现 import.meta（避免配置文件被一起处理时踩同样的坑）
eq(/import\s*\.\s*meta/.test(stripComments(viteCfg)), false, 'vite.config.ts 自身不使用 import.meta');

console.log('\n▎config.ts 消费方式');
const cfg = fs.readFileSync(path.join(SRC, 'config.ts'), 'utf8');
eq(/__APP_ENV__/.test(cfg), true, 'config.ts 从 __APP_ENV__ 取值');
eq(/import\s*\.\s*meta/.test(stripComments(cfg)), false, 'config.ts 不使用 import.meta');
eq(/process\s*\.\s*env/.test(stripComments(cfg)), false, 'config.ts 不使用 process.env');
// config.ts 在纯 tsx 下必须可用（__APP_ENV__ 未定义时走兜底）
const mod = await import('../src/config.ts');
eq(typeof mod.API_BASE, 'string', '纯 tsx 下 API_BASE 可解析');
eq(mod.API_BASE.length > 0, true, 'API_BASE 非空');

console.log('\n▎tsx 测试契约（api / config / demoData 等 .ts）');
// 这几个文件被 tests/plan.test.mjs、tests/engine.test.mjs 通过【相对路径】直接 import，
// 经 tsx 解析（.ts 直跑，无需编译）。它们内部必须只用相对导入，不得出现 @/ 别名，
// 否则 tsx 在无 vite 别名配置的纯 Node 环境下解析失败；同时不得夹带任何 Node 运行时语义。
const TS_CONTRACT = [
  { file: 'src/utils/api.ts', importers: 'tests/plan.test.mjs' },
  { file: 'src/utils/demoData.ts', importers: 'tests/plan.test.mjs' },
  { file: 'src/utils/storage.ts', importers: 'tests/plan.test.mjs（经 api.ts 相对导入）' },
  { file: 'src/config.ts', importers: 'tests/plan.test.mjs / tests/engine.test.mjs' },
];
for (const { file, importers } of TS_CONTRACT) {
  const abs = path.join(ROOT, file);
  eq(fs.existsSync(abs), true, `${file} 存在`);
  eq(fs.existsSync(abs.replace(/\.ts$/, '.js')), false,
    `${file} 已转为 .ts（importers: ${importers}）`);
  const code = stripComments(fs.readFileSync(abs, 'utf8'));
  eq(/from\s*["']@\//.test(code) || /import\s*["']@\//.test(code), false,
    `${file} 内部仅用相对导入（禁止 @/ 别名，否则 tsx 纯 Node 环境解析失败）`);
  eq(/import\s*\.\s*meta/.test(code), false, `${file} 不含 import.meta`);
  eq(/process\s*\.\s*env/.test(code), false, `${file} 不含 process.env`);
}

console.log('\n▎content.ts 懒加载不变量（P1 分包瘦身）');
// 234KB 的 JSON 必须【动态 import()】懒加载，绝不能静态 import 打进主包初始体积。
const contentCode = stripComments(fs.readFileSync(path.join(SRC, 'utils/content.ts'), 'utf8'));
eq(/export\s+(async\s+)?function\s+ensureContent/.test(contentCode), true,
  'content.ts 导出 ensureContent() 懒加载入口');
eq(/import\s*\(\s*["'](\.\.\/shared\/|@\/shared\/)/.test(contentCode), true,
  'content.ts 动态 import() 拉取 src 内（../shared 或 @/shared）JSON');
eq(/from\s*["']@shared\//.test(contentCode) || /import\s*["']@shared\//.test(contentCode), false,
  'content.ts 不引用项目外 @shared 别名（外部目录小程序编译失败）');

console.log('\n▎端侧存储键单一真源（C2）');
// 新增键必须登记 STORAGE_KEYS，业务代码禁止裸写 'zhiyuan_*' 字符串，
// 否则 profile_v1/v2 位次双轨的历史问题会重演。storage.ts 自身是声明源，排除。
const storageSrc = fs.readFileSync(path.join(SRC, 'utils/storage.ts'), 'utf8');
const declaredKeys = [...storageSrc.matchAll(/:\s*["'](zhiyuan_[^"']+)["']/g)].map((m) => m[1]);
eq(declaredKeys.length > 0, true, `storage.ts 声明了 ${declaredKeys.length} 个 zhiyuan_* 键`);
const bareKeyHits = [];
for (const f of files) {
  if (f.endsWith(path.join('utils', 'storage.ts'))) continue;
  const code = stripComments(fs.readFileSync(f, 'utf8'));
  // 匹配字符串字面量里的 zhiyuan_*（排除通过 STORAGE_KEYS.xxx 引用）
  const found = [...code.matchAll(/["'](zhiyuan_[A-Za-z0-9_]+)["']/g)].map((m) => m[1]);
  for (const k of found) {
    if (!declaredKeys.includes(k)) bareKeyHits.push(`${path.relative(ROOT, f)} → 未登记的裸键 ${k}`);
  }
}
eq(bareKeyHits.length, 0,
  bareKeyHits.length === 0 ? '业务源码无未登记的 zhiyuan_* 裸键' : `发现违规：\n    - ${bareKeyHits.join('\n    - ')}`);
// 新增键若未在 STORAGE_KEYS 声明，上面的裸键检查会拦截；这里再守住「引用走常量」的正向约束
const usesStorageKeys = files.some((f) => {
  const code = fs.readFileSync(f, 'utf8');
  return /STORAGE_KEYS\./.test(code);
});
eq(usesStorageKeys, true, '业务源码通过 STORAGE_KEYS 常量引用存储键');

console.log('\n▎院校规模不得写死在页面（S13）');
// 背景：推荐页/核验页/关于页/专业组页曾各自写死「教育部 2868 所」，
// 后端统一院校池是 2893（含军校）。规模必须来自 /api/stats/universities，
// 离线兜底只允许出现在 constants/stats.ts 一处。
const STATS_FALLBACK = path.join(SRC, 'constants', 'stats.ts');
const numericHits = [];
for (const f of files) {
  if (path.resolve(f) === path.resolve(STATS_FALLBACK)) continue;
  const code = stripComments(fs.readFileSync(f, 'utf8'));
  if (/2868/.test(code)) numericHits.push(path.relative(ROOT, f));
}
eq(numericHits.length, 0,
  numericHits.length === 0
    ? '页面无 2868 硬编码（统一走 /api/stats/universities）'
    : `仍有硬编码院校规模：\n    - ${numericHits.join('\n    - ')}`);
eq(fs.existsSync(STATS_FALLBACK), true, '离线兜底常量集中在 src/constants/stats.ts');

console.log('\n▎降级口径必须透出（T1-A3）');
// 后端 /api/stats/universities 在身份文档未播种时会返回 degraded=true，
// 此时 total 来自旧表（2868），不是权威身份文档（2893）。页面必须说明这一点，
// 否则「诚实边界」只在后端成立，用户看到的仍是伪装成在线权威数据的兜底值。
const statsUtil = fs.readFileSync(path.join(SRC, 'utils', 'universityStats.ts'), 'utf8');
// 只判「出现 degraded 字样」是假守护：删掉赋值语句仍然全绿。必须判赋值与分支。
eq(/degraded\.value\s*=\s*!!\s*data\.degraded/.test(statsUtil), true,
  '接入层把后端 degraded 落到状态');
eq(/degraded\??:\s*boolean/.test(fs.readFileSync(STATS_FALLBACK, 'utf8')), true,
  'UniversityStats 接口声明 degraded');
const noteBlock = statsUtil.slice(statsUtil.indexOf('const scopeNote'));
eq(noteBlock.length > 0 && /degraded\.value/.test(noteBlock), true,
  '口径说明按 degraded 分支（不是无条件返回离线文案）');
const consumers = [
  'pages/about/about.vue',
  'pages/recommend/recommend.vue',
  'pages/verify/components/VerifySingle.vue',
  'subpackages/majorGroup/majorGroup.vue',
];
const missingNote = consumers.filter((rel) => {
  const code = fs.readFileSync(path.join(SRC, rel), 'utf8');
  // 既要解构出来，也要真的渲染，不能只是 import 了没用
  return !/scopeNote:\s*uniScopeNote/.test(code) || !/uniScopeNote/.test(code.replace(/scopeNote:\s*uniScopeNote/g, ''));
});
eq(missingNote.length, 0,
  missingNote.length === 0
    ? '四个规模展示页都解构并渲染口径说明'
    : `未标注降级态：${missingNote.join('、')}`);
eq(/degraded:\s*false/.test(fs.readFileSync(path.join(SRC, 'utils', 'demoData.ts'), 'utf8')),
  true, '演示模式明确声明非降级数据');

console.log('\n=====================');
console.log(`结果：${pass} 通过 / ${fail} 失败`);
console.log('=====================');
process.exit(fail === 0 ? 0 : 1);
