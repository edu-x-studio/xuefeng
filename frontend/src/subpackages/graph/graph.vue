<template>
  <wd-config-provider :theme="$theme.mode" :theme-vars="themeVars" :custom-style="$theme.style">
    <view class="page">
      <view class="hero">
        <text class="h1">图谱库</text>
        <text class="sub">专业图谱（观点 + 偏见校正）、学校图谱（层次圈层 × 高校联盟）、术语图谱（领域名词 ↔ 系统落点）三者合一。</text>
      </view>

      <view class="seg">
        <view v-for="s in segs" :key="s.key" class="seg-item" :class="{ on: view === s.key }"
              @click="view = s.key">
          <text class="seg-text">{{ s.name }}</text>
        </view>
      </view>

      <!-- ---------------- 专业图谱 ---------------- -->
      <block v-if="view === 'major'">
        <wd-search v-model="kw" placeholder="搜索专业名 / 标签，如：电气、天坑、考公" hide-cancel />

        <scroll-view class="filters" scroll-x="true">
          <view class="chips">
            <wd-tag v-for="c in cats" :key="c" :type="cur === c ? 'primary' : 'default'"
                    :plain="cur !== c" round @click="setCat(c)">{{ c }}</wd-tag>
          </view>
        </scroll-view>

        <view class="count">共 {{ majors.length }} 个专业</view>

        <view class="grid">
          <view v-for="m in majors" :key="m.name" class="mcard" :class="'view-' + m.view">
            <view class="mhead">
              <text class="mname">{{ m.name }}</text>
              <wd-tag :type="tagType(m.view)" plain>{{ vlabel(m.view) }}</wd-tag>
            </view>
            <text class="mcat">{{ m.cat }}</text>
            <view class="mbody">
              <text class="k">定性观点：</text>
              <text class="t">{{ m.reason }}</text>
            </view>
            <view class="tags">
              <wd-tag v-for="t in m.tags" :key="t" type="default" plain>{{ t }}</wd-tag>
            </view>
            <view class="bias">
              <text class="k">⚖ 偏见校正：</text>
              <text class="t">{{ m.bias }}</text>
            </view>
            <view class="src">
              <text class="src-y">{{ m.source_year }} 年整理</text>
              <text class="src-n">{{ m.source_note }}</text>
            </view>
            <view class="verify" @click="copyVerify(m.verify)">
              <text>🔗 核验口径：{{ shortVerify(m.verify) }}</text>
              <text class="copy">复制</text>
            </view>
            <view class="emp-toggle" @click="toggleEmp(m.name)">
              <text class="k">💼 就业出口（{{ empOf(m.name).length ? empOf(m.name).length + ' 个职业族' : '暂未收录' }}）</text>
              <text class="emp-arrow">{{ empOpen[m.name] ? '收起 ▲' : '展开 ▼' }}</text>
            </view>
            <view v-if="empOpen[m.name]" class="emp-box">
              <block v-if="empOf(m.name).length">
                <view v-for="p in empOf(m.name)" :key="p.family" class="emp-family">
                  <text class="emp-fname">{{ p.family }}</text>
                  <view class="emp-jobs">
                    <wd-tag v-for="j in p.jobs" :key="j" type="default" plain>{{ j }}</wd-tag>
                  </view>
                  <text class="emp-ev">{{ p.evidence }}（{{ p.source_year }} 年整理 · 通用推导）</text>
                </view>
              </block>
              <text v-else class="emp-none">该专业暂未收录出口数据（仅展示已整理映射的专业，不编造）。</text>
            </view>
            <view class="cs-toggle" @click="goCivil(m.name)">
              <text class="k">🏛 考公出口（该专业能报多少岗位）</text>
              <text class="emp-arrow">查看 ›</text>
            </view>
          </view>
        </view>

        <view v-if="!majors.length" class="empty">没有匹配的专业，试试其他关键词。</view>
      </block>

      <!-- ---------------- S2 按就业查（职业族 → 专业） ---------------- -->
      <block v-if="view === 'employment'">
        <view class="emp-note">从职业族反查可对应的专业。<text v-if="empOfficialUniversities > 0">其中 {{ empOfficialPaths }} 条来自 {{ empOfficialUniversities }} 所高校《就业质量报告》原文（标「官方」可点开核验）</text><text v-else>当前为通用职业分类推导，非官方逐专业就业统计。</text></view>
        <scroll-view class="filters" scroll-x="true">
          <view class="chips">
            <wd-tag v-for="f in familyOptions" :key="f" :type="curFamily === f || (!curFamily && f === '全部职业族') ? 'primary' : 'default'"
                    :plain="!(curFamily === f || (!curFamily && f === '全部职业族'))" round
                    @click="curFamily = f === '全部职业族' ? '' : f">{{ f }}</wd-tag>
          </view>
        </scroll-view>
        <view class="count">共 {{ reverseMajors.length }} 个专业{{ !empLoaded ? '（数据加载中或后端未连接）' : '' }}</view>
        <view class="grid">
          <view v-for="m in reverseMajors" :key="m.major" class="rmcard">
            <view class="mhead">
              <text class="mname">{{ m.major }}</text>
              <text v-if="m.hasOfficial" class="emp-official-chip">官方报告</text>
            </view>
            <view class="tags">
              <wd-tag v-for="j in m.jobs" :key="j" :type="j.official ? 'success' : 'default'" plain>{{ j.label }}</wd-tag>
            </view>
            <view v-if="m.officialSource" class="emp-src" @click="open(m.officialSource)">
              {{ m.officialUniversity }} · 查看报告 ↗
            </view>
          </view>
        </view>
        <view v-if="!reverseMajors.length" class="empty">暂无该职业族的专业映射。</view>
      </block>

      <!-- ---------------- 学校图谱 ---------------- -->
      <block v-if="view === 'school'">
        <view class="panel">
          <view class="panel-h">
            <text class="h3">层次圈层</text>
            <text class="rel">985 ⊂ 211 ⊂ 双一流（本图谱标注口径）</text>
          </view>
          <view v-for="t in tiers" :key="t.key" class="tier" @click="pick(t.key)">
            <view class="tier-top">
              <text class="tier-name">{{ t.name }}</text>
              <view class="tier-tags">
                <text class="tag" :class="'tag-' + natClass(t.nature)">{{ t.nature }}</text>
                <text v-if="t.incomplete" class="tag tag-warn">标注不完整</text>
              </view>
            </view>
            <text class="tier-desc">{{ t.desc }}</text>
            <text class="tier-note">{{ t.note }}</text>
            <text class="tier-count">{{ t.count }} 所</text>
          </view>
        </view>

        <scroll-view class="filters" scroll-x="true">
          <view class="chips">
            <wd-tag v-for="g in groups" :key="g.key" :type="curGroup === g.key ? 'primary' : 'default'"
                    :plain="curGroup !== g.key" round @click="curGroup = g.key">{{ g.name }} {{ g.count }}</wd-tag>
          </view>
        </scroll-view>

        <view v-if="activeGroup" class="panel">
          <view class="panel-h">
            <text class="h3">{{ activeGroup.name }}</text>
            <text class="tag" :class="'tag-' + natClass(activeGroup.nature)">{{ activeGroup.nature }}</text>
          </view>
          <text class="p">{{ activeGroup.desc }}</text>
          <text v-if="activeGroup.composition_text" class="p dim">构成：{{ activeGroup.composition_text }}</text>
          <text v-if="activeGroup.source_note" class="p dim">{{ activeGroup.source_note }}</text>
          <view class="acts">
            <wd-button size="small" plain @click="open(activeGroup.source_url || meta.source_url)">
              查看来源 ↗
            </wd-button>
          </view>
        </view>

        <wd-search v-model="skw" placeholder="搜索校名 / 省份 / 主管部门" hide-cancel />

        <scroll-view class="filters" scroll-x="true">
          <view class="chips">
            <wd-tag v-for="p in provinces" :key="p" :type="curProv === p ? 'primary' : 'default'"
                    :plain="curProv !== p" round @click="curProv = p">{{ p }}</wd-tag>
          </view>
        </scroll-view>

        <view class="filter-row">
          <text class="filter-k">主管部门</text>
          <view class="chips">
            <wd-tag v-for="c in supervisorOptions" :key="c" :type="curSupervisor === c ? 'primary' : 'default'"
                    :plain="curSupervisor !== c" round @click="curSupervisor = c">{{ c }}</wd-tag>
          </view>
        </view>

        <view class="count">共 {{ schools.length }} 所院校</view>

        <view class="grid">
          <view v-for="s in schools" :key="s.name" class="scard">
            <view class="shead">
              <text class="sname">{{ s.name }}</text>
              <text class="sloc">{{ s.province }} · {{ s.city }}</text>
            </view>
            <view class="stags">
              <text v-for="g in groupNames(s)" :key="g.key" class="stag" :class="'stag-' + g.cls">{{ g.name }}</text>
            </view>
            <text class="smeta">{{ s.level }} · {{ s.nature }} · {{ s.supervisor }}<text v-if="s.category"> · {{ s.category }}</text></text>
          </view>
        </view>

        <view v-if="!schools.length" class="empty">没有匹配的院校，换个圈层或关键词试试。</view>

        <view class="panel warn">
          <text class="h3">口径提醒</text>
          <text class="p">{{ meta.caveat }}</text>
          <text class="p dim">底表：{{ meta.source }}</text>
          <view class="acts">
            <wd-button size="small" plain @click="open(meta.source_url)">教育部名单 ↗</wd-button>
            <wd-button size="small" plain @click="open(meta.dfc_source_url)">第二轮双一流名单 ↗</wd-button>
          </view>
        </view>
      </block>

      <!-- ---------------- G3a 军校图谱 ---------------- -->
      <block v-if="view === 'military'">
        <view class="mil-hero">
          <text class="mil-count">2026 · {{ milGraph.total || 22 }} 所招生军校</text>
          <text class="mil-src">名单：阳光高考 · 各省考试院 · 军校招生公众号（三源核实）</text>
          <text v-if="milGraph.qualification_note" class="mil-qual">⚠ {{ milGraph.qualification_note }}</text>
        </view>

        <view v-if="milLoading" class="empty">正在加载军校图谱…</view>
        <view v-else-if="!milGraph.groups || !milGraph.groups.length" class="empty">军校图谱暂不可用，稍后再试。</view>

        <view v-for="g in milGraph.groups" :key="g.key" class="mil-group">
          <view class="mil-group-head">
            <text class="mil-group-name">{{ g.label }}</text>
            <text class="mil-group-count">{{ g.count }} 所</text>
          </view>
          <view class="mil-grid">
            <view v-for="m in g.military" :key="m.code" class="mil-card">
              <view class="mil-card-head">
                <text class="mil-name">{{ m.name }}</text>
                <wd-tag v-if="m.is_985" type="danger" plain size="small">985</wd-tag>
                <wd-tag v-else-if="m.is_211" type="warning" plain size="small">211</wd-tag>
              </view>
              <view class="mil-meta">
                <text class="mil-city">{{ m.city }}</text>
                <text v-if="m.aliases && m.aliases.length" class="mil-alias">旧名：{{ m.aliases.join(' / ') }}</text>
              </view>
              <text v-if="m.note" class="mil-note">{{ m.note }}</text>
              <view class="mil-acts">
                <text v-if="m.website_grade" class="mil-link" @click="open(m.website)">院校官网 ↗</text>
                <text v-if="m.detail_url" class="mil-link" @click="open(m.detail_url)">院校详情 ↗</text>
                <text class="mil-link" @click="open(m.source_url)">官方名单 ↗</text>
              </view>
            </view>
          </view>
        </view>

        <view v-if="milGraph.cross_checks && milGraph.cross_checks.length" class="mil-checks">
          <text class="mil-checks-title">核实来源</text>
          <view v-for="(c, i) in milGraph.cross_checks" :key="i" class="mil-check-item">
            <text>{{ c.org }}</text>
            <text v-if="c.url" class="mil-link" @click="open(c.url)">查看 ↗</text>
            <text v-else class="mil-note">（公众号）</text>
          </view>
        </view>
        <!-- M4c 军校录取分（生长军官学员 × 选考科目） -->
        <view class="score-block">
          <text class="score-title">军校录取分查询（生长军官学员）</text>
          <text class="mil-src">按省份 × 年份 × 选考科目；最高/平均/最低/特控线，逐校可点来源</text>
          <view class="score-filters">
            <wd-input v-model="scoreQuery.province" placeholder="省份（如 湖南）" clearable size="small"></wd-input>
            <wd-input v-model="scoreQuery.year" placeholder="年份（如 2026）" clearable size="small"></wd-input>
          </view>
          <view v-if="milScoresLoading" class="empty">正在加载录取分…</view>
          <view v-else-if="!scoreRows.length" class="score-empty">
            <text>暂无经官方转录的录取分数据（当前 {{ milScores.coverage ? milScores.coverage.total : 0 }} 条）。</text>
            <text class="mil-note">官方逐校分数表多为图片/PDF，需人工转录并经存证后才标「官方」；未转录前不臆造分数。可从上方各校「院校详情/官网」入口查当年官方公布值。</text>
          </view>
          <view v-else class="score-table">
            <view v-for="(r, i) in scoreRows" :key="i" class="score-row">
              <text class="score-school">{{ r.code }} · {{ r.province }} {{ r.year }}</text>
              <text class="score-line">{{ r.candidate_type }} · {{ r.subject_combo || '未标注选科' }}</text>
              <text class="score-nums">最高 {{ r.max_score }} / 平均 {{ r.avg_score }} / 最低 {{ r.min_score }} / 特控线 {{ r.control_line }}</text>
              <view class="score-flags">
                <wd-tag v-if="r.official_display" type="success" plain size="small">官方</wd-tag>
                <wd-tag v-else type="warning" plain size="small">参考</wd-tag>
                <wd-tag v-if="r.control_line_check && r.control_line_check.status === 'mismatch'" type="danger" plain size="small">特控线存疑</wd-tag>
              </view>
              <text v-if="r.source_url" class="mil-link" @click="open(r.source_url)">分数来源 ↗</text>
            </view>
          </view>
        </view>
        <text class="mil-disclaimer">军校在提前批录取，须通过政审/体检/面试；位次仅供参考，不构成录取结论。以当年官方公布为准。</text>
      </block>

      <!-- ---------------- F1 公安院校图谱 ---------------- -->
      <block v-if="view === 'police'">
        <view class="mil-hero">
          <text class="mil-count">2026 · {{ polGraph.police_count || 36 }} 所公安 + {{ polGraph.justice_count || 17 }} 所司法</text>
          <text class="mil-src">名单：教育部全国高等学校名单 · 公安部公安院校目录</text>
          <text v-if="polGraph.qualification_note" class="mil-qual">⚠ {{ polGraph.qualification_note }}</text>
        </view>

        <view v-if="polLoading" class="empty">正在加载公安院校图谱…</view>
        <view v-else-if="!polGraph.groups || !polGraph.groups.length" class="empty">公安院校图谱暂不可用，稍后再试。</view>

        <view v-for="g in polGraph.groups" :key="g.key" class="mil-group">
          <view class="mil-group-head">
            <text class="mil-group-name">{{ g.label }}</text>
            <text class="mil-group-count">{{ g.count }} 所</text>
          </view>
          <view class="mil-grid">
            <view v-for="m in g.military" :key="m.code" class="mil-card">
              <view class="mil-card-head">
                <text class="mil-name">{{ m.name }}</text>
                <wd-tag v-if="m.police_type === '司法'" type="warning" plain size="small">司法</wd-tag>
              </view>
              <view class="mil-meta">
                <text class="mil-city">{{ m.province }}{{ m.city ? ' · ' + m.city : '' }}</text>
                <text class="mil-city">{{ m.belong }}</text>
                <text v-if="m.aliases && m.aliases.length" class="mil-alias">旧名：{{ m.aliases.join(' / ') }}</text>
              </view>
              <text v-if="m.note" class="mil-note">{{ m.note }}</text>
              <view class="mil-acts">
                <text v-if="m.website" class="mil-link" @click="open(m.website)">院校官网 ↗</text>
                <text v-if="m.links && m.links.length" class="mil-link" @click="open(m.links[0].url)">官方链接 ↗</text>
              </view>
            </view>
          </view>
        </view>
        <text class="mil-disclaimer">{{ polGraph.caveat }}</text>
      </block>

      <!-- ---------------- 术语图谱 ---------------- -->
      <block v-if="view === 'term'">
        <wd-search v-model="tkw" placeholder="搜索术语 / 别名 / 释义" hide-cancel />

        <scroll-view class="filters" scroll-x="true">
          <view class="chips">
            <wd-tag v-for="c in termCats" :key="c" :type="curTermCat === c ? 'primary' : 'default'"
                    :plain="curTermCat !== c" round @click="curTermCat = c">{{ c }}</wd-tag>
          </view>
        </scroll-view>

        <view class="seg">
          <view v-for="s in termSegs" :key="s.key" class="seg-item" :class="{ on: termView === s.key }"
                @click="termView = s.key">
            <text class="seg-text">{{ s.name }}</text>
          </view>
        </view>

        <!-- 术语 -->
        <template v-if="termView === 'terms'">
          <view class="count">共 {{ filteredTerms.length }} 个术语</view>
          <view class="grid">
            <view v-for="n in filteredTerms" :key="n.id" class="tcard">
              <view class="mhead">
                <text class="mname">{{ n.term }}</text>
                <wd-tag plain>{{ n.category }}</wd-tag>
              </view>
              <text v-if="n.aka && n.aka.length" class="aka">别名：{{ n.aka.join('、') }}</text>
              <text class="mcat">{{ n.definition }}</text>
              <view v-if="n.system" class="sys" @click="toggleSys(n.id)">
                <text class="k">⚙ 系统落点（点击{{ openSys[n.id] ? '收起' : '展开' }}）</text>
                <text v-if="openSys[n.id]" class="sys-body">{{ sysText(n.system) }}</text>
              </view>
            </view>
          </view>
          <view v-if="!filteredTerms.length" class="empty">没有匹配的术语，换个关键词试试。</view>
        </template>

        <!-- 关系网络 -->
        <template v-else>
          <view class="count">共 {{ filteredEdges.length }} 条关系</view>
          <view class="grid">
            <view v-for="(e, i) in filteredEdges" :key="i" class="ecard" @click="jumpTo(e.source)">
              <text class="eterm">{{ termName(e.source) }}</text>
              <text class="erel">{{ e.relation }}</text>
              <text class="eterm">{{ termName(e.target) }}</text>
            </view>
          </view>
          <view v-if="!filteredEdges.length" class="empty">没有匹配的关系。</view>
        </template>
      </block>
    </view>
    <wd-toast />
  </wd-config-provider>
