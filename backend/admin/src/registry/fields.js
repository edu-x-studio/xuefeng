// 字段字典：详情抽屉、关联行查看、编辑表单共用同一份中文名与控件定义。
// 与 entities.js 的分工：entities.js 管「列表列 + 筛选」，本文件管「单条记录的字段」。
//
// 门禁 tests/test_g11_ui3_fields.py 用真实接口返回的字段名核验覆盖度：
// 详情里冒出一个没登记中文名的字段就会红——避免界面又出现 school_code 这类原始键名。

// [字段名, 中文名, 类型?]
// 类型缺省按值自动判断；显式：bool / list / url / time / json / long
export const ENTITY_FIELDS = {
  university: [
    ['name', '院校名称'], ['code', '标识码'], ['short', '简称'],
    ['province', '省份'], ['city', '城市'], ['level', '层次'], ['nature', '办学性质'],
    ['category', '门类'], ['belong', '主管部门'], ['supervisor_category', '主管类别'],
    ['is_985', '985'], ['is_211', '211'], ['is_dfc', '双一流'],
    ['is_military', '军校'], ['identity_type', '身份类型'],
    ['is_police', '公安院校'], ['police_type', '公安类别'],
    ['in_national_list', '在教育部名单'], ['in_elite_list', '在精英池'], ['in_general_pool', '在普通池'],
    ['aliases', '旧名 / 别名', 'list'], ['website', '官网', 'url'], ['links', '相关链接', 'json'],
    ['website_source', '官网来源'], ['website_sha256', '官网快照指纹'], ['website_verified_at', '官网核验时间', 'time'],
  ],
  major: [
    ['name', '专业'], ['codes', '官方专业代码', 'list'], ['mapping_type', '与教育部口径的关系'],
    ['needs_verification', '待核', 'bool'], ['note', '备注', 'long'],
  ],
  school_line: [
    ['year', '年份'], ['rows', '投档记录数'], ['schools', '覆盖院校数'],
    ['data_source', '来源'],
  ],
  control_line: [
    ['year', '年份'], ['province', '省份'], ['subject', '科类'], ['tier', '批次'],
    ['line', '线型'], ['score', '分数'], ['source_url', '来源链接', 'url'], ['data_source', '来源'],
  ],
  military_claim: [
    ['code', '院校代码'], ['name', '院校'], ['field', '字段'], ['value', '值'],
    ['source_id', '证据来源编号'], ['tier', '来源级别'], ['official_claim', '官方口径', 'bool'],
    ['source_url', '来源链接', 'url'], ['data_source', '来源'],
  ],
  opinion: [
    ['name', '专业'], ['cat', '大类'], ['view', '观点方向'], ['tags', '标签', 'list'],
    ['reason', '推荐理由', 'long'], ['bias', '风险与偏差', 'long'], ['verify', '怎么验证', 'long'],
    ['source_year', '观点年份'], ['source_note', '出处说明', 'long'], ['view_source', '观点来源'],
    ['evidence_grade', '证据等级'], ['source_url', '来源链接', 'url'],
    ['reviewed_at', '复核日期', 'time'], ['expires_at', '有效期至', 'time'], ['data_source', '来源'],
  ],
  diagnose: [
    ['id', '题目标识'], ['label', '题干'], ['type', '题型'],
    ['options', '选项', 'list'], ['hint', '填写提示', 'long'],
  ],
  resource: [
    ['name', '资源'], ['cat', '分类'], ['lic', '许可 / 技术栈'], ['meta', '热度'],
    ['desc', '用途说明', 'long'], ['links', '外链', 'json'], ['data_source', '来源'],
  ],
  content_source: [
    ['field', '治理字段'], ['value', '值', 'long'], ['data_source', '来源'],
  ],
  police: [
    ['code', '院校代码'], ['name', '院校'], ['type', '类别'], ['org', '主管'],
    ['level', '层次'], ['note', '备注', 'long'],
  ],
  employment: [
    ['major', '专业'], ['family', '职业族'], ['jobs_n', '岗位数'], ['jobs', '岗位方向', 'json'],
    ['evidence', '证据', 'long'], ['source_year', '年份'], ['data_source', '来源'],
  ],
  civil: [
    ['exam', '考试'], ['year', '年份'], ['positions', '岗位数'], ['recruits', '招录人数'],
    ['applicants', '报名人数'], ['ratio', '竞争比'], ['ease', '难度'], ['source_year', '年份'],
    ['source_url', '来源链接', 'url'], ['note', '备注', 'long'], ['data_source', '来源'],
  ],
  exam_authority: [
    ['province', '省份'], ['authority', '考试院 / 招生机构'], ['home', '官网', 'url'],
    ['data_source', '来源'],
  ],
  volunteer: [
    ['province', '省份'], ['mode', '志愿模式'], ['undergrad', '本科批可填数'],
    ['junior', '专科批可填数'], ['data_source', '来源'],
  ],
  major_group: [
    ['province', '省份'], ['mode', '选科模式'], ['groups', '覆盖院校数'], ['data_source', '来源'],
  ],
  equiv: [
    ['province', '省份'], ['years', '可换算年份', 'list'], ['year_count', '年份数'], ['data_source', '口径'],
  ],
  glossary: [
    ['id', '词条标识'], ['term', '术语'], ['category', '分类'], ['aka', '别称', 'list'],
    ['definition', '释义', 'long'], ['system', '关联系统', 'json'], ['data_source', '来源'],
  ],
  school_graph: [
    ['key', '口径'], ['name', '名称'], ['count', '覆盖数'], ['source_url', '来源链接', 'url'],
    ['data_source', '性质'],
  ],
  rank: [
    ['year', '年份'], ['provinces', '覆盖省份数'], ['segments', '分段明细', 'json'], ['data_source', '来源'],
  ],
};

