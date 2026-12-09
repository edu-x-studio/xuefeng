import { resolveDemo } from "./demoData.ts";
import { API_BASE as CONFIG_API_BASE } from "../config.ts";
import { STORAGE_KEYS } from "./storage.ts";
// S9：仅类型导入（编译期擦除，Node 零依赖测试不受影响），用相对路径避免 @ 别名解析失败
import type { VerifyResult, VerifyBatchResult, VerdictResult, RecommendResult } from "../types/index.ts";

// 后端 API 封装：调用 Python FastAPI 后端（P2 数据层）。
//
// 地址来源（优先级从高到低）：
//   1. 运行时覆盖（仅 H5）：window.__XUEFENG_API__ —— 部署后改静态页即可，无需重新构建
//   2. 端侧覆盖（全平台，含小程序联调）：uni.getStorageSync('xf_api_base')
//   3. config.ts 已解析好的 API_BASE（来自 .env.* 的 VITE_API_BASE，经 vite define 注入）
//
// 注意：这里【不能】使用 import.meta.env —— 小程序平台会把 import.meta 转译成 require('url')，
// 导致 app.js 启动崩溃（module 'url.js' is not defined）。
// 实时读取（而非模块加载时固化）是为了让「改静态页 / 改端侧缓存」即时生效。

export function resolveBase(): string {
  if (typeof window !== "undefined" && window.__XUEFENG_API__) return window.__XUEFENG_API__;
  try {
    const ov = (typeof uni !== "undefined" && uni.getStorageSync) ? uni.getStorageSync("xf_api_base") : "";
    if (ov && String(ov).trim()) return String(ov).trim();
  } catch (e) { /* 端侧不可用时继续走配置值 */ }
  return CONFIG_API_BASE;
}

// 演示模式开关（存端侧）。开启后优先走离线样例数据，无需后端。
const DEMO_KEY = STORAGE_KEYS.DEMO;
export function isDemo(): boolean {
  try { return !!uni.getStorageSync(DEMO_KEY); } catch (e) { return false; }
}
export function setDemo(on: boolean): void {
  try { uni.setStorageSync(DEMO_KEY, on ? 1 : 0); } catch (e) { /* ignore */ }
}

// 用户友好的「服务未连接」提示，替换原先泄漏的 uvicorn 开发报错。
const OFFLINE_MSG = "数据服务未连接，可在「我的」开启演示模式先体验完整流程";

// 低层网络请求：成功解析、HTTP 错误抛 detail、网络不可达抛 OFFLINE_MSG。
function rawRequest(method: any, path: string, data?: any): Promise<unknown> {
  return new Promise((resolve, reject) => {
    uni.request({
      url: resolveBase() + path,
      method,
      data,
      header: { "Content-Type": "application/json" },
      success: (res: any) => {
        if (res.statusCode >= 200 && res.statusCode < 300) resolve(res.data);
        else reject(new Error((res.data && res.data.detail) || "服务返回错误（" + res.statusCode + "）"));
      },
      fail: () => reject(new Error(OFFLINE_MSG)),
    });
  });
}

// 统一入口：演示模式优先；否则走真实后端；任何失败都返回友好报错。
async function request<T = unknown>(method: string, path: string, data?: unknown): Promise<T> {
  if (isDemo()) {
    const d = resolveDemo(method, path, data);
    if (d !== undefined) return d as T;
    throw new Error("演示模式暂未覆盖该功能，请连接后端后使用");
  }
  return rawRequest(method, path, data) as Promise<T>;
}

