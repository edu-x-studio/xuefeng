// 数据对应与结构契约（P0/P1/P2 扫尾护栏，零依赖 Node ESM）。
//
// 背景：前端"数据未对应"有两类反复出现的根因——
//   ① 演示数据（demoData）各页各写一份，从未与真实后端返回结构做契约校验，
//      后端/页面一演进就脱节（省控线罗盘、溯源抽屉、覆盖地图、推荐来源字段）；
//   ② 字段值域口径（中文"冲稳保" vs 英文 reach/match/safe）与动态 class 无门禁，
//      只守了"运行时崩溃类"问题，语义错位静默发生（结论页三档图标/配色）。
// 本测试把这两类钉死为可执行断言：判赋值/分支语句本身，不做"关键词出现"的假守护。
import fs from 'node:fs';
import path from 'node:path';

let pass = 0, fail = 0;
const ok = (m) => { pass++; console.log('  ✔ ' + m); };
const no = (m) => { fail++; console.log('  ✘ ' + m); };
const eq = (a, b, m) => (a === b ? ok(m) : no(`${m}（期望 ${b}，实际 ${a}）`));

// 工程根（frontend 的上一级），管理端在 backend/ 下，前端在 frontend/ 下，统一从这里读
const PROJECT = path.resolve(import.meta.dirname, '..', '..');
const read = (p) => fs.readFileSync(path.join(PROJECT, p), 'utf8');

console.log('\n▎数据对应与结构契约（P0/P1/P2）');

/* ---------------- P0：功能不可用 ---------------- */

