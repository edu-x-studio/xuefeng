// S1 演示模式接口覆盖契约（零依赖）
// 从 api.ts 抽取所有 "/api/..." 端点（含模板字符串写法），
// 断言 demoData.ts 的 resolveDemo() 对每个端点都有明确分支，
// 防止以后新增接口又漏掉演示模式，导致主 Tab「查专业」在离线时直接抛错。
import { readFileSync } from "node:fs";

const api = readFileSync(new URL("../src/utils/api.ts", import.meta.url), "utf8");
const demo = readFileSync(new URL("../src/utils/demoData.ts", import.meta.url), "utf8");

// 同时匹配双引号 / 单引号 / 反引号三种写法的路径字面量
// 用 RegExp 构造函数，避免正则字面量里的反引号与模板字符串冲突
const re = new RegExp("[\\\"'`](/api/[a-z0-9/_-]+)[\\\"'`]", "g");
const paths = [...api.matchAll(re)].map((m) => m[1]);
const unique = [...new Set(paths)];

const missing = unique.filter((p) => !demo.includes(`path === "${p}"`));
console.log(`▎演示模式接口覆盖契约（S1）`);
console.log(`  api.ts 端点总数：${unique.length}`);
console.log(`  demoData.ts 已覆盖：${unique.length - missing.length}`);
if (missing.length) {
  console.error(`  ✗ 演示模式未覆盖的接口：${missing.join(", ")}`);
  process.exit(1);
}
console.log(`  ✓ 全部端点均有演示分支（${unique.length}/${unique.length}）`);