</template>

<script setup lang="ts">
import { ref, computed, reactive } from "vue";
import { onLoad } from "@dcloudio/uni-app";
import { useToast } from "wot-design-uni";
import { CATS, VIEW_LABEL, ensureContent } from "@/utils/content";
import { themeVars } from "@/utils/theme";
import { api } from "@/utils/api";

const toast = useToast();

// P1 分包瘦身：SCHOOL_GRAPH / GLOSSARY / MAJORS 等大体积数据按需懒加载（见 onLoad），
// 不进主包初始体积。以下用 ref 承接，确保 ensureContent() 后响应式刷新（computed 依赖这些 ref）。
const meta = ref<Record<string, any>>({});
const tiers = ref<any[]>([]);
const leagues = ref<any[]>([]);
const allSchools = ref<any[]>([]);
const MAJORS_DATA = ref<any[]>([]);
const glossaryNodes = ref<any[]>([]);
const glossaryEdges = ref<any[]>([]);
const termCatData = ref<any[]>([]);
// G3a 军校图谱
const milGraph = ref<Record<string, any>>({});
const milLoading = ref(false);
// M4c 军校录取分（生长军官学员）
const milScores = ref<Record<string, any>>({});
const milScoresLoading = ref(false);
const scoreQuery = reactive({ year: "", province: "" });
const scoreRows = computed(() => {
  let rows = milScores.value.rows || [];
  if (scoreQuery.year) rows = rows.filter((r: any) => String(r.year) === String(scoreQuery.year));
  if (scoreQuery.province) rows = rows.filter((r: any) => r.province === scoreQuery.province);
  return rows;
});
// F1 公安院校图谱
const polGraph = ref<Record<string, any>>({});
const polLoading = ref(false);

