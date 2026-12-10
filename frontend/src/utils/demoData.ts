// 演示模式离线数据：无后端时也能跑通「我能上哪 → 院校池 → 志愿表 → 历年省控线」全流程。
// 数据为按位次生成的示意值，仅用于体验界面，不代表真实录取信息。

import { UNIVERSITY_STATS_FALLBACK } from "../constants/stats.ts";

interface DemoSchool {
  name: string;
  province: string;
  city: string;
  category: string;
  nature: string;
  min_score: number;
  min_rank: number;
  line_year: number;
}

function rankTiers(rank: number): Array<{ tier: string; label: string; min_rank: number }> {
  // 示意档位门槛（按百万级考生省份的大致量级，非真实数据）。
  // 位次越小越靠前：rank ≤ min_rank 即「够得着」该档。
  return [
    { tier: "985", label: "985", min_rank: 12000 },
    { tier: "211", label: "211", min_rank: 45000 },
    { tier: "普通一本", label: "普通一本", min_rank: 130000 },
    { tier: "普通二本", label: "普通二本", min_rank: 280000 },
    { tier: "专科", label: "专科", min_rank: 450000 },
  ];
}

function gateState(rank: number, min_rank: number): "open" | "closed" {
  return rank <= min_rank ? "open" : "closed";
}

function demoVerdict(province: string, subject: string, rank: number) {
  const tiers = rankTiers(rank);
  const gates = tiers.map((t) => {
    const state = gateState(rank, t.min_rank);
    const gap = t.min_rank - rank;
    return {
      tier: t.tier,
      label: t.label,
      min_rank: t.min_rank,
      state,
      gap,
      // 演示数据来源年（结论页可信度徽章取 gates[].source_year 的最大值）
      source_year: 2025,
    };
  });
  const reachable = tiers.filter((t) => gateState(rank, t.min_rank) === "open").map((t) => t.label);
  const top = reachable[0] || "专科";
  const headline = reachable.length
    ? `按位次，你落在「${top}」区间附近；用下面的区间去筛学校，再看冲稳保。`
    : `你的位次偏后，重点看「专科」与保底院校；同时关注专升本等路径。`;

  const bands = [
    { key: "reach", label: "冲", from: Math.round(rank * 0.5), to: Math.round(rank * 0.85) },
    { key: "match", label: "稳", from: Math.round(rank * 0.85), to: Math.round(rank * 1.2) },
    { key: "safe", label: "保", from: Math.round(rank * 1.2), to: Math.round(rank * 1.8) },
  ];

  const stance = [
    { k: "冲", t: "用排名更靠前的学校试一试，录不上也不亏。" },
    { k: "稳", t: "和你位次最匹配的一档，重点填满。" },
    { k: "保", t: "一定留足保底，避免滑档。" },
  ];

  return {
    province,
    subject,
    user_rank: rank,
    headline,
    stance,
    guard: "演示数据：本结果为示意生成，正式填报请以各省教育考试院官方数据为准。",
    bands,
    facts: [
      `当前为演示模式：未连接后端，以下为按位次生成的示意图。`,
      `在「我的」页可关闭演示模式，或连接后端获取真实录取数据。`,
    ],
    gates,
    basis: "演示模式数据 · 仅供界面体验（非真实录取信息）",
    data_source: "demo",
  };
}

const SAMPLE_SCHOOLS: Record<string, string[]> = {
  985: ["示例大学（985）", "示例理工（985）"],
  211: ["示例大学（211）", "示例师范（211）"],
  普通一本: ["示例财经大学", "示例工业大学"],
  普通二本: ["示例文理学院", "示例工程学院"],
  专科: ["示例职业技术学院", "示例高等专科学校"],
};

function demoRecommend(province: string, subject: string, rank: number, _major: unknown) {
  const tiers = rankTiers(rank);
  const outTiers: any[] = [];
  let reach = 0, match = 0, safe = 0, unreachable = 0;
  tiers.forEach((t, i) => {
    const state = gateState(rank, t.min_rank);
    const level = i === 0 ? "冲" : i <= 2 ? "稳" : "保";
    const open = state === "open";
    if (!open && i < 3) unreachable++;
    if (open && level === "冲") reach++;
    if (open && level === "稳") match++;
    if (open && level === "保") safe++;
    const names = SAMPLE_SCHOOLS[t.tier] || [];
    const schools = names.map((n, j) => ({
      name: n,
      province,
      city: "示例市",
      category: t.tier,
      nature: t.tier.includes("985") ? "公办" : "公办",
      min_score: 500 + (5 - i) * 20 + j * 5,
      min_rank: t.min_rank + j * 50,
      line_year: 2025,
      source_url: "",
    }));
    outTiers.push({
      tier: t.tier,
      level,
      data_source: "demo",
      carried: false,
      source_year: 2025,
      min_score: 500 + (5 - i) * 20,
      min_rank: t.min_rank,
      pool_label: t.label,
      pool_total: schools.length,
      schools,
      basis: "演示模式：示意院校，非真实投档线。",
      school_line_hits: schools.length,
      official_hits: 0,
      pool_shared_with: "",
    });
  });

  return {
    province,
    subject,
    user_rank: rank,
    summary: { reach, match, safe, unreachable },
    school_line_hits: outTiers.reduce((a, t) => a + t.schools.length, 0),
    official_hits: 0,
    data_source: "demo",
    source_url: "",
    tiers: outTiers,
    notes: ["演示模式：院校与分数线为示意，仅用于体验界面。连接后端查看真实数据。"],
  };
}

