// 核心领域类型（渐进式 TS 第一阶段）
// ---------------------------------------------------------------------------
// 纯类型文件：无运行时依赖、无 Node 语义（无 import.meta / process / require），
// 可在 H5 与小程序两端安全使用。后续各模块（profile / theme / api / content）
// 将逐步从这里引入类型，做到「渐进式」而非一次性全量重写。

/** 高考省份（31 个，与 profile.PROFILE_OPTIONS.provinces 保持一致） */
export type Province = string;

/** 科类：新高考 3+1+2 用物理类/历史类，未改革地区用综合 */
export type Subject = "物理类" | "历史类" | "综合/未改革";

/** 志愿档位：冲 / 稳 / 保 */
export type Level = "冲" | "稳" | "保";

/** 主题标识（与 theme.THEMES[].id 对齐） */
export type ThemeId = "dark" | "light";

/** 数据来源口径（演示 / 官方 / 真实抓取 / 估算） */
export type DataSource =
  | "demo"
  | "official"
  | "official_overlay"
  | "official_table"
  | "real"
  | "third_party_text"
  | "estimated"
  | "est"
  | (string & {});

/** 用户全局档案：一次输入，跨页复用 */
export interface Profile {
  province: Province;
  subject: Subject;
  rank: string | number;
  major: string;
}

/** 主题变量映射（--xf-* 自定义属性或 wot 组件变量） */
export interface ThemeVars {
  [key: string]: string;
}

/**
 * S9：后端统一为「扁平返回」——成功直接是资源对象，错误由 request() 抛 Error。
 * 此前误建模为 {code, data} 包装，与后端 services/* 的真实返回根本不符。
 * 保留 ApiResult 名称以兼容潜在引用，语义改为透传。
 */
export type ApiResult<T = unknown> = T & { ok?: boolean };

/** 查专业单次核验结果（对齐后端 services/verify.py::_pack()） */
export interface VerifyResult {
  ok: boolean;
  province: string; subject: string; user_rank: number;
  major: string; view: string; view_label: string;
  view_source: string; evidence_grade: string; source_url: string;
  reason: string; bias: string;
  best_reachable: { tier: string; min_rank: number; min_score?: number; level?: string } | null;
  tiers: Array<{ tier: string; min_score: number; min_rank: number; level: string; data_source: string }>;
  reachability: string; reachability_label: string; reachability_message: string;
  alignment: string; alignment_label: string; alignment_message: string;
  alignment_basis: Record<string, unknown>;
  message: string; suggestions: string[]; data_source: string;
  reachable_tier: string | null;
  reachable_tier_schools: string[];
  reachable_tier_school_count: number;
  real_data: Record<string, unknown>;
  sources: Array<Record<string, unknown>>;
  raw_records: Array<Record<string, unknown>>;
  school_line_grade?: string;
  school_line_summary?: Record<string, unknown> | null;
}

/** 查专业批量核验结果（对齐 services/verify.py::verify_many()） */
export interface VerifyBatchResult {
  ok: boolean; province: string; subject: string; user_rank: number;
  count: number; summary: Record<string, unknown>;
  results: VerifyResult[];
  missing: Array<{ major: string; error: string }>;
  data_source: string;
}

/** 判定页结论（前端 verdict 页消费的字段） */
export interface VerdictResult {
  province: string; subject: string; user_rank: number;
  headline: string;
  stance: Array<{ k: string; t: string }>;
  guard: string;
  bands: Array<{ key: string; label: string; from: number; to: number }>;
  facts: string[];
  gates: Array<{ tier: string; label: string; min_rank: number; state: string; gap: number }>;
  basis: string;
  data_source: string;
}

/** 院校推荐结果（冲/稳/保院校池） */
export interface RecommendResult {
  province: string; subject: string; user_rank: number;
  summary?: { reach: number; match: number; safe: number; unreachable: number };
  school_line_hits?: number;
  tiers: Array<{
    tier: string; level: string; data_source: string;
    min_score: number | null; min_rank: number | null;
    pool_label?: string; pool_total?: number;
    schools: Array<{
      name: string; province: string; nature: string;
      min_score: number | null; min_rank: number | null;
      line_year: number | null; batch: string; data_source: string;
    }>;
    [k: string]: unknown;
  }>;
  notes?: string[];
  data_source: string;
  [k: string]: unknown;
}

/** 省控线 / 一分一段等年度数据常用的年份键 */
export type Year = number | string;