const segs = [
  { key: "major", name: "专业图谱" },
  { key: "employment", name: "按就业查" },
  { key: "school", name: "学校图谱" },
  { key: "military", name: "军校图谱" },
  { key: "police", name: "公安院校" },
  { key: "term", name: "术语图谱" },
];
const view = ref("major");

/* ---------- 专业图谱 ---------- */
const cats = ["全部", ...CATS];
const cur = ref("全部");
const kw = ref("");
const majors = computed(() =>
  MAJORS_DATA.value.filter(
    (m) =>
      (cur.value === "全部" || m.cat === cur.value) &&
      (!kw.value || (m.name + m.tags.join("") + m.reason).includes(kw.value))
  )
);
function setCat(c: any) { cur.value = c; }
function vlabel(v: any) { return (VIEW_LABEL as any)[v]; }
function tagType(v: any) { return ({ recommend: "success", caution: "warning", avoid: "danger" } as any)[v] || "default"; }
function shortVerify(s: any) { return s.length > 32 ? s.slice(0, 32) + "…" : s; }
function copyVerify(s: any) {
  uni.setClipboardData({
    data: s,
    success: () => toast.show("核验口径已复制"),
  });
}

/* ---------- S2 查就业：专业 → 职业族 → 岗位 ---------- */
// major → 该专业的职业族/岗位路径数组（一次加载全量映射建 map，避免 N+1 请求）
const empMap = ref<Record<string, any[]>>({});
const empOpen = reactive<Record<string, boolean>>({});      // 卡片展开态：major -> bool
const empLoaded = ref(false);
function toggleEmp(name: string) { empOpen[name] = !empOpen[name]; }
function empOf(name: string): any[] { return empMap.value[name] || []; }
// S3 考公出口：带专业名跳到查考公页
function goCivil(name: string) {
  uni.navigateTo({ url: "/subpackages/civilService/civilService?major=" + encodeURIComponent(name) });
}