function demoVolunteerLimit(province: string) {
  // 通用示意配额（真实值见后端 volunteer_limits.json）。
  const map: Record<string, { undergrad: number; junior: number; mode: string }> = {
    河南: { undergrad: 48, junior: 48, mode: "院校专业组" },
    辽宁: { undergrad: 112, junior: 60, mode: "专业+院校" },
    广东: { undergrad: 45, junior: 45, mode: "院校专业组" },
    河北: { undergrad: 96, junior: 96, mode: "专业+院校" },
    山东: { undergrad: 96, junior: 96, mode: "专业+院校" },
  };
  const base = map[province] || { undergrad: 40, junior: 40, mode: "专业+院校" };
  const reach = Math.max(6, Math.round(base.undergrad * 0.3));
  const match = Math.max(6, Math.round(base.undergrad * 0.45));
  const safeN = Math.max(6, base.undergrad - reach - match);
  return {
    province,
    mode: base.mode,
    undergrad: base.undergrad,
    junior: base.junior,
    split: { reach, match, safe: safeN },
    note: "演示模式：配额为示意值，正式以本省考试院公布为准。",
  };
}

function demoControlLineYears() {
  // 结构与后端 /api/admission/control-line-years 一致：{ years, by_year[年]。provinces }
  const years = [2026, 2025, 2024, 2023, 2022];
  const provinces = ["北京", "河北", "山东", "河南", "广东"];
  const by_year: Record<string, unknown> = {};
  for (const y of years) {
    by_year[String(y)] = { year: y, province_count: provinces.length, provinces, source_url: "" };
  }
  return {
    years,
    coverage_count: provinces.length,
    rank_included: false,
    source_name: "演示数据（示意，非真实）",
    note: "演示模式：年度罗盘为示意值，正式以本省考试院公布为准。",
    by_year,
  };
}

function demoControlLines(year: number, province: string) {
  // 结构与后端 /api/admission/control-lines 一致：data[省][科类][档位] = { line, score }
  const subjectLines: Record<string, Record<string, number>> = {
    物理类: { 普通一本: 510, 普通二本: 430, 专科: 200 },
    历史类: { 普通一本: 530, 普通二本: 450, 专科: 200 },
  };
  const data: Record<string, Record<string, Record<string, { line: number; score: number }>>> = {};
  data[province] = {};
  for (const [subject, tierMap] of Object.entries(subjectLines)) {
    data[province][subject] = {};
    for (const [tier, score] of Object.entries(tierMap)) {
      data[province][subject][tier] = { line: score, score };
    }
  }
  return {
    year,
    source_url: "",
    ok: true,
    rank_included: false,
    provinces_seen: 1,
    data,
    note: "演示模式：省控线为示意值，非真实数据。",
  };
}


function demoSameRankSchools(rank: any, delta: any) {
  const d = Math.max(500, Math.min(Number(delta || 3000), 50000));
  const r = Number(rank) || 40000;
  // 示意院校：按位次偏移生成，非真实投档线
  const seeds: Array<[string, number, number, string]> = [
    ["示例大学（冲）", -Math.round(d * 0.8), 612, "estimated_real"],
    ["示例理工（稳）", -Math.round(d * 0.2), 601, "official"],
    ["示例师范（稳）", Math.round(d * 0.15), 594, "estimated_real"],
    ["示例财经（保）", Math.round(d * 0.6), 583, "official"],
  ];
  const rows = seeds.map(([name, gap, score, ds]) => ({
    university: name,
    min_score: score,
    min_rank: r + gap,
    gap_rank: gap,
    band: gap < 0 ? "ahead" : gap > 0 ? "behind" : "near",
    batch: "本科批",
    group_code: "",
    line_year: 2025,
    data_source: ds,
    source_url: "",
  }));
  rows.sort((a, b) => Math.abs(a.gap_rank) - Math.abs(b.gap_rank));
  return {
    ok: true, province: "演示省", subject: "物理类", user_rank: r,
    year: 2025, delta: d, count: rows.length, matched_total: rows.length,
    official: rows.filter((x) => x.data_source === "official").length,
    rows,
    notes: [
      "演示数据：院校与投档线为示意，仅用于体验界面。",
      "正式填报请以各省教育考试院官方数据为准。",
    ],
    data_source: "demo",
  };
}