// 关联数据表列名（详情里各 Tab 的表头）。列名由后端 _relations 给，这里只负责翻译。
export const COL_LABEL = {
  name: '名称', code: '代码', cat: '大类', view: '观点方向', province: '省份',
  year: '年份', score: '分数', rank: '位次', field: '字段',
  source_url: '来源链接', source_tier: '来源级别', action: '动作',
  operator: '操作人', created_at: '时间',
  value: '值', source: '来源', grade: '等级', tier: '来源级别', status: '状态',
};

// 枚举取值 → 业务话。带点号的键优先命中，用于同名但含义不同的字段。
export const VALUE_LABEL = {
  identity_type: {
    national: '教育部名单院校', military: '军校', police: '公安司法院校',
    merged_alias: '更名并入', virtual_group: '虚拟院校组',
  },
  mapping_type: {
    standard: '标准名称', variant: '写法变体', group: '专业组口径', category: '门类汇总',
    special: '特殊专业', vocational: '职业本科', unmapped: '尚未映射',
  },
  view: { recommend: '推荐', caution: '谨慎', avoid: '避坑' },
  data_source: {
    official: '官方', official_transcribed: '官方转录', derived: '派生',
    estimated: '估算', estimated_real: '实测估算', demo: '示例', aggregate: '按年汇总',
    real: '实采', legacy: '历史遗留',
  },
  'opinion.data_source': { A: 'A 级证据', B: 'B 级证据', C: 'C 级证据' },
  'resource.cat': { mind: '思维模型', tool: '工具' },
  'diagnose.type': { select: '单选' },
  'glossary.category': {
    '分数与位次': '分数与位次', '分数线': '分数线', '志愿策略': '志愿策略',
    '批次与科类': '批次与科类', '数据治理': '数据治理', '考试制度': '考试制度',
    '院校与专业': '院校与专业',
  },
};