// 反向查：职业族 → 专业清单（本地从全量映射反推，无需额外请求）
const empFamilies = ref<{ family: string; major_count: number }[]>([]);
const empOfficialPaths = ref(0);
const empOfficialUniversities = ref(0);
const curFamily = ref("");
const familyOptions = computed(() => ["全部职业族", ...empFamilies.value.map((f) => f.family)]);
const reverseMajors = computed(() => {
  const paths = Object.values(empMap.value).flat();
  const filtered = curFamily.value && curFamily.value !== "全部职业族"
    ? paths.filter((p) => p.family === curFamily.value)
    : paths;
  // P5：岗位带官方标记；同 major 保留一条官方来源供点击核验
  const map = new Map<string, Map<string, { label: string; official: boolean }>>();
  const sources = new Map<string, { url: string; university: string }>();
  for (const p of filtered) {
    if (!map.has(p.major)) map.set(p.major, new Map());
    const isOfficial = p.data_source === "official" && !!p.source_url;
    p.jobs.forEach((j: string) => {
      const key = j + (isOfficial ? "#o" : "");
      map.get(p.major)!.set(key, { label: j, official: isOfficial });
    });
    if (isOfficial && !sources.has(p.major)) {
      sources.set(p.major, { url: p.source_url, university: p.university || p.source_org || "高校" });
    }
  }
  return Array.from(map, ([major, jobs]) => {
    const src = sources.get(major);
    return {
      major,
      jobs: Array.from(jobs.values()),
      hasOfficial: !!src,
      officialSource: src?.url || "",
      officialUniversity: src?.university || "",
    };
  }).sort((a, b) => a.major.localeCompare(b.major, "zh"));
});