// S2 查就业演示数据：专业→职业族→岗位（示意，非官方逐专业统计）
const DEMO_EMPLOYMENT: Record<string, any[]> = {
  "计算机科学与技术": [
    { family: "互联网与AI", jobs: ["后端开发工程师", "前端开发工程师", "算法工程师", "数据分析师", "产品经理", "测试开发工程师"], evidence: "演示：依据计算机类教学质量标准 + 招聘岗位通行称谓", source_year: 2026, data_source: "estimated" },
    { family: "软件与信息安全", jobs: ["软件开发工程师", "安全工程师"], evidence: "演示：依据计算机类教学质量标准", source_year: 2026, data_source: "estimated" },
  ],
  "软件工程": [
    { family: "互联网与AI", jobs: ["后端开发工程师", "前端开发工程师", "算法工程师", "测试开发工程师"], evidence: "演示：依据计算机类教学质量标准", source_year: 2026, data_source: "estimated" },
  ],
  "临床医学": [
    { family: "临床医学", jobs: ["临床医师", "医学影像诊断医师", "儿科医师"], evidence: "演示：依据临床医学类教学质量标准", source_year: 2026, data_source: "estimated" },
  ],
  "会计学": [
    { family: "财会与审计", jobs: ["会计", "审计师", "财务分析师", "税务专员"], evidence: "演示：依据工商管理类教学质量标准", source_year: 2026, data_source: "estimated" },
  ],
  "电气工程及其自动化": [
    { family: "电气与电力", jobs: ["电气工程师", "电力系统工程师", "继电保护工程师"], evidence: "演示：依据电气类教学质量标准", source_year: 2026, data_source: "estimated" },
  ],
  "法学": [
    { family: "法律实务", jobs: ["律师", "企业法务", "知识产权代理"], evidence: "演示：依据法学类教学质量标准", source_year: 2026, data_source: "estimated" },
  ],
};

function demoEmploymentJobs(major: any) {
  const paths = DEMO_EMPLOYMENT[major] || [];
  if (!paths.length) {
    return { ok: false, error: `演示数据暂无「${major}」的就业出口`, major };
  }
  return {
    ok: true, major, count: paths.length, families: paths,
    notes: ["演示数据：岗位为示意，正式填报请以官方数据为准。"],
  };
}

function demoEmploymentFamilies() {
  const fams = new Map();
  for (const major of Object.keys(DEMO_EMPLOYMENT)) {
    for (const p of DEMO_EMPLOYMENT[major]) {
      fams.set(p.family, (fams.get(p.family) || 0) + 1);
    }
  }
  return {
    ok: true, count: fams.size,
    families: Array.from(fams, ([family, major_count]) => ({ family, major_count })),
  };
}

function demoEmploymentMajors(job: any) {
  const hits = [];
  for (const major of Object.keys(DEMO_EMPLOYMENT)) {
    for (const p of DEMO_EMPLOYMENT[major]) {
      if (p.jobs.some((j: string) => j.includes(job) || job.includes(j))) {
        hits.push({ major, family: p.family, jobs: p.jobs, source_year: p.source_year });
      }
    }
  }
  return { ok: true, job, count: hits.length, matched_total: hits.length, majors: hits };
}

function demoEmploymentPaths() {
  const paths = [];
  for (const major of Object.keys(DEMO_EMPLOYMENT)) {
    for (const p of DEMO_EMPLOYMENT[major]) paths.push({ major, ...p });
  }
  return {
    ok: true, count: paths.length,
    major_count: Object.keys(DEMO_EMPLOYMENT).length,
    majors: Object.keys(DEMO_EMPLOYMENT), paths,
  };
}

// S3 查考公演示数据（示意，来源口径同真实数据）
function demoCivilOverview() {
  return {
    ok: true, exam: "国考", count: 2,
    summaries: [
      { exam: "国考", year: 2026, scope: "summary", key: "ALL", positions: 20714, recruits: 38119, applicants: 3718000, ratio: 98, ease: "", data_source: "official", source_year: 2026, source_url: "https://www.china.com.cn/txt/2026-01/15/content_118281550.shtml", note: "演示：招录 38119 人/20714 职位，过审 371.8 万，报录比约 98:1，实际参考 283.1 万。" },
      { exam: "国考", year: 2027, scope: "summary", key: "ALL", positions: 0, recruits: 35691, applicants: 0, ratio: 0, ease: "", data_source: "official", source_year: 2026, source_url: "https://news.qq.com/rain/a/20261014A09J4200", note: "演示：计划招录 35691 人，报名数据官方尚未公布。" },
    ],
    basis: "演示数据：国家公务员局公告（示意）",
    note: "演示数据：正式报考请以国家公务员局官方公告为准。",
  };
}

function demoCivilByMajor(major: any) {
  const map: Record<string, string> = { "计算机科学与技术": "计算机类", "软件工程": "计算机类", "会计学": "财会审计类", "法学": "法学类", "财政学": "财政学类" };
  const stats: Record<string, number> = { "计算机类": 8286, "财会审计类": 8799, "法学类": 6762, "财政学类": 12905 };
  const cat = map[major] || (String(major).includes("计算机") ? "计算机类" : "");
  if (!cat) return { ok: false, error: `演示数据暂无「${major}」对应的招录大类`, major };
  const ease = stats[cat] >= 10000 ? "岗位充裕" : stats[cat] >= 7500 ? "较易" : "中等";
  return {
    ok: true, major, matched_category: cat, match_type: "category",
    stats: [{ exam: "国考", year: 2026, scope: "major", key: cat, recruits: stats[cat], ratio: 0, ease, data_source: "estimated", source_year: 2026, source_url: "https://www.eol.cn/baokao/gk-wyw/20260929151843.html", note: "演示：第三方基于官方职位表统计" }],
    notes: ["演示数据：公开数据仅到专业大类粒度。", "易考度为岗位充裕度代理指标，非真实录取概率。", "正式报考以当年职位表为准。"],
  };
}