export const api = {
  get base() { return resolveBase(); },
  isDemo,
  setDemo,
  health: () => request("GET", "/api/health"),
  // S13：院校规模（唯一统计出口的公开投影），页面禁用硬编码
  universityStats: () => request("GET", "/api/stats/universities"),
  // 内容聚合端点：一次返回 ensureContent() 所需全部字段（替代前端 3 个 JSON）
  bundle: () => request("GET", "/api/content/bundle"),
  search: (province: string, subject: string, user_rank: number, limit = 20) =>
    request("GET", `/api/admission/search`, { province, subject, user_rank, limit }),
  verify: (payload: unknown) => request<VerifyResult>("POST", "/api/verify", payload),
  // P1→P2 打通：一次核验多个专业（画布推荐方向 / 冲稳保列表）
  verifyBatch: (province: string, subject: string, user_rank: number, major_names: string[]) =>
    request<VerifyBatchResult>("POST", "/api/verify/batch", { province, subject, user_rank, major_names }),
  // C2 等位分换算：跨年换算分数/位次
  equivYears: (province: string, subject: string) =>
    request("GET", "/api/equiv/years", { province, subject }),
  equivCurve: (province: string, subject: string, year: number) =>
    request("GET", "/api/equiv/curve", { province, subject, year }),
  equivConvert: (params: unknown) => request("GET", "/api/equiv/convert", params),
  // 结论页：位次 → 一句判断 + 三个动作（决策入口，先于推荐池）
  verdict: (province: string, subject: string, user_rank: number) =>
    request<VerdictResult>("GET", "/api/verdict", { province, subject, user_rank }),
  // A3 院校推荐：按位次给 冲/稳/保 院校池
  recommendSchools: (params: unknown) => request<RecommendResult>("GET", "/api/recommend/schools", params),
  // P4 院校专业组：按选科要求推导专业组
  majorGroupUniversities: (params: unknown) => request("GET", "/api/major-groups/universities", params),
  majorGroups: (university: string, subject: string) =>
    request("GET", "/api/major-groups", { university, subject }),
  // S10-A 年度罗盘：近五年官方省控线（按年浏览 / 跨省对比）
  controlLineYears: () => request("GET", "/api/admission/control-line-years"),
  controlLines: (year: number, province: string) =>
    request("GET", "/api/admission/control-lines", { year, province }),
  // S10-B 志愿个数上限：各省本科批/专科批配额 + 建议 冲/稳/保 分布
  volunteerLimit: (province: string) =>
    request("GET", "/api/admission/volunteer-limit", { province }),
  // S1 同分去向：按位次区间查「同分考生实际去了哪些院校」（复用投档线）
  sameRankSchools: (params: unknown) => request("GET", "/api/same-rank/schools", params),
  sameRankCoverage: () => request("GET", "/api/same-rank/coverage"),
  // S2 查就业：专业 → 职业族 → 岗位映射
  employmentJobs: (major: string) => request("GET", "/api/employment/jobs", { major }),
  employmentFamilies: () => request("GET", "/api/employment/families"),
  employmentMajors: (job: string) => request("GET", "/api/employment/majors", { job }),
  // 全量映射：图谱页一次加载按 major 建 map（避免 N+1 请求）
  employmentPaths: () => request("GET", "/api/employment/paths"),
  // S3 查考公：国考招录大盘 / 专业能报 / 易考排行
  civilOverview: () => request("GET", "/api/civil-service/overview"),
  civilByMajor: (major: string) => request("GET", "/api/civil-service/by-major", { major }),
  civilRanking: (params: unknown) => request("GET", "/api/civil-service/ranking", params),
  // 前端按需同步：未同步提示处「立即同步」直达后端受控同步入口
  clientSyncCatalog: () => request("GET", "/api/client-sync/catalog"),
  clientSync: (payload: { target: string; province?: string; year?: number }) =>
    request("POST", "/api/client-sync", payload),
  // A2 数据溯源：用户侧查看本省数据来源 / 官方覆盖 / 体检摘要
  dataLineage: (params?: { province?: string; subject?: string; year?: number }) =>
    request("GET", "/api/data-lineage", params || {}),
  // B2 数据覆盖矩阵：逐年 × 逐省的覆盖状态与缺口诚实分类
  dataCoverage: () => request("GET", "/api/data-coverage"),
  // G3a 军校图谱：2026 22 所招生军校，按军种分组（三源核实）
  militaryGraph: () => request("GET", "/api/military/graph"),
  // M4c 军校录取分：生长军官学员 × 选考科目 × 最高/平均/最低/特控线
  militaryScores: () => request("GET", "/api/military/scores"),
  // F1 公安院校图谱：公安类（公安联考）+ 司法类（司法联考）
  policeGraph: () => request("GET", "/api/police/graph"),
};

export default api;