async function loadEmployment() {
  try {
    const r: any = await api.employmentPaths();
    if (r && r.ok) {
      const map: Record<string, any[]> = {};
      for (const p of r.paths || []) {
        if (!map[p.major]) map[p.major] = [];
        map[p.major].push(p);
      }
      empMap.value = map;
      empOfficialPaths.value = Number(r.official_count || 0);
      empOfficialUniversities.value = Number(r.official_universities || 0);
      // 职业族计数
      const fc: Record<string, number> = {};
      for (const p of r.paths || []) fc[p.family] = (fc[p.family] || 0) + 1;
      // 这里 major_count 用「有多少专业」而非路径数，改用 majors 去重
      const famSet: Record<string, Set<string>> = {};
      for (const p of r.paths || []) {
        if (!famSet[p.family]) famSet[p.family] = new Set();
        famSet[p.family].add(p.major);
      }
      empFamilies.value = Object.keys(fc)
        .map((f) => ({ family: f, major_count: famSet[f].size }))
        .sort((a, b) => b.major_count - a.major_count || a.family.localeCompare(b.family, "zh"));
      empLoaded.value = true;
    }
  } catch (e) {
    // 后端未连接时静默降级：图谱主体不受影响，就业出口区显示「暂未收录」
    empLoaded.value = false;
  }
}

/* ---------- G3a 军校图谱 ---------- */
async function loadMilitary() {
  milLoading.value = true;
  try {
    const r: any = await api.militaryGraph();
    if (r && r.ok) milGraph.value = r;
  } catch (e) {
    // 后端未连接时静默降级：演示模式有离线样例，真未连接则显示不可用提示
    milGraph.value = {};
  } finally {
    milLoading.value = false;
  }
}

/* ---------- M4c 军校录取分 ---------- */
async function loadMilitaryScores() {
  milScoresLoading.value = true;
  try {
    const r: any = await api.militaryScores();
    if (r && r.ok) milScores.value = r;
  } catch (e) {
    milScores.value = {};
  } finally {
    milScoresLoading.value = false;
  }
}

/* ---------- F1 公安院校图谱 ---------- */
async function loadPolice() {
  polLoading.value = true;
  try {
    const r: any = await api.policeGraph();
    if (r && r.ok) polGraph.value = r;
  } catch (e) {
    polGraph.value = {};
  } finally {
    polLoading.value = false;
  }
}

/* ---------- 学校图谱 ---------- */
const curGroup = ref("all");
const curProv = ref("全部省份");
const curSupervisor = ref("全部");
const skw = ref("");
// 主管部门类别（对齐后端 data_contract.SUPERVISOR_CATEGORIES；图1口径）
function supCategory(s: any): string {
  const b = String(s.supervisor || "");
  if (/军委|解放军|武警部队|军队|部队/.test(b)) return "军校";
  if (b.includes("公安")) return "公安部";
  if (b.includes("司法")) return "司法部";
  if (b === "教育部" || b.includes("教育部直属")) return "教育部";
  if (b.includes("部")) return "其他部委";
  return "地方";
}
const supervisorOptions = computed(() =>
  ["全部", "教育部", "其他部委", "地方", "军校"]
);

const groupIndex = computed(() => {
  const map: Record<string, any> = {};
  tiers.value.forEach((t) => { map[t.key] = { ...t, kind: "tier" }; });
  leagues.value.forEach((l) => { map[l.key] = { ...l, kind: "league" }; });
  return map;
});
const groups = computed(() => [
  { key: "all", name: "全部", count: allSchools.value.length },
  ...tiers.value.map((t) => ({ key: t.key, name: t.name, count: t.count })),
  ...leagues.value.map((l) => ({ key: l.key, name: l.name, count: l.count })),
]);
const activeGroup = computed(() =>
  curGroup.value === "all" ? null : groupIndex.value[curGroup.value] || null
);
const schools = computed(() =>
  allSchools.value.filter(
    (s) =>
      (curGroup.value === "all" || s.groups.indexOf(curGroup.value) >= 0) &&
      (curProv.value === "全部省份" || s.province === curProv.value) &&
      (curSupervisor.value === "全部" || supCategory(s) === curSupervisor.value) &&
      (!skw.value ||
        (s.name + s.province + s.city + s.supervisor + s.category).indexOf(skw.value) >= 0)
  )
);
const provinces = computed(() => {
  const set: any[] = [];
  schools.value.forEach((s) => { if (s.province && set.indexOf(s.province) < 0) set.push(s.province); });
  return ["全部省份", ...set.sort()];
});