function demoCivilRanking(scope: string = "major") {
  if (scope === "position") {
    const posts = [
      ["国家移民管理局瑞丽遣返中心·执行队一级警长及以下（十三）", 1, 6470],
      ["中国残联教育就业部·教育处一级主任科员及以下", 1, 4861],
      ["国家金融监督管理总局山西监管局榆社监管支局·监管部门一级主任科员及以下", 2, 817],
    ].map(([key, recruits, applicants]) => ({
      key, recruits, applicants, ratio: 0, ratio_derived: Math.round(Number(applicants) / Number(recruits)),
      year: 2026, scope: "position", data_source: "official", source_year: 2026,
      source_url: "https://www.scs.gov.cn/", note: "演示：竞争比为报名/招录人数估算",
      _derived_fields: ["ratio_derived"], _derived_note: "赛道估算，非官方报录比。",
    }));
    return { ok: true, scope: "position", year: 2026, count: posts.length, rows: posts, note: "演示数据：竞争比为估算，非官方报录比。" };
  }
  const rows = [
    ["财政学类", 12905, "岗位充裕"], ["经济学类", 11972, "岗位充裕"],
    ["金融学类", 9367, "较易"], ["财会审计类", 8799, "较易"],
    ["计算机类", 8286, "较易"], ["法学类", 6762, "中等"],
    ["经济与贸易类", 6429, "中等"], ["电子信息类", 6055, "中等"],
  ].map(([key, recruits, ease]) => ({ key, recruits, ease, year: 2026, scope: "major", data_source: "estimated", source_year: 2026, source_url: "https://www.eol.cn/baokao/gk-wyw/20260929151843.html", note: "演示" }));
  return { ok: true, scope: "major", year: 2026, count: rows.length, rows, note: "演示数据：按招录人数降序，仅供参考。" };
}

// ---- 演示专用：查专业核验（POST /api/verify、/api/verify/batch）----
// 字段形状严格对齐后端 services/verify.py::_pack() 与 services/admission.py::analyze_major()。
// 全部写在 TS 内，不引入任何 .json 文件（遵循「JSON 文件暂缓」约束）。
const DEMO_MAJORS: Record<string, { cat: string; view: string; reason: string; bias: string }> = {
  "计算机科学与技术": { cat: "工学", view: "就业", reason: "就业面广、薪资较高，但竞争激烈的热门方向。", bias: "热门专业不等于适合所有人，需结合个人兴趣。", },
  "临床医学": { cat: "医学", view: "职业", reason: "职业路径清晰、社会需求稳定，但学制长、投入大。", bias: "「医生体面」的刻板印象需与长期训练成本权衡。", },
  "法学": { cat: "法学", view: "职业", reason: "考公与法律职业对口，但竞争激烈、学历门槛高。", bias: "「法学好考公」需以过法考为前提。", },
  "软件工程": { cat: "工学", view: "就业", reason: "工程实践导向强，就业口径与计算机接近。", bias: "行业迭代快，需持续学习。", },
  "会计学": { cat: "管理学", view: "就业", reason: "就业面稳定，财会路径清晰。", bias: "基础岗位饱和，需向管理会计/证书方向提升。", },
  "电气工程及其自动化": { cat: "工学", view: "就业", reason: "电网与制造业需求稳定，专业壁垒较高。", bias: "就业地域与单位类型影响较大。", },
};

const DEMO_REACH_LABEL: Record<string, string> = {
  high: "可达高层次院校", mid: "可达一本层次", low: "仅够低层次院校", out_of_reach: "够不到任何院校",
};
const DEMO_ALIGN_LABEL: Record<string, string> = {
  supported: "数据支持该观点", unverified: "证据不足，不下判断", refuted: "数据不支持该观点",
};