// 可写实体的编辑控件。字段集合必须与后端 services/entity_write.py 的
// WRITABLE_FIELDS 完全一致（门禁双向校验），多一个就是假控件，少一个就是能力没露出来。
// type：text / long / number / switch / select / list（每行一个）/ json
export const EDIT_SPEC = {
  major: [
    { f: 'codes', l: '官方专业代码', t: 'list', help: '每行一个，如 100501K' },
    {
      f: 'mapping_type', l: '与教育部口径的关系', t: 'select',
      options: [
        ['standard', '标准名称'], ['variant', '写法变体'], ['group', '专业组口径'],
        ['category', '门类汇总'], ['special', '特殊专业'], ['vocational', '职业本科'],
        ['unmapped', '尚未映射'],
      ],
    },
    { f: 'needs_verification', l: '仍需复核', t: 'switch' },
  ],
  military_claim: [
    { f: 'url', l: '来源链接', t: 'text', help: '必须是可点开的官方页面' },
    { f: 'role', l: '本条证据的角色', t: 'text' },
    { f: 'add_link', l: '补充链接', t: 'text' },
    { f: 'winner_source_id', l: '采信的来源编号', t: 'text' },
  ],
  volunteer: [
    {
      f: 'mode', l: '志愿模式', t: 'select',
      options: [['专业+院校', '专业+院校'], ['院校专业组', '院校专业组'], ['旧高考', '旧高考']],
    },
    { f: 'undergrad', l: '本科批可填数', t: 'number' },
    { f: 'junior', l: '专科批可填数', t: 'number' },
  ],
  exam_authority: [
    { f: 'authority', l: '考试院 / 招生机构', t: 'text' },
    { f: 'home', l: '官网', t: 'text', help: 'https:// 开头，留空表示暂未找到' },
  ],
  opinion: [
    { f: 'cat', l: '大类', t: 'text' },
    {
      f: 'view', l: '观点方向', t: 'select',
      options: [['recommend', '推荐'], ['caution', '谨慎'], ['avoid', '避坑']],
    },
    { f: 'reason', l: '推荐理由', t: 'long' },
    { f: 'bias', l: '风险与偏差', t: 'long' },
    { f: 'verify', l: '怎么验证', t: 'long' },
    { f: 'tags', l: '标签', t: 'list', help: '每行一个' },
    { f: 'source_year', l: '观点年份', t: 'number' },
    { f: 'source_note', l: '出处说明', t: 'long' },
    { f: 'view_source', l: '观点来源', t: 'text' },
    {
      f: 'evidence_grade', l: '证据等级', t: 'select',
      options: [['A', 'A（官方/可核验）'], ['B', 'B（公开整理）'], ['C', 'C（推断）']],
    },
    { f: 'source_url', l: '来源链接', t: 'text' },
    { f: 'reviewed_at', l: '复核日期', t: 'text', help: '如 2026-12-09' },
    { f: 'expires_at', l: '有效期至', t: 'text', help: '如 2027-06-30' },
  ],
  diagnose: [
    { f: 'label', l: '题干', t: 'text' },
    {
      f: 'type', l: '题型', t: 'select',
      options: [['select', '单选'], ['multi', '多选'], ['input', '填空']],
    },
    { f: 'hint', l: '填写提示', t: 'text' },
    { f: 'options', l: '选项', t: 'list', help: '每行一个' },
  ],
  resource: [
    { f: 'cat', l: '分类', t: 'select', options: [['mind', '思维模型'], ['tool', '工具']] },
    { f: 'lic', l: '许可 / 技术栈', t: 'text' },
    { f: 'meta', l: '热度', t: 'text' },
    { f: 'desc', l: '用途说明', t: 'long' },
    { f: 'links', l: '外链', t: 'json', help: '[{"t":"GitHub 仓库","u":"https://..."}]' },
  ],
  content_source: [
    { f: 'value', l: '值', t: 'long' },
  ],
};

// 只读实体：说清「为什么不能改、该去哪改」，而不是留一个点不动的按钮。
export const READONLY_NOTE = {
  university:
    '院校名单由教育部年度名单同步生成，直接在页面改会在下次同步时被覆盖。需要修正请随名单更新一并导入。',
  school_line:
    '投档线是逐年逐省导入的结果，按年汇总展示；修改请走「投档线导入」，不要在这里逐行改。',
  control_line: '省控线以省考试院公布的原件为准，由「数据源同步 → 录取基线」写入，如需覆盖请走导入。',
  police: '公安司法院校名单由教育部名单与司法部口径合并生成，页面只读。',
  employment: '就业职业对应关系由专业图谱与公开就业报告整理，页面只读。',
  civil: '考公统计按考试年度汇总自公开招录公告，页面只读。',
  major_group: '专业组是按省选科规则汇总的视图，不落到单条记录，页面只读。',
  equiv: '等位分换算规则来自换算曲线，按省维度汇总，页面只读。',
  glossary: '图谱词条与关联边由图谱数据生成，页面只读。',
  school_graph: '院校图谱口径是统计视图，页面只读。',
  rank: '一分一段按年汇总省份数，明细在「分数线工作台 · 一分一段」查看，页面只读。',
};
