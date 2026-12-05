// 端侧存储键单一真源（2026-12-05 P1）
// ---------------------------------------------------------------------------
// 历史上 11 个 zhiyuan_* 键散落硬编码在各页面，且 profile_v1（全局档案）
// 与 profile_v2（八连问草稿）都存省份/科类/位次，位次双轨、易不一致。
// 本文件集中声明所有键与结构，并提供 migrate() 做一次性收敛：
//   - profile_v2 的省份/科类/位次 → 合并进 profile_v1（v1 已有值时不覆盖）
//   - 剥离 profile_v2 里的位次字段，让它退化为「纯问卷答案草稿」，位次真源唯一在 v1
//   - 诊断页只读 v2 的问卷答案、位次从 v1 取，杜绝后续双写
//
// 注意：本模块无 Node / 浏览器专有语义，可被 H5 与小程序安全引用。
// 引用方一律用 STORAGE_KEYS.xxx，不再写裸字符串。

/** 所有端侧存储键（集中声明，禁止在业务代码里硬编码 'zhiyuan_*'） */
export const STORAGE_KEYS = {
  /** 全局用户档案：province / subject / rank / major（单一真源） */
  PROFILE: "zhiyuan_profile_v1",
  /** 八连问问卷答案草稿（migrate 后仅存问卷答案，不含位次） */
  DIAGNOSE_DRAFT: "zhiyuan_profile_v2",
  /** 志愿表草稿 */
  PLAN: "zhiyuan_plan_v1",
  /** 诊断画布结果：province / subject / user_rank / picks */
  CANVAS: "zhiyuan_canvas_v2",
  /** 判定页最近一次结果 */
  VERDICT: "zhiyuan_verdict_v1",
  /** 主题 id */
  THEME: "zhiyuan_theme",
  /** 演示模式开关 */
  DEMO: "zhiyuan_demo_on",
  /** 后端连通状态 */
  BACKEND_OK: "zhiyuan_backend_ok",
  /** 首启引导已读标记 */
  INTRO_DONE: "zhiyuan_intro_done",
  /** 查专业页分段直达意图（eq / batch） */
  PENDING_TAB: "zhiyuan_pending_tab",
  /** 查专业页批量核验意图（历史遗留，兼容旧版） */
  PENDING_BATCH: "zhiyuan_pending_batch",
} as const;

/** 档案字段别名（与 profile.ts 的归一化口径一致） */
const RANK_KEYS = ["rank", "user_rank", "_rank"];
const MAJOR_KEYS = ["major", "major_name"];

function firstValue(obj: any, keys: string[]): any {
  if (!obj) return undefined;
  for (const k of keys) {
    if (obj[k] !== undefined && obj[k] !== null && obj[k] !== "") return obj[k];
  }
  return undefined;
}

/**
 * 一次性迁移：把八连问草稿里的省份/科类/位次并入全局档案，并剥离草稿里的位次字段。
 * - v1 已有值优先，不被草稿覆盖（避免「我的」页填的权威条件被问卷草稿冲掉）
 * - 迁移后草稿只保留问卷答案（tier/familyBg/interest 等），位次真源唯一在 v1
 * - 存储不可用时静默跳过（隐私模式降级）
 * @returns 是否执行了迁移
 */
export function migrateLegacyProfile(): boolean {
  try {
    const draft = uni.getStorageSync(STORAGE_KEYS.DIAGNOSE_DRAFT);
    if (!draft || typeof draft !== "object") return false;
    const v1 = uni.getStorageSync(STORAGE_KEYS.PROFILE) || {};
    const merged = { ...v1 };
    let changed = false;
    // 只有 v1 缺值时才从草稿补（草稿是旧的、v1 是权威）
    if (!merged.province && draft.province) { merged.province = draft.province; changed = true; }
    if (!merged.subject && draft.subject) { merged.subject = draft.subject; changed = true; }
    if (!firstValue(merged, ["rank", "user_rank"])) {
      const rank = firstValue(draft, RANK_KEYS);
      if (rank) { merged.rank = rank; changed = true; }
    }
    if (changed) uni.setStorageSync(STORAGE_KEYS.PROFILE, merged);

    // 剥离草稿里的位次三字段，保留其余问卷答案；仅当确实存在这些字段时才回写
    const cleaned = { ...draft };
    let stripped = false;
    for (const k of ["province", "subject", ...RANK_KEYS]) {
      if (k in cleaned) { delete cleaned[k]; stripped = true; }
    }
    if (stripped) uni.setStorageSync(STORAGE_KEYS.DIAGNOSE_DRAFT, cleaned);
    return true;
  } catch (e) {
    return false;
  }
}
