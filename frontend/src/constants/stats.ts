// 院校规模离线兜底（S13）。
//
// 唯一允许出现「2868」等字面量的地方：联机时页面一律从
// /api/stats/universities 取数，断网/演示模式下才回落到这里的常量。
// 数值与后端 university_stats 保持一致，改动请同步 backend/services/university_stats.py。

export interface UniversityStats {
  total: number;
  national_count: number;
  military: number;
  is_985: number;
  is_211: number;
  benke?: number;
  zhuanke?: number;
  province_count: number;
}

export const UNIVERSITY_STATS_FALLBACK: UniversityStats = {
  total: 2893,
  national_count: 2868,
  military: 22,
  is_985: 39,
  is_211: 115,
  benke: 1333,
  zhuanke: 1560,
  province_count: 31,
};

/** 离线时展示在数字旁，避免把兜底值当成实时数据。 */
export const STATS_OFFLINE_NOTE = "离线估算";