function demoVerify(payload: unknown): Record<string, any> {
  const d = (payload || {}) as Record<string, any>;
  const name = String(d.major_name || "").trim();
  const meta = DEMO_MAJORS[name] || DEMO_MAJORS["计算机科学与技术"];
  const rank = Number(d.user_rank) || 12000;
  const province = d.province || "演示省";
  const subject = d.subject || "物理类";

  // 按位次推演出档次门槛（示意，非真实数据）
  const tierDefs = [
    { tier: "985", min_score: 660, min_rank: 3000 },
    { tier: "211", min_score: 620, min_rank: 12000 },
    { tier: "普通一本", min_score: 560, min_rank: 45000 },
    { tier: "普通二本", min_score: 490, min_rank: 130000 },
    { tier: "专科", min_score: 380, min_rank: 280000 },
  ];
  const tiers = tierDefs.map((t) => ({
    tier: t.tier,
    min_score: t.min_score,
    min_rank: t.min_rank,
    level: rank <= t.min_rank ? (t.tier === "985" ? "冲" : "稳") : "不可及",
    data_source: "estimated",
  }));
  const reachable = tierDefs.filter((t) => rank <= t.min_rank);
  const best = reachable[0] ? tiers[tierDefs.indexOf(reachable[0])] : null;
  const reachability = rank <= 12000 ? "high" : rank <= 45000 ? "mid" : rank <= 130000 ? "low" : "out_of_reach";
  const alignment = rank <= 45000 ? "supported" : "unverified";

  return {
    ok: true,
    province, subject, user_rank: rank, major: name || "专业核验",
    view: meta.view, view_label: meta.view === "就业" ? "就业导向" : "职业导向",
    view_source: "演示样例（教学口径整理）",
    evidence_grade: "reference", source_url: "",
    reason: meta.reason, bias: meta.bias,
    tiers,
    best_reachable: best ? { tier: best.tier, min_rank: best.min_rank, min_score: best.min_score, level: best.level } : null,
    reachable_tier: best ? best.tier : null,
    reachable_tier_schools: best ? [`示例大学（${best.tier}）`, `示例理工（${best.tier}）`] : [],
    reachable_tier_school_count: best ? 2 : 0,
    reachability, reachability_label: DEMO_REACH_LABEL[reachability],
    reachability_message: `演示推演：按位次 ${rank}，你大致落在「${DEMO_REACH_LABEL[reachability]}」区间。正式填报请以各省考试院数据为准。`,
    alignment, alignment_label: DEMO_ALIGN_LABEL[alignment],
    alignment_message: alignment === "supported"
      ? "演示数据：按示意门槛，该观点与你的位次大体相容。"
      : "演示数据：位次偏后或样本不足，暂不对该观点下判断。",
    alignment_basis: {
      min_lines: 8, total_lines: 12, total_schools: 6, min_schools: 5,
      band: "thin", band_label: "样本偏薄", gate_passed: false,
      refute_gate_passed: false, min_refute_lines: 15, min_refute_schools: 10,
    },
    message: `演示模式：这是按位次生成的示意结论，未接入真实校线，不代表真实录取结果。`,
    suggestions: ["连接后端可查看真实校线与证据等级", "正式填报请以各省教育考试院公布数据为准"],
    data_source: "demo",
    school_line_grade: "",
    school_line_summary: null,
    real_data: { has_data: false, total_lines: 0, reachable: 0, tiers: {}, upstream: "" },
    sources: [
      {
        kind: "opinion", label: "观点来源", source: "演示样例（教学口径整理）",
        evidence_grade: "reference", url: "",
        note: "观点为「值不值」的价值主张，需结合就业判断；非数据可证伪。",
      },
      {
        kind: "data", label: "数据来源", source: "（演示模式暂无真实校线，单侧降级）",
        url: "", note: "未导入真实校线，无法展示数据侧。", reachable: 0, tiers: {},
      },
    ],
    raw_records: [],
  };
}

function demoVerifyBatch(payload: unknown): Record<string, any> {
  const d = (payload || {}) as Record<string, any>;
  const names: string[] = Array.isArray(d.major_names) ? d.major_names : [];
  const results = names.map((n) => demoVerify({ ...d, major_name: n }));
  const summary = {
    total: results.length, out_of_reach: 0, low: 0, mid: 0, high: 0,
    alignment: { refuted: 0, unverified: 0, supported: 0 },
  };
  results.forEach((r) => {
    const k = r.reachability === "out_of_reach" ? "out_of_reach" : r.reachability;
    if (k in summary) (summary as any)[k] += 1;
    summary.alignment[r.alignment as "refuted" | "unverified" | "supported"] += 1;
  });
  return {
    ok: true, province: d.province, subject: d.subject, user_rank: d.user_rank,
    count: results.length, summary, results, missing: [], data_source: "demo",
  };
}