function pick(key: any) {
  curGroup.value = key;
  curProv.value = "全部省份";
  curSupervisor.value = "全部";
}
function natClass(nature: any) {
  if (nature === "官方工程" || nature === "官方口径") return "official";
  if (nature === "高校联盟") return "league";
  return "folk";
}
function groupNames(s: any) {
  const out: any[] = [];
  ["985", "211", "dfc"].forEach((k) => {
    if (s.groups.indexOf(k) >= 0) {
      const t = groupIndex.value[k];
      out.push({ key: k, name: k === "dfc" ? "双一流" : t.name.replace(" 工程", ""), cls: "tier" });
    }
  });
  leagues.value.forEach((l) => {
    if (s.groups.indexOf(l.key) >= 0) out.push({ key: l.key, name: l.name, cls: "league" });
  });
  return out;
}
function open(u: any) {
  // #ifdef H5
  window.open(u, "_blank");
  // #endif
  // #ifndef H5
  uni.setClipboardData({ data: u, success: () => toast.show("链接已复制，请在浏览器打开") });
  // #endif
}

/* ---------- 术语图谱 ---------- */
const termCats = computed(() => ["全部", ...termCatData.value]);
const curTermCat = ref("全部");
const tkw = ref("");
const termView = ref("terms");
const termSegs = [
  { key: "terms", name: "术语" },
  { key: "edges", name: "关系网络" },
];
const openSys = reactive<Record<string, any>>({});
const termIndex = computed(() => {
  const m: Record<string, any> = {};
  glossaryNodes.value.forEach((n) => { m[n.id] = n; });
  return m;
});
const filteredTerms = computed(() =>
  glossaryNodes.value.filter(
    (n) =>
      (curTermCat.value === "全部" || n.category === curTermCat.value) &&
      (!tkw.value || (n.term + (n.aka || []).join("") + n.definition).includes(tkw.value))
  )
);
const filteredEdges = computed(() =>
  glossaryEdges.value.filter((e) => {
    const s = termIndex.value[e.source];
    const t = termIndex.value[e.target];
    if (curTermCat.value !== "全部") {
      const okS = s && s.category === curTermCat.value;
      const okT = t && t.category === curTermCat.value;
      if (!okS && !okT) return false;
    }
    if (tkw.value) {
      const hay = (s ? s.term : e.source) + (t ? t.term : e.target) + e.relation;
      if (!hay.includes(tkw.value)) return false;
    }
    return true;
  })
);
function toggleSys(id: any) { openSys[id] = !openSys[id]; }
function sysText(sys: any) {
  if (!sys) return "";
  const parts: any[] = [];
  const push = (k: any, v: any) => { if (v != null) parts.push(k + "：" + (Array.isArray(v) ? v.join("、") : v)); };
  push("表", sys.tables);
  push("文件", sys.files);
  push("字段", sys.fields);
  push("模块", sys.modules);
  push("接口", sys.api);
  push("取值", sys.values);
  push("来源", sys.data_source);
  push("实践", sys.practice);
  push("规则", sys.rule);
  push("工具", sys.tool);
  push("缓解", sys.mitigation);
  push("计数", sys.counts);
  if (sys.note) parts.push("注：" + sys.note);
  return parts.join("；");
}
function termName(id: any) { const n = termIndex.value[id]; return n ? n.term : id; }
function jumpTo(id: any) {
  curTermCat.value = "全部";
  tkw.value = termName(id);
  termView.value = "terms";
}

/* ---------- 懒加载：进入页面后按需拉取大体积内容数据（分包瘦身核心） ---------- */
onLoad(async () => {
  const data = await ensureContent();
  const sg = data.SCHOOL_GRAPH || {};
  meta.value = sg.meta || {};
  tiers.value = sg.tiers || [];
  leagues.value = sg.leagues || [];
  allSchools.value = sg.schools || [];
  const gl = data.GLOSSARY || {};
  glossaryNodes.value = gl.nodes || [];
  glossaryEdges.value = gl.edges || [];
  termCatData.value = (gl.meta && gl.meta.categories) || [];
  MAJORS_DATA.value = data.MAJORS || [];
  // S2：就业出口映射按需加载（失败静默降级，不影响图谱主体）
  loadEmployment();
  // G3a：军校图谱按需加载
  loadMilitary();
  loadMilitaryScores();
  // F1：公安院校图谱按需加载
  loadPolice();
});
</script>

<style scoped>
.page { padding: 24rpx 24rpx 60rpx; }
.hero { padding: 16rpx 8rpx 20rpx; }
.h1 { font-size: 40rpx; font-weight: 700; color: var(--xf-gold); }
.sub { display: block; margin-top: 10rpx; font-size: 24rpx; color: var(--xf-text-3); line-height: 1.6; }

.seg { display: flex; gap: 12rpx; margin-bottom: 18rpx; }
.seg-item {
  flex: 1; text-align: center; padding: 16rpx 0; border-radius: 999rpx;
  background: var(--xf-surface); border: 1px solid var(--xf-line);
}
.seg-item.on { background: var(--xf-gold-soft); border-color: var(--xf-gold); }
.seg-text { font-size: 26rpx; color: var(--xf-text-3); }
.seg-item.on .seg-text { color: var(--xf-gold); font-weight: 600; }

