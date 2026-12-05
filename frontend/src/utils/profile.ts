// 全局用户档案：省份 / 科类 / 位次 / 目标专业。
// 一次输入，跨页复用（「我能上哪 / 院校池 / 查专业 / 志愿表」共享同一份条件），
// 不再在各页重复索要。仅存端侧存储，不上传。
import type { Profile } from "@/types";
import { STORAGE_KEYS, migrateLegacyProfile } from "./storage";

const KEY = STORAGE_KEYS.PROFILE;
// 迁移只需尝试一次：成功后草稿已剥离位次字段，再调用也是空操作，但省掉重复读取
let migrated = false;

// PROFILE_OPTIONS 已迁移至 src/constants/index.ts（对齐伯乐目录结构），此处重导出以兼容旧引用。
export { PROFILE_OPTIONS } from "@/constants";

// —— 字段别名归一化 ——
// 档案内部统一用 rank / major 存储，但历史页面表单命名不一致：
//   verdict / about 用 rank、major；recommend 用 user_rank、major；verify 用 user_rank、major_name。
// 若不做归一化，会出现「位次到处重复填写」：applyProfile 回填到 rank 而表单绑 user_rank（回填失效）；
// saveFromForm 读 form.rank 拿到 undefined（把档案位次清空）。此处一处兼容，全局生效。
const FIELD_ALIASES: Record<string, string[]> = {
  rank: ["rank", "user_rank"],
  major: ["major", "major_name"],
};

// 从任意对象里按「规范键 → 别名键」顺序取出第一个有值的字段（空串视为无值）。
function pickAlias(source: any, canonical: string): any {
  const names = FIELD_ALIASES[canonical] || [canonical];
  if (!source) return undefined;
  for (const n of names) {
    if (source[n] !== undefined && source[n] !== null && source[n] !== "") return source[n];
  }
  return undefined;
}

export function getProfile(): Partial<Profile> {
  // 首次读取时把八连问草稿（v2）的省份/科类/位次并入全局档案，之后只读 v1。
  if (!migrated) {
    migrated = migrateLegacyProfile();
  }
  try {
    return (uni.getStorageSync(KEY) || {}) as Partial<Profile>;
  } catch (e) {
    return {};
  }
}

export function setProfile(p: Partial<Profile>): void {
  try {
    uni.setStorageSync(KEY, {
      province: (p && p.province) || "",
      subject: (p && p.subject) || "",
      rank: (p && p.rank) || "",
      major: (p && p.major) || "",
    });
  } catch (e) {
    /* 存储不可用（隐私模式）时静默降级 */
  }
}

// 把已存档案回填到表单（只填有值的字段），让任意页打开即带齐条件。
// 关键：只写表单「实际声明的键」（如 recommend 的 user_rank），绝不注入规范键 rank，
// 否则 Object.assign 后表单同时存在 rank 与 user_rank，用户改了 user_rank 而 rank 仍是旧值，
// saveFromForm 优先读 rank 会把旧值写回档案 —— 这正是位次重复填写的根因。
export function applyProfile(form: any, fields: Array<keyof Profile> = ["province", "subject", "rank", "major"]) {
  const p = getProfile();
  const out: any = {};
  fields.forEach((f) => {
    const v = pickAlias(p, f);
    if (v === undefined || v === "") return;
    const names = FIELD_ALIASES[f] || [f];
    let wrote = false;
    names.forEach((n) => {
      // 只回填表单已有的字段；若表单一个都没声明（如传空对象），退回规范键保证不丢数据
      if (form && Object.prototype.hasOwnProperty.call(form, n)) {
        out[n] = v;
        wrote = true;
      }
    });
    if (!wrote) out[f] = v;
  });
  return out;
}

// 把当前表单写入档案（位次转字符串统一存储）。
// 从表单读值时按别名归一化：无论表单用 rank 还是 user_rank、major 还是 major_name 都能正确落库。
export function saveFromForm(form: any) {
  setProfile({
    province: form && form.province,
    subject: form && form.subject,
    rank: pickAlias(form, "rank"),
    major: pickAlias(form, "major"),
  });
}

export function hasProfile() {
  const p = getProfile();
  return !!(p.province && p.subject && p.rank);
}
