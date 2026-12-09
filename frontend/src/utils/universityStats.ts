// 院校规模的运行时来源（S13）：/api/stats/universities + 离线兜底。
//
// 页面只读这里，不写死数字。模块级只请求一次，多页复用同一份结果；
// 请求失败时保留兜底值并把 online 置 false，页面可据此标注「离线估算」。

import { ref } from "vue";

import {
  STATS_OFFLINE_NOTE,
  UNIVERSITY_STATS_FALLBACK,
  type UniversityStats,
} from "../constants/stats.ts";
import api from "./api.ts";

const stats = ref<UniversityStats>({ ...UNIVERSITY_STATS_FALLBACK });
const online = ref(false);
let started = false;

function apply(data: Partial<UniversityStats> | null | undefined): void {
  if (!data || typeof data.total !== "number" || data.total <= 0) return;
  stats.value = { ...UNIVERSITY_STATS_FALLBACK, ...data };
  online.value = true;
}

async function load(): Promise<void> {
  try {
    apply((await api.universityStats()) as Partial<UniversityStats>);
  } catch (e) {
    // 离线/演示模式：保留兜底值，不打断页面
  }
}

export function useUniversityStats() {
  if (!started) {
    started = true;
    void load();
  }
  return { stats, online, offlineNote: STATS_OFFLINE_NOTE };
}