.filters { white-space: nowrap; margin: 18rpx 0 14rpx; }
.chips { display: inline-flex; gap: 12rpx; padding: 2rpx 2rpx 6rpx; }
.filter-row { display: flex; align-items: flex-start; gap: 14rpx; margin: 6rpx 0 14rpx; }
.filter-k { flex: 0 0 auto; font-size: 21rpx; color: var(--xf-text-4); padding-top: 10rpx; }
.count { font-size: 22rpx; color: var(--xf-text-4); margin: 6rpx 0 14rpx; }
.grid { display: flex; flex-direction: column; gap: 20rpx; }
.empty { margin-top: 40rpx; text-align: center; font-size: 24rpx; color: var(--xf-text-4); }

/* 专业卡（沿用原专业图谱样式） */
.mcard { background: var(--xf-surface); border: 1px solid var(--xf-line); border-radius: 0; padding: 22rpx; }
.mhead { display: flex; justify-content: space-between; align-items: center; gap: 12rpx; }
.mname { font-size: 28rpx; font-weight: 600; color: var(--xf-text); }
.mcat { display: block; font-size: 21rpx; color: var(--xf-text-4); margin-top: 6rpx; }
.mbody { margin-top: 14rpx; }
.k { font-size: 23rpx; color: var(--xf-gold); }
.t { font-size: 23rpx; color: var(--xf-text-2); line-height: 1.7; }
.tags { display: flex; flex-wrap: wrap; gap: 10rpx; margin: 14rpx 0; }
.bias { background: var(--xf-bg); border-radius: 0; padding: 14rpx; }
.src { display: flex; justify-content: space-between; margin-top: 14rpx; gap: 12rpx; }
.src-y { font-size: 20rpx; color: var(--xf-text-3); }
.src-n { font-size: 20rpx; color: var(--xf-text-4); flex: 1; text-align: right; }
.verify {
  display: flex; justify-content: space-between; align-items: center; gap: 12rpx;
  margin-top: 14rpx; padding-top: 14rpx; border-top: 1px solid var(--xf-line);
  font-size: 21rpx; color: var(--xf-match);
}
.copy { color: var(--xf-gold); }

/* S2 就业出口（专业卡内展开） */
.emp-toggle {
  display: flex; justify-content: space-between; align-items: center; gap: 12rpx;
  margin-top: 14rpx; padding-top: 14rpx; border-top: 1px solid var(--xf-line);
}
.emp-arrow { font-size: 20rpx; color: var(--xf-gold); }
.emp-box {
  margin-top: 12rpx; background: var(--xf-bg); border-radius: 0; padding: 14rpx;
}
.emp-family { padding: 8rpx 0; }
.emp-family + .emp-family { border-top: 1px solid var(--xf-line); }
.emp-fname { display: block; font-size: 23rpx; font-weight: 600; color: var(--xf-match); margin-bottom: 8rpx; }
.emp-jobs { display: flex; flex-wrap: wrap; gap: 10rpx; }
.emp-ev { display: block; margin-top: 8rpx; font-size: 19rpx; color: var(--xf-text-4); line-height: 1.6; }
.emp-none { font-size: 21rpx; color: var(--xf-text-4); line-height: 1.6; }
.cs-toggle {
  display: flex; justify-content: space-between; align-items: center; gap: 12rpx;
  margin-top: 14rpx; padding-top: 14rpx; border-top: 1px solid var(--xf-line);
}
/* S2 按就业查 */
.emp-note {
  font-size: 21rpx; color: var(--xf-est); line-height: 1.6;
  background: var(--xf-surface); border-left: 4rpx solid var(--xf-gold);
  border-radius: 0; padding: 12rpx 16rpx; margin-bottom: 16rpx;
}
.rmcard { background: var(--xf-surface); border: 1px solid var(--xf-line); border-radius: 0; padding: 18rpx 22rpx; }
.emp-official-chip {
  font-size: 18rpx; color: var(--xf-official); border: 1px solid var(--xf-official);
  padding: 2rpx 10rpx; border-radius: 0; flex-shrink: 0;
}
.emp-src { font-size: 20rpx; color: var(--xf-official); margin-top: 10rpx; }

/* 学校图谱 */
.panel { background: var(--xf-surface); border: 1px solid var(--xf-line); border-radius: 0; padding: 22rpx; margin-bottom: 20rpx; }
.panel.warn { border-color: var(--xf-reach); background: var(--xf-fill-3); }
.panel-h { display: flex; align-items: center; justify-content: space-between; gap: 12rpx; margin-bottom: 12rpx; }
.h3 { font-size: 28rpx; font-weight: 600; color: var(--xf-text); }
.rel { font-size: 20rpx; color: var(--xf-text-4); }
.p { display: block; font-size: 23rpx; color: var(--xf-text-2); line-height: 1.7; }
.p.dim { color: var(--xf-text-3); font-size: 21rpx; margin-top: 8rpx; }

.tier { padding: 16rpx 0; border-top: 1px solid var(--xf-line); }
.tier:first-of-type { border-top: none; }
.tier-top { display: flex; align-items: center; justify-content: space-between; gap: 12rpx; }
.tier-name { font-size: 26rpx; font-weight: 600; color: var(--xf-text); }
.tier-tags { display: flex; gap: 8rpx; }
.tier-desc { display: block; margin-top: 8rpx; font-size: 22rpx; color: var(--xf-est); line-height: 1.65; }
.tier-note { display: block; margin-top: 6rpx; font-size: 20rpx; color: var(--xf-text-4); line-height: 1.6; }
.tier-count { display: block; margin-top: 8rpx; font-size: 22rpx; color: var(--xf-gold); }