// B0：档位与板块清单来自后端注册表（db/datasets.py + data_contract.DISPLAY_TIERS）。
// 演示数据必须逐字对齐，否则抽屉会读不到档位、契约门禁会静默失效。
const DEMO_TIERS = [
  "official", "official_transcribed", "estimated_real", "third_party_transcribed",
  "estimated", "derived", "demo", "unknown",
];
const zeroTiers = () => DEMO_TIERS.reduce((acc: any, k) => ((acc[k] = 0), acc), {});
const demoBreakdown = (dataset: string) => ({
  dataset, total: 0, tiers: zeroTiers(), pct: zeroTiers(), raw: {}, unknown_values: {},
});
// coverage 与后端 DatasetSpec.coverage 同义：slots（年份×省份矩阵）/ rows（按行统计）；
// source_field 与 DatasetSpec.source_field 同义：为空表示该板块没有独立来源档位，
// 不进来源占比（后端 breakdown_keys() 正是按 source_field 过滤）。
const DEMO_DATASETS = [
  { key: "rank_segments", label: "一分一段表", domain: "录取", coverage: "slots", source_field: "data_source", year_semantics: "考试年度" },
  { key: "school_lines", label: "院校投档线", domain: "录取", coverage: "slots", source_field: "data_source", year_semantics: "考试年度" },
  { key: "admission_baselines", label: "录取基线（省控线）", domain: "录取", coverage: "slots", source_field: "data_source", year_semantics: "考试年度" },
  { key: "majors", label: "专业图谱", domain: "专业", coverage: "rows", source_field: "data_source", year_semantics: "口径年" },
  { key: "employment_paths", label: "就业路径", domain: "就业", coverage: "rows", source_field: "data_source", year_semantics: "口径年" },
  { key: "employment_reports", label: "就业质量报告", domain: "就业", coverage: "rows", source_field: "data_source", year_semantics: "报告年度" },
  { key: "civil_service_stats", label: "公考招录", domain: "公考", coverage: "rows", source_field: "data_source", year_semantics: "招录年度" },
  { key: "universities", label: "全国高校名单", domain: "院校", coverage: "rows", source_field: "source", year_semantics: "" },
  { key: "university_identities", label: "院校统一身份", domain: "院校", coverage: "rows", source_field: "data_source", year_semantics: "口径年" },
  { key: "school_graph_nodes", label: "学校图谱", domain: "院校", coverage: "rows", source_field: "", year_semantics: "" },
  { key: "military_scores", label: "军校录取分数", domain: "军校", coverage: "rows", source_field: "", year_semantics: "考试年度" },
  { key: "volunteer_limits", label: "志愿数上限", domain: "政策", coverage: "rows", source_field: "data_source", year_semantics: "参考年" },
];
const demoDatasets = () =>
  DEMO_DATASETS.reduce(
    (acc: any, d) => (
      (acc[d.key] = {
        ...d,
        // 后端 datasets 条目的 mode 取 summary.mode（slots / rows），抽屉据此判断是否带矩阵
        mode: d.coverage,
        summary: { mode: d.coverage, rows: 0, official_rows: 0, official_pct: 0 },
      }),
      acc
    ),
    {},
  );
// 与后端 breakdown_keys() 同规则：有 source_field 的板块才出档位占比
const demoBreakdowns = () =>
  DEMO_DATASETS.filter((d) => !!d.source_field).reduce(
    (acc: any, d) => ((acc[d.key] = demoBreakdown(d.key)), acc),
    {},
  );

