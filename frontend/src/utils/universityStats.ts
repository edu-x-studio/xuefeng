// 院校规模的运行时来源（S13）：/api/stats/universities + 离线兜底。
//
// 页面只读这里，不写死数字。模块级只请求一次，多页复用同一份结果；
// 请求失败时保留兜底值并把 online 置 false，页面可据此标注「离线估算」。
//
// T1-A3：后端 degraded=true 表示身份文档缺失、退回旧表计数（2868）。
// 这不是「离线」，而是「在线但降级」——两者文案必须区分，否则用户会把
// 兜底值当成权威身份文档的数据。

import { computed, ref } from "vue";

import {
  STATS_DEGRADED_NOTE,
  STATS_OFFLINE_NOTE,
  UNIVERSITY_STATS_FALLBACK,
  type UniversityStats,
} from "../constants/stats.ts";
import api from "./api.ts";

const stats = ref<UniversityStats>({ ...UNIVERSITY_STATS_FALLBACK });
const online = ref(false);
const degraded = ref(false);
let started = false;

function apply(data: Partial<UniversityStats> | null | undefined): void {
  if (!data || typeof data.total !== "number" || data.total <= 0) return;
  stats.value = { ...UNIVERSITY_STATS_FALLBACK, ...data };
  degraded.value = !!data.degraded;
  online.value = true;
}

async function load(): Promise<void> {
  try {
    apply((await api.universityStats()) as Partial<UniversityStats>);
  } catch (e) {
    // 离线/演示模式：保留兜底值，不打断页面
  }
}

// 口径说明：离线 > 降级 > 正常。空串表示数据来自身份文档，无需额外标注。
const scopeNote = computed(() => {
  if (!online.value) return ` · ${STATS_OFFLINE_NOTE}`;
  return degraded.value ? ` · ${STATS_DEGRADED_NOTE}` : "";
});

export function useUniversityStats() {
  if (!started) {
    started = true;
    void load();
  }
  return { stats, online, degraded, scopeNote, offlineNote: STATS_OFFLINE_NOTE };
}