// #10 PDF 导入：FormData 必须走 apiUpload（不写死 JSON Content-Type），不能走 api()。
{
  const s = read('backend/admin/src/pages/official-assets.js');
  eq(/apiUpload\s*\(/.test(s) && /import\s*\{[^}]*apiUpload/.test(s), true,
    'official-assets 导入 apiUpload');
  eq(/await\s+apiUpload\s*\(\s*["']\/api\/admin\/school-lines\/import-pdf/.test(s), true,
    'PDF 上传走 apiUpload（不写死 JSON 头，422 修复）');
  eq(/api\s*\(\s*["']\/api\/admin\/school-lines\/import-pdf/.test(s), false,
    'PDF 上传不再误用 api()');
}

// #9 上次登录：profile 必须持有后端 me 返回的 last_login_at，且页面读它。
{
  const settings = read('backend/admin/src/pages/settings.js');
  eq(/profile\.value\s*=/.test(settings), true, 'settings.loadProfile 给 profile 赋值');
  eq(/profile\.value\s*=\s*r\.user|profile\.value\s*=\s*\{\s*\.\.\.r\.user/.test(settings), true,
    'profile 取自后端 me.user（含 last_login_at）');
  const index = read('backend/admin/index.html');
  eq(/profile\.last_login_at/.test(index), true, '账号卡渲染上次登录字段');
}

// #4/#5 演示罗盘：demo 返回结构必须与页面消费（r.years / r.by_year / r.data[省]）一致。
{
  const demo = read('frontend/src/utils/demoData.ts');
  const yearsFn = demo.slice(demo.indexOf('function demoControlLineYears'), demo.indexOf('function demoControlLines'));
  eq(/^\s*years,$/m.test(yearsFn) && /^\s*by_year,$/m.test(yearsFn), true,
    'demoControlLineYears 返回 { years, by_year } 对象（非数组）');
  const linesFn = demo.slice(demo.indexOf('function demoControlLines'), demo.indexOf('function demoSameRankSchools'));
  eq(/^\s*data,$/m.test(linesFn) && /\[\s*province\s*\]/.test(linesFn), true,
    'demoControlLines 返回 data[省] 嵌套结构');
}

/* ---------------- P1：显示错误 ---------------- */

// #1/#11 结论页三档：level 必须归一（英文 reach/match/safe ↔ 中文冲/稳/保），
// 且 dynamic band-- 类必须有 CSS（否则色条静默失效）。
{
  const theme = read('frontend/src/utils/theme.ts');
  const hasNorm = /level\s*===\s*["']reach["']/.test(theme) && /level\s*===\s*["']match["']/.test(theme) && /level\s*===\s*["']safe["']/.test(theme);
  eq(hasNorm, true, 'theme 存在中英文 key 归一（reach/match/safe → 冲稳保）');
  const colorFn = theme.slice(theme.indexOf('export function levelColor'), theme.indexOf('export function levelIcon'));
  const iconFn = theme.slice(theme.indexOf('export function levelIcon'), theme.indexOf('// ---- 数据可信度'));
  eq(/normalizeLevel\s*\(/.test(colorFn), true, 'levelColor 走 normalizeLevel 归一');
  eq(/normalizeLevel\s*\(/.test(iconFn), true, 'levelIcon 走 normalizeLevel 归一');
  const verdict = read('frontend/src/pages/verdict/verdict.vue');
  const style = verdict.slice(verdict.indexOf('<style'));
  eq(/\.band--reach/.test(style) && /\.band--match/.test(style) && /\.band--safe/.test(style), true,
    'band--reach/match/safe 动态类有 CSS 定义（不再静默失效）');
}

// #2 门槛数字：后端返回 facts(string[])，模板必须渲染，不能算了又丢。
{
  const verdict = read('frontend/src/pages/verdict/verdict.vue');
  eq(/r\.facts/.test(verdict) && /v-for\s*=\s*["'][^"']*facts/.test(verdict), true,
    'verdict 模板渲染 facts 门槛数字');
}

// #3 可信度徽章年份：demo gates 必须带 source_year（真实后端有此字段）。
{
  const demo = read('frontend/src/utils/demoData.ts');
  const gateFn = demo.slice(demo.indexOf('function demoVerdict'), demo.indexOf('function demoRecommend'));
  eq(/source_year\s*:/.test(gateFn), true,
    'demo gates 带 source_year（徽章年份不再恒 0）');
}

// #6/#7 演示抽屉：demo 返回结构必须与抽屉消费（school_lines.official / summary.control_line_pct）一致。
{
  const demo = read('frontend/src/utils/demoData.ts');
  const lineage = demo.slice(demo.indexOf('"/api/data-lineage"'), demo.indexOf('"/api/data-coverage"'));
  eq(/school_lines\s*:/.test(lineage), true, 'demo data-lineage 含 school_lines 结构');
  const coverage = demo.slice(demo.indexOf('"/api/data-coverage"'));
  eq(/summary\s*:/.test(coverage), true, 'demo data-coverage 含 summary 结构');
}

// #9 来源档位与板块清单：抽屉读 breakdown.tiers/pct，demo 必须与后端注册表**同源**。
// 旧版只判 `breakdown: {` 字面量，改工厂后即假红；这里改为判赋值形态 + 与后端
// db/datasets.py、data_contract.DISPLAY_TIERS 逐字比对（两边档位数/板块数漂移都会红）。
{
  const demo = read('frontend/src/utils/demoData.ts');
  const lineage = demo.slice(demo.indexOf('"/api/data-lineage"'), demo.indexOf('"/api/data-coverage"'));

  eq(/breakdown\s*:\s*demoBreakdown\(\s*["']school_lines["']\s*\)/.test(lineage), true,
    'demo data-lineage 的 breakdown 由 demoBreakdown 工厂生成并指定 school_lines');
  eq(/breakdowns\s*:\s*demoBreakdowns\(\)/.test(lineage), true,
    'demo data-lineage 的 breakdowns 由板块注册表派生，不手写固定几个板块');
  eq(/datasets\s*:\s*demoDatasets\(\)/.test(lineage), true,
    'demo data-lineage 带各板块规模（datasets）');

  const factory = demo.slice(demo.indexOf('const demoBreakdown'), demo.indexOf('const DEMO_DATASETS'));
  eq(/tiers\s*:\s*zeroTiers\(\)/.test(factory), true, 'breakdown 带 tiers 全档位零值');
  eq(/pct\s*:\s*zeroTiers\(\)/.test(factory), true, 'breakdown 带 pct 全档位零值');
  eq(/unknown_values\s*:/.test(factory), true,
    'breakdown 带 unknown_values（未登记取值要暴露，不静默吞掉）');

  // 档位清单：前端 DEMO_TIERS 必须与后端 DISPLAY_TIERS 同序同值（一边 4 档一边 8 档即红）
  const py = read('backend/services/data_contract.py');
  const pyBlock = py.match(/DISPLAY_TIERS\s*=\s*\(([\s\S]*?)\n\)/);
  const pyTiers = (pyBlock ? pyBlock[1].match(/"([^"]+)"/g) || [] : []).map((x) => x.slice(1, -1));
  const feBlock = demo.match(/const DEMO_TIERS\s*=\s*\[([\s\S]*?)\]/);
  const feTiers = (feBlock ? feBlock[1].match(/"([^"]+)"/g) || [] : []).map((x) => x.slice(1, -1));
  eq(pyTiers.length, 8, '后端 DISPLAY_TIERS 为 8 档');
  eq(JSON.stringify(feTiers), JSON.stringify(pyTiers), '前端 DEMO_TIERS 与后端 DISPLAY_TIERS 同序同值');
  eq(feTiers.includes('third_party_transcribed') && feTiers.includes('unknown'), true,
    '第三方转录与 unknown 两档都在列');

  // 板块清单：demo 的 DEMO_DATASETS 必须与 db/datasets.py 的 SPECS 同序同键
  const ds = read('backend/db/datasets.py');
  const pyKeys = [...ds.matchAll(/DatasetSpec\(\s*\n\s*key="([^"]+)"/g)].map((x) => x[1]);
  const feBlockDs = demo.slice(demo.indexOf('const DEMO_DATASETS'), demo.indexOf('const demoDatasets'));
  const feKeys = [...feBlockDs.matchAll(/\{\s*key:\s*"([^"]+)",\s*label:/g)].map((x) => x[1]);
  eq(pyKeys.length > 0, true, '后端注册表可读出板块 key');
  eq(JSON.stringify(feKeys), JSON.stringify(pyKeys), 'demo 板块清单与 db/datasets.py 同序同值');

  // 档位占比板块：后端 breakdown_keys() 的规则是「该板块有 source_field」。
  // demo 必须用同一条规则派生，多一个板块会渲染空区块，少一个板块真实档位无处展示。
  const dsBlock = ds.slice(ds.indexOf('SPECS: tuple[DatasetSpec, ...]'));
  const pySpecs = [...dsBlock.matchAll(/DatasetSpec\(\s*\n\s*key="([^"]+)",([\s\S]*?)\n    \),/g)]
    .map((m) => ({ key: m[1], body: m[2] }));
  const pyBreak = pySpecs.filter((s) => /source_field="[^"]+"/.test(s.body)).map((s) => s.key);
  eq(pyBreak.length > 0, true, '后端注册表可读出档位占比板块');
  eq(/d\.source_field/.test(demo.slice(demo.indexOf('const demoBreakdowns'))), true,
    'demo 档位占比按 source_field 过滤（不手写板块名）');
  const feBreak = [...feBlockDs.matchAll(/\{\s*key:\s*"([^"]+)",[^}]*source_field:\s*"([^"]*)"/g)]
    .filter((m) => m[2]).map((m) => m[1]);
  eq(JSON.stringify(feBreak), JSON.stringify(pyBreak),
    'demo 档位占比板块与后端 breakdown_keys() 同序同值');
  eq(pyBreak.includes('school_graph_nodes') || pyBreak.includes('military_scores'), false,
    '无独立来源档位的板块（学校图谱/军校分数）不进档位占比');

  const drawer = read('frontend/src/components/lineage-drawer/lineage-drawer.vue');
  eq(/breakdown\.tiers/.test(drawer), true, '抽屉按固定档位渲染，不只遍历 by_source');
  eq(/breakdown\.pct/.test(drawer), true, '抽屉展示占比，不只展示行数');
}

// #10 公考逐岗估算竞争比：后端只给 ratio_derived 时页面才显示「竞争比（估算）」。
{
  const demo = read('frontend/src/utils/demoData.ts');
  const fn = demo.slice(demo.indexOf('function demoCivilRanking'), demo.indexOf('// ---- 演示专用：查专业核验'));
  eq(/ratio_derived\s*:/.test(fn), true, 'demo 岗位排行带 ratio_derived');
  eq(/_derived_fields\s*:/.test(fn), true, 'demo 岗位排行标注派生字段');
  const page = read('frontend/src/subpackages/civilService/civilService.vue');
  eq(/r\.ratio_derived/.test(page), true, '页面按 ratio_derived 决定是否显示竞争比');
  eq(/竞争比（估算）/.test(page), true, '文案写明「竞争比（估算）」，不冒充官方报录比');
}

// #8 演示推荐来源：demo recommend 必须带 official_hits/source_url（真实后端有）。
{
  const demo = read('frontend/src/utils/demoData.ts');
  const recFn = demo.slice(demo.indexOf('function demoRecommend'), demo.indexOf('function demoVolunteerLimit'));
  eq(/official_hits\s*:/.test(recFn), true, 'demo recommend 带 official_hits');
  eq(/source_url\s*:/.test(recFn), true, 'demo recommend 带 source_url');
}

console.log(`\n  结果：${pass} 通过 / ${fail} 失败`);
process.exit(fail ? 1 : 0);