.tag { font-size: 19rpx; padding: 3rpx 10rpx; border-radius: 999rpx; border: 1px solid var(--xf-line); color: var(--xf-text-3); }
.tag-official { color: var(--xf-safe); border-color: var(--xf-safe); }
.tag-league { color: var(--xf-match); border-color: var(--xf-match); }
.tag-folk { color: var(--xf-reach); border-color: var(--xf-reach); }
.tag-warn { color: var(--xf-danger); border-color: var(--xf-danger); }

.scard { background: var(--xf-surface); border: 1px solid var(--xf-line); border-radius: 0; padding: 20rpx; }
.shead { display: flex; align-items: baseline; justify-content: space-between; gap: 12rpx; }
.sname { font-size: 27rpx; font-weight: 600; color: var(--xf-text); }
.sloc { font-size: 21rpx; color: var(--xf-text-4); }
.stags { display: flex; flex-wrap: wrap; gap: 8rpx; margin: 12rpx 0; }
.stag { font-size: 19rpx; padding: 3rpx 10rpx; border-radius: 999rpx; }
.stag-tier { background: var(--xf-gold-soft); color: var(--xf-gold); }
.stag-league { background: var(--xf-match-soft); color: var(--xf-match); }
.smeta { font-size: 21rpx; color: var(--xf-text-4); }

.acts { display: flex; flex-wrap: wrap; gap: 12rpx; margin-top: 14rpx; }

/* 术语图谱 */
.tcard { background: var(--xf-surface); border: 1px solid var(--xf-line); border-radius: 0; padding: 22rpx; }
.aka { display: block; margin-top: 8rpx; font-size: 21rpx; color: var(--xf-match); }
.sys { margin-top: 14rpx; padding-top: 14rpx; border-top: 1px solid var(--xf-line); }
.sys .sys-body { display: block; margin-top: 10rpx; font-size: 21rpx; color: var(--xf-est); line-height: 1.7; }
.ecard {
  background: var(--xf-surface); border: 1px solid var(--xf-line); border-radius: 0;
  padding: 18rpx 20rpx; display: flex; flex-direction: column; gap: 8rpx;
}
.eterm { font-size: 25rpx; font-weight: 600; color: var(--xf-text); }
.erel { font-size: 21rpx; color: var(--xf-gold); line-height: 1.6; }

/* 军校图谱 */
.mil-hero { padding: 8rpx 4rpx 18rpx; border-bottom: 1px solid var(--xf-line); margin-bottom: 18rpx; }
.mil-count { font-size: 30rpx; font-weight: 700; color: var(--xf-gold); }
.mil-src { display: block; margin-top: 8rpx; font-size: 21rpx; color: var(--xf-text-3); }
.mil-qual { display: block; margin-top: 10rpx; font-size: 21rpx; color: var(--xf-danger); line-height: 1.6; }
.mil-group { margin-bottom: 22rpx; }
.mil-group-head { display: flex; align-items: baseline; gap: 12rpx; margin-bottom: 12rpx; }
.mil-group-name { font-size: 27rpx; font-weight: 600; color: var(--xf-reach); }
.mil-group-count { font-size: 20rpx; color: var(--xf-text-4); }
.mil-grid { display: flex; flex-direction: column; gap: 12rpx; }
.mil-card { background: var(--xf-surface); border: 1px solid var(--xf-line); padding: 18rpx 20rpx; }
.mil-card-head { display: flex; align-items: center; gap: 10rpx; }
.mil-name { font-size: 26rpx; font-weight: 600; color: var(--xf-text); }
.mil-meta { display: flex; flex-wrap: wrap; gap: 14rpx; margin-top: 8rpx; }
.mil-city { font-size: 21rpx; color: var(--xf-text-3); }
.mil-alias { font-size: 20rpx; color: var(--xf-match); }
.mil-note { display: block; margin-top: 8rpx; font-size: 20rpx; color: var(--xf-est); line-height: 1.5; }
.mil-acts { display: flex; flex-wrap: wrap; gap: 20rpx; margin-top: 12rpx; }
.mil-link { font-size: 21rpx; color: var(--xf-gold); text-decoration: underline; }
.mil-checks { margin-top: 24rpx; padding: 18rpx 20rpx; background: var(--xf-surface); border: 1px solid var(--xf-line); }
.mil-checks-title { display: block; font-size: 24rpx; font-weight: 600; color: var(--xf-gold); margin-bottom: 10rpx; }
.mil-check-item { display: flex; justify-content: space-between; align-items: center; gap: 12rpx; padding: 8rpx 0; font-size: 21rpx; color: var(--xf-text-3); }
/* M4c 军校录取分 */
.score-block { margin-top: 24rpx; padding: 18rpx 20rpx; background: var(--xf-surface); border: 1px solid var(--xf-line); }
.score-title { display: block; font-size: 26rpx; font-weight: 600; color: var(--xf-gold); margin-bottom: 8rpx; }
.score-filters { display: flex; gap: 14rpx; margin: 12rpx 0; }
.score-empty { display: flex; flex-direction: column; gap: 8rpx; padding: 16rpx 0; font-size: 22rpx; color: var(--xf-text-3); line-height: 1.5; }
.score-table { margin-top: 8rpx; }
.score-row { display: flex; flex-direction: column; gap: 6rpx; padding: 14rpx 0; border-bottom: 1px solid var(--xf-line); }
.score-school { font-size: 23rpx; font-weight: 600; color: var(--xf-text-1); }
.score-line { font-size: 21rpx; color: var(--xf-text-3); }
.score-nums { font-size: 22rpx; color: var(--xf-text-2); }
.score-flags { display: flex; gap: 10rpx; }
.mil-disclaimer { display: block; margin-top: 18rpx; font-size: 20rpx; color: var(--xf-text-4); line-height: 1.6; }
</style>
