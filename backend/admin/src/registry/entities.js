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
};

export const ACTION_LABEL = {
  view: '查看', edit: '编辑', verify: '核验', trace: '溯源', delete: '删除',
};

// 具体选项值（由 useEntities 从 /meta 或静态补齐）
export const FILTER_OPTIONS = {
  provinces: [], // 由外部注入
};