export function resolveDemo(method: string, path: string, data?: unknown): unknown {
    const d = (data || {}) as Record<string, any>;
  if (method === "GET" && path === "/api/verdict") {
    return demoVerdict(d.province, d.subject, Number(d.user_rank));
  }
  if (method === "GET" && path === "/api/recommend/schools") {
    return demoRecommend(d.province, d.subject, Number(d.user_rank), d.major_name);
  }
  if (method === "GET" && path === "/api/admission/volunteer-limit") {
    return demoVolunteerLimit(d.province);
  }
  if (method === "GET" && path === "/api/admission/control-line-years") {
    return demoControlLineYears();
  }
  if (method === "GET" && path === "/api/admission/control-lines") {
    return demoControlLines(d.year, d.province);
  }
  if (method === "GET" && path === "/api/same-rank/schools") {
    return demoSameRankSchools(d.rank, d.delta);
  }
  if (method === "GET" && path === "/api/same-rank/coverage") {
    return { ok: true, provinces: ["演示省"], years: [{ year: 2025, provinces: ["演示省"] }] };
  }
  if (method === "GET" && path === "/api/employment/jobs") {
    return demoEmploymentJobs(d.major);
  }
  if (method === "GET" && path === "/api/employment/families") {
    return demoEmploymentFamilies();
  }
  if (method === "GET" && path === "/api/employment/majors") {
    return demoEmploymentMajors(d.job);
  }
  if (method === "GET" && path === "/api/employment/paths") {
    return demoEmploymentPaths();
  }
  if (method === "GET" && path === "/api/civil-service/overview") {
    return demoCivilOverview();
  }
  if (method === "GET" && path === "/api/civil-service/by-major") {
    return demoCivilByMajor(d.major);
  }
  if (method === "GET" && path === "/api/civil-service/ranking") {
    return demoCivilRanking(d.scope);
  }
  if (method === "GET" && path === "/api/military/graph") {
    return demoMilitaryGraph();
  }
  if (method === "GET" && path === "/api/military/scores") {
    // 演示模式不臆造军校分数：返回空，前端显示「待核」引导到官方入口
    return { ok: true, rows: [], coverage: { total: 0, official: 0, reference: 0,
      note: "演示数据：不臆造分数，待官方转录" } };
  }
  if (method === "GET" && path === "/api/police/graph") {
    return demoPoliceGraph();
  }
  // ---- S1：补齐此前演示模式未覆盖的 POST 与 GET 接口 ----
  if (method === "POST" && path === "/api/verify") {
    return demoVerify(data);
  }
  if (method === "POST" && path === "/api/verify/batch") {
    return demoVerifyBatch(data);
  }
  if (method === "POST" && path === "/api/client-sync") {
    return { ok: true, updated: 0, demo: true, note: "演示模式无需同步" };
  }
  if (method === "GET" && path === "/api/content/bundle") {
    // 演示模式：内容由 content.ts 直接读本地 JSON（离线可用），此处仅满足契约。
    // 返回 ok=false 让调用方落到本地 JSON 兜底，不在演示数据里重复维护 231KB。
    return { ok: false, demo: true, note: "演示模式内容走本地 JSON" };
  }
  if (method === "GET" && path === "/api/health") {
    return { ok: true, demo: true, version: "demo", app: "懂分帝 · 演示模式" };
  }
  if (method === "GET" && path === "/api/stats/universities") {
    // 演示模式：规模走同一份兜底常量，避免页面另写一套数字。
    return { ok: true, ...UNIVERSITY_STATS_FALLBACK, degraded: false, source: "demo" };
  }
  if (method === "GET" && path === "/api/admission/search") {
    return { ok: true, province: d.province, subject: d.subject, user_rank: d.user_rank,
      reach: [], match: [], safe: [], data_source: "demo",
      note: "演示数据：院校搜索请连接后端查看真实数据。" };
  }
  if (method === "GET" && path === "/api/equiv/years") {
    return { ok: true, province: d.province, subject: d.subject, years: [
      { year: 2025, data_source: "estimated", anchors: 6 },
      { year: 2024, data_source: "estimated", anchors: 6 },
    ], note: "演示数据：等位分锚点为示意。", data_source: "demo" };
  }
  if (method === "GET" && path === "/api/equiv/curve") {
    return { ok: true, year: d.year, province: d.province, subject: d.subject,
      data_source: "demo", anchors: [], note: "演示数据：暂无等位分曲线，请连接后端。" };
  }
  if (method === "GET" && path === "/api/equiv/convert") {
    // 字段对齐后端 services/equiv_score.py::_pack_convert()，前端 eqRes.from/.to/.caveat 直接消费
    const y = Number(d.year) || 2024, ty = Number(d.target_year) || 2025;
    const sScore = Number(d.score) || 600, sRank = Number(d.rank) || 40000;
    return {
      ok: true, province: d.province, subject: d.subject,
      from: { year: y, score: sScore, rank: sRank, data_source: "demo", anchors: [] },
      to: { year: ty, score: sScore, rank: sRank, data_source: "demo", anchors: [] },
      delta_score: 0, percentile: null, method: "rank", extrapolated: false,
      caveat: "演示数据：未接入真实一分一段表，换算结果仅供界面体验。",
      note: "演示数据：正式填报以各省考试院一分一段表为准。",
    };
  }
  if (method === "GET" && path === "/api/major-groups/universities") {
    return { ok: true, province: d.province, subject: d.subject,
      count: 0, universities: [], note: "演示数据：院校专业组请连接后端。", data_source: "demo" };
  }
  if (method === "GET" && path === "/api/major-groups") {
    return { ok: true, university: d.university || "", subject: d.subject,
      count: 0, groups: [], note: "演示数据：院校专业组请连接后端。", data_source: "demo" };
  }
  if (method === "GET" && path === "/api/client-sync/catalog") {
    return { ok: true, catalog: [], demo: true, note: "演示模式无需同步" };
  }
  if (method === "GET" && path === "/api/data-lineage") {
    // 结构与 lineage-drawer 消费对齐（school_lines/province_scope/sources/health），
    // 缺字段会让抽屉渲染即抛错（data.school_lines.official 读 undefined）。
    return {
      ok: true,
      data_source: "demo",
      school_lines: {
        official: 0,
        estimated_real: 0,
        by_source: {},
        breakdown: demoBreakdown("school_lines"),
      },
      breakdowns: demoBreakdowns(),
      datasets: demoDatasets(),
      data_date: "—",
      official_provinces: [],
      province_scope: {
        official_control_line: false,
        missing_official_hint: "演示模式：未连接后端，暂无本省溯源数据。",
      },
      sources: { files: false, links: [] },
      health: {
        available: false,
        cross_check: { checked: 0, warnings: 0 },
        control_line_violations: 0,
        seed: { ok: false },
      },
      caveat: "演示模式：数据血缘为示意，连接后端查看真实溯源。",
    };
  }
  if (method === "GET" && path === "/api/data-coverage") {
    // 结构与 coverage-drawer 消费对齐（summary/matrix/provinces/gap_reason_labels）。
    return {
      ok: true,
      data_source: "demo",
      summary: { control_line_pct: 0, rank_table_pct: 0 },
      data_date: "—",
      matrix: [],
      provinces: [],
      gap_reason_labels: {},
      caveat: "演示模式：数据覆盖度为示意，连接后端查看真实覆盖。",
    };
  }
  // 其余接口演示模式暂不覆盖。
  return undefined;
}

