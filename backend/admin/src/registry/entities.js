// 实体 UI 配置（跟代码版本管理，不入库）。
// 与后端 services/entity_registry.py 的 ENTITIES 一一对应。
// 加一个可管理实体 = 这里加一段配置 + 后端注册表加一条，不写新页面。

export const ENTITY_UI = {
  university: {
    columns: [
      { field: 'name', label: '院校名称', minWidth: 200 },
      { field: 'province', label: '省份', width: 90 },
      { field: 'city', label: '城市', width: 110 },
      { field: 'level', label: '层次', width: 80 },
      { field: 'supervisor_category', label: '主管类别', width: 110 },
      { field: 'website', label: '官网', minWidth: 180, renderer: 'link' },
      { field: 'data_source', label: '来源', width: 100, renderer: 'provenance' },
    ],
    filters: [
      { field: 'q', label: '搜索校名', type: 'input' },
      { field: 'province', label: '省份', type: 'select', options: 'provinces' },
    ],
    actions: ['view', 'trace'],
  },
  major: {
    columns: [
      { field: 'name', label: '专业', minWidth: 180 },
      { field: 'codes', label: '官方代码', width: 150, renderer: 'codes' },
      { field: 'mapping_type', label: '映射类型', width: 120 },
      { field: 'needs_verification', label: '待核', width: 90, renderer: 'bool' },
    ],
    filters: [
      { field: 'q', label: '搜索专业', type: 'input' },
    ],
    actions: ['view', 'edit', 'verify', 'trace'],
  },
  school_line: {
    columns: [
      { field: 'year', label: '年份', width: 90 },
      { field: 'rows', label: '行数', width: 100 },
      { field: 'schools', label: '院校数', width: 100 },
      { field: 'data_source', label: '来源', width: 110, renderer: 'provenance' },
    ],
    filters: [],
    actions: ['view', 'trace'],
  },
  control_line: {
    columns: [
      { field: 'year', label: '年份', width: 90 },
      { field: 'province', label: '省份', width: 100 },
      { field: 'subject', label: '科类', width: 100 },
      { field: 'tier', label: '批次', width: 130 },
      { field: 'line', label: '线型', minWidth: 160 },
      { field: 'score', label: '分数', width: 90 },
      { field: 'data_source', label: '来源', width: 110, renderer: 'provenance' },
    ],
    filters: [
      { field: 'q', label: '搜索', type: 'input' },
      { field: 'year', label: '年份', type: 'input' },
    ],
    actions: ['view', 'trace'],
  },
  military_claim: {
    columns: [
      { field: 'name', label: '院校', minWidth: 170 },
      { field: 'code', label: '代码', width: 120 },
      { field: 'field', label: '字段', width: 110 },
      { field: 'value', label: '值', minWidth: 160 },
      { field: 'tier', label: '级别', width: 110, renderer: 'provenance' },
      { field: 'official_claim', label: '官方', width: 80, renderer: 'bool' },
    ],
    filters: [
      { field: 'q', label: '搜索', type: 'input' },
      { field: 'code', label: '军校代码', type: 'input' },
    ],
    actions: ['view', 'edit', 'trace'],
  },
  // ---- B2 新增 14 个对象：配置驱动，不写新页面 ----
  opinion: {
    columns: [
      { field: 'name', label: '专业', minWidth: 170 },
      { field: 'cat', label: '大类', width: 110 },
      { field: 'view', label: '观点方向', width: 100 },
      { field: 'evidence_grade', label: '证据等级', width: 100, renderer: 'provenance' },
      { field: 'reviewed_at', label: '复核', width: 100 },
      { field: 'expires_at', label: '到期', width: 100 },
    ],
    filters: [{ field: 'q', label: '搜索专业', type: 'input' }, { field: 'cat', label: '大类', type: 'input' }],
    actions: ['view', 'edit', 'verify', 'trace'],
    tabs: [{ key: 'base', label: '观点正文' }, { key: 'evd', label: '证据来源' }, { key: 'log', label: '复核历史' }],
  },
  diagnose: {
    columns: [
      { field: 'id', label: '题目', width: 120 },
      { field: 'label', label: '题干', minWidth: 180 },
      { field: 'type', label: '类型', width: 90 },
      { field: 'options', label: '选项', minWidth: 160, renderer: 'list' },
    ],
    filters: [{ field: 'q', label: '搜索题目', type: 'input' }],
    actions: ['view', 'edit', 'trace'],
    tabs: [{ key: 'base', label: '题目配置' }, { key: 'opt', label: '选项与结果' }, { key: 'log', label: '版本历史' }],
  },
  resource: {
    columns: [
      { field: 'name', label: '资源', minWidth: 200 },
      { field: 'cat', label: '分类', width: 110 },
      { field: 'lic', label: '许可', width: 120, renderer: 'provenance' },
      { field: 'desc', label: '描述', minWidth: 220 },
    ],
    filters: [{ field: 'q', label: '搜索资源', type: 'input' }],
    actions: ['view', 'edit', 'trace'],
    tabs: [{ key: 'base', label: '基本信息' }, { key: 'link', label: '外链核验' }, { key: 'log', label: '变更历史' }],
  },
  content_source: {
    columns: [
      { field: 'field', label: '字段', width: 160 },
      { field: 'value', label: '值', minWidth: 300 },
      { field: 'data_source', label: '来源', width: 100, renderer: 'provenance' },
    ],
    filters: [],
    actions: ['view', 'edit', 'trace'],
    tabs: [{ key: 'base', label: '治理字段' }, { key: 'log', label: '版本历史' }],
  },
  police: {
    columns: [
      { field: 'name', label: '院校', minWidth: 180 },
      { field: 'code', label: '代码', width: 120 },
      { field: 'type', label: '类别', width: 90 },
      { field: 'org', label: '主管', width: 110 },
      { field: 'level', label: '层次', width: 90 },
    ],
    filters: [{ field: 'q', label: '搜索院校', type: 'input' }, { field: 'type', label: '类别', type: 'input' }],
    actions: ['view', 'trace'],
    tabs: [{ key: 'base', label: '基本信息' }, { key: 'field', label: '核心字段' }, { key: 'log', label: '变更历史' }],
  },
  employment: {
    columns: [
      { field: 'major', label: '专业', minWidth: 180 },
      { field: 'family', label: '职业族', width: 130 },
      { field: 'jobs_n', label: '岗位数', width: 90 },
      { field: 'data_source', label: '来源', width: 110, renderer: 'provenance' },
    ],
    filters: [{ field: 'q', label: '搜索专业', type: 'input' }],
    actions: ['view', 'trace'],
    tabs: [{ key: 'base', label: '基本信息' }, { key: 'job', label: '岗位映射' }, { key: 'log', label: '变更历史' }],
  },
  civil: {
    columns: [
      { field: 'exam', label: '考试', width: 90 },
      { field: 'year', label: '年份', width: 80 },
      { field: 'positions', label: '岗位', width: 90 },
      { field: 'recruits', label: '招录', width: 100 },
      { field: 'data_source', label: '来源', width: 100, renderer: 'provenance' },
    ],
    filters: [{ field: 'q', label: '搜索', type: 'input' }],
    actions: ['view', 'trace'],
    tabs: [{ key: 'base', label: '基本信息' }, { key: 'rank', label: '易考排行' }, { key: 'log', label: '变更历史' }],
  },
  exam_authority: {
    columns: [
      { field: 'province', label: '省份', width: 100 },
      { field: 'authority', label: '机构', minWidth: 180 },
      { field: 'home', label: '官网', minWidth: 200, renderer: 'link' },
      { field: 'data_source', label: '来源', width: 100, renderer: 'provenance' },
    ],
    filters: [{ field: 'q', label: '搜索省份/机构', type: 'input' }],
    actions: ['view', 'edit', 'trace'],
    tabs: [{ key: 'base', label: '基本信息' }, { key: 'cap', label: '可采能力' }, { key: 'log', label: '核验记录' }],
  },
  volunteer: {
    columns: [
      { field: 'province', label: '省份', width: 100 },
      { field: 'mode', label: '模式', width: 130 },
      { field: 'undergrad', label: '本科批', width: 90 },
      { field: 'junior', label: '专科批', width: 90 },
      { field: 'data_source', label: '来源', width: 100, renderer: 'provenance' },
    ],
    filters: [{ field: 'q', label: '搜索省份', type: 'input' }],
    actions: ['view', 'edit', 'trace'],
    tabs: [{ key: 'base', label: '基本信息' }, { key: 'suggest', label: '冲稳保建议' }, { key: 'log', label: '变更历史' }],
  },
  major_group: {
    columns: [
      { field: 'province', label: '省份', width: 100 },
      { field: 'mode', label: '选科模式', width: 110 },
      { field: 'groups', label: '覆盖院校数', width: 110 },
      { field: 'data_source', label: '来源', width: 100, renderer: 'provenance' },
    ],
    filters: [{ field: 'q', label: '搜索省份', type: 'input' }],
    actions: ['view', 'trace'],
    tabs: [{ key: 'base', label: '规则口径' }, { key: 'groups', label: '专业组明细' }, { key: 'log', label: '变更历史' }],
  },
  equiv: {
    columns: [
      { field: 'province', label: '省份', width: 100 },
      { field: 'years', label: '换算年', width: 130 },
      { field: 'data_source', label: '口径', width: 110, renderer: 'provenance' },
    ],
    filters: [{ field: 'q', label: '搜索省份', type: 'input' }],
    actions: ['view', 'trace'],
    tabs: [{ key: 'base', label: '规则口径' }, { key: 'curve', label: '换算曲线' }, { key: 'log', label: '变更历史' }],
  },
  glossary: {
    columns: [
      { field: 'id', label: '节点', width: 120 },
      { field: 'term', label: '术语', minWidth: 140 },
      { field: 'category', label: '分类', width: 110, renderer: 'provenance' },
      { field: 'definition', label: '释义', minWidth: 260 },
    ],
    filters: [{ field: 'q', label: '搜索术语', type: 'input' }],
    actions: ['view', 'trace'],
    tabs: [{ key: 'base', label: '节点信息' }, { key: 'edge', label: '关联边' }, { key: 'log', label: '变更历史' }],
  },
  school_graph: {
    columns: [
      { field: 'key', label: '口径', width: 110 },
      { field: 'name', label: '名称', minWidth: 150 },
      { field: 'count', label: '覆盖', width: 90 },
      { field: 'data_source', label: '性质', width: 110, renderer: 'provenance' },
    ],
    filters: [{ field: 'q', label: '搜索口径', type: 'input' }],
    actions: ['view', 'trace'],
    tabs: [{ key: 'base', label: '口径信息' }, { key: 'tier', label: '分层明细' }, { key: 'log', label: '变更历史' }],
  },
  rank: {
    columns: [
      { field: 'year', label: '年份', width: 90 },
      { field: 'provinces', label: '省份数', width: 100 },
      { field: 'data_source', label: '来源', width: 110, renderer: 'provenance' },
    ],
    filters: [{ field: 'q', label: '搜索年份', type: 'input' }],
    actions: ['view', 'trace'],
    tabs: [{ key: 'base', label: '基本信息' }, { key: 'segs', label: '分段明细' }, { key: 'log', label: '同步记录' }],
  },
};

export const ACTION_LABEL = {
  view: '查看', edit: '编辑', verify: '核验', trace: '溯源', delete: '删除',
};

// 具体选项值（由 useEntities 从 /meta 或静态补齐）
export const FILTER_OPTIONS = {
  provinces: [], // 由外部注入
};