// G3a 军校图谱演示样例（静态官方名单，离线可用）。真源见后端 military_registry.json。
function demoMilitaryGraph(): unknown {
  const S = "https://gaokao.chsi.com.cn/gkzt/jxzs";
  const mk = (name: string, city: string, opt: any = {}) => ({
    name, code: opt.code || "", city, is_985: !!opt.is_985, is_211: !!opt.is_211,
    aliases: opt.aliases || [], note: opt.note || "",
    detail_url: opt.detail_url || "", source_url: S,
  });
  const groups = [
    { key: "cmc", label: "军委直属", count: 1, military: [mk("国防科技大学", "长沙", { code: "MIL_NUDT", is_985: true, is_211: true, aliases: ["国防科学技术大学", "国防科大"] })] },
    { key: "army", label: "陆军", count: 5, military: [
      mk("陆军工程大学", "南京"), mk("陆军兵种大学", "合肥", { note: "2026 新组建院校" }),
      mk("陆军军医大学", "重庆", { aliases: ["第三军医大学"] }), mk("陆军步兵学院", "南昌"),
      mk("陆军防化学院", "北京", { note: "防化岗位体检标准" })] },
    { key: "navy", label: "海军", count: 5, military: [
      mk("海军工程大学", "武汉"), mk("海军军医大学", "上海", { is_211: true, aliases: ["第二军医大学"] }),
      mk("海军大连舰艇学院", "大连"), mk("海军潜艇学院", "青岛"), mk("海军航空大学", "烟台")] },
    { key: "airforce", label: "空军", count: 4, military: [
      mk("空军工程大学", "西安"), mk("空军军医大学", "西安", { is_211: true, aliases: ["第四军医大学"] }),
      mk("空军航空大学", "长春"), mk("空军预警学院", "武汉")] },
    { key: "rocket", label: "火箭军", count: 1, military: [mk("火箭军工程大学", "西安")] },
    { key: "space", label: "军事航天部队", count: 1, military: [mk("军事航天部队航天工程大学", "北京", { aliases: ["航天工程大学"] })] },
    { key: "cyber", label: "网络空间部队", count: 1, military: [mk("网络空间部队信息工程大学", "郑州", { aliases: ["信息工程大学"], note: "部分专业需特殊政治考核" })] },
    { key: "info", label: "信息支援部队", count: 1, military: [mk("信息支援部队工程大学", "武汉", { note: "2026 新组建院校" })] },
    { key: "logistics", label: "联勤保障部队", count: 1, military: [mk("联勤保障部队工程大学", "重庆", { note: "2026 新组建院校" })] },
    { key: "pap", label: "武警部队", count: 2, military: [mk("武警工程大学", "西安"), mk("武警警官学院", "成都")] },
  ];
  return {
    ok: true, total: 22, data_date: "2026", source_org: "教育部阳光高考平台",
    source_tier: "official_transcribed", registry_url: S, wechat_authority: "军校招生（军委机关权威发布公众号）",
    cross_checks: [
      { org: "教育部阳光高考平台", url: S },
      { org: "辽宁招生考试之窗·2026军队院校招生报考指南", url: "https://gaokao.chsi.com.cn/gkxx/zc/ss/202606/20260616/2293812427.html" },
      { org: "微信公众号「军校招生」", url: "" },
    ],
    qualification_note: "军校在提前批录取，需通过政治审查、体检、面试并满足年龄等条件；位次仅供参考，不能据此断言可录取。",
    requirements: ["政审", "体检", "面试", "年龄限制"], batch: "提前批",
    with_source: 22, groups, note: "演示数据",
  };
}

// F1 公安院校图谱演示样例（离线可用）。真源见后端 police_registry.json。
function demoPoliceGraph(): unknown {
  const mk = (code: string, name: string, province: string, opt: any = {}) => ({
    code, name, province, city: opt.city || "", belong: opt.belong || "",
    supervisor_category: "公安部", police_type: opt.type || "公安", level: opt.level || "本科",
    aliases: opt.aliases || [], website: opt.website || "", website_grade: opt.website ? "official" : "estimated",
    links: opt.website ? [{ kind: "home", url: opt.website, official: true }] : [], note: opt.note || "",
  });
  return {
    ok: true, total: 53, police_count: 36, justice_count: 17, data_date: "2026",
    source_org: "教育部全国高等学校名单 + 公安部公安院校目录", source_tier: "official_transcribed",
    qualification_note: "公安类院校在提前批录取，需政审、体检、体能测试；位次仅供参考。",
    requirements: ["政审", "体检", "体能测试", "面试"], batch: "提前批",
    groups: [
      { key: "police", label: "公安类（公安联考）", count: 36, military: [
        mk("4111010041", "中国人民公安大学", "北京", { city: "北京", belong: "公安部", website: "https://www.ppsuc.edu.cn", note: "双一流" }),
        mk("4113011105", "中国人民警察大学", "河北", { city: "廊坊", belong: "公安部", website: "https://www.cppu.edu.cn" }),
        mk("4121010175", "中国刑事警察学院", "辽宁", { city: "沈阳", belong: "公安部", website: "https://www.cipuc.edu.cn" }),
        mk("4132012213", "南京警察学院", "江苏", { city: "南京", belong: "公安部", website: "https://www.njpu.edu.cn", aliases: ["南京森林警察学院"] }),
        mk("4141012735", "郑州警察学院", "河南", { city: "郑州", belong: "公安部", aliases: ["铁道警察学院"] }),
        mk("4146014944", "海南警察学院", "海南", { city: "海口", belong: "海南省公安厅", website: "https://www.hipolice.edu.cn", note: "2025 新设" }),
      ] },
      { key: "justice", label: "司法类（司法联考）", count: 17, military: [
        mk("4113011903", "中央司法警官学院", "河北", { city: "保定", belong: "司法部", type: "司法" }),
      ] },
    ],
    caveat: "只有公安学类/公安技术类公安专业可参加公安联考；司法类对口司法行政系统。位次仅供参考。",
    note: "演示数据（仅列部分院校）",
  };
}
