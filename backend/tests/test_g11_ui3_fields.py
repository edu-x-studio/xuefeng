"""G11-UI3 门禁：字段中文名、编辑控件与后端可写字段的一致性（真实接口 + 静态解析）。

背景：界面长期「能点但看不懂」——
- 详情抽屉直接打印 row 的原始键（school_code / official_transcribed）；
- 编辑弹窗只有一个 JSON 文本框，运营不知道要填什么；
- 关联行「查看」弹的是 JSON 原文。

UI-3 引入 `admin/src/registry/fields.js`（字段中文名 + 控件定义）。本门禁做四件事：

1. 真调 ER.detail，把每行字段与关联表列名跟 fields.js 对账 —— 少写一个就红；
2. EDIT_SPEC 与 services/entity_write.py 的 WRITABLE_FIELDS 双向相等 ——
   多一个字段是假控件（后端会忽略），少一个是能力没露出来；
3. 只有声明了 edit/verify 的实体才允许出现编辑规格，反之必须有；
4. 不可写实体必须给出只读原因（READONLY_NOTE），不能只留一个点不动的按钮。

字段名对不上是本门禁唯一价值所在，所以第 1 条用真实数据算，不靠手抄清单。
"""

from __future__ import annotations

import os
import re

os.environ.setdefault("XUEFENG_DB_PATH", "/tmp/xf_test.db")

from services import entity_registry as ER
from services import entity_write as EW

ADMIN_SRC = os.path.join(os.path.dirname(__file__), "..", "admin", "src")
FIELDS_JS = os.path.join(ADMIN_SRC, "registry", "fields.js")
EDITOR_JS = os.path.join(ADMIN_SRC, "components", "EntityEditor.js")

ALLOWED_TYPES = {"text", "long", "number", "switch", "select", "list", "json"}


def _read(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


def _block(text: str, name: str) -> str:
    """取出 `export const NAME = { ... };` 的正文（按缩进 0 的花括号收尾）。"""
    m = re.search(rf"export const {name} = \{{(.*?)\n\}};", text, re.S)
    assert m, f"fields.js 里找不到 {name}"
    return m.group(1)


def _entity_fields(text: str) -> dict[str, list[str]]:
    """解析 ENTITY_FIELDS：每个实体 -> 声明过的字段名（按出现顺序）。"""
    body = _block(text, "ENTITY_FIELDS")
    starts = [(m.start(), m.group(1)) for m in re.finditer(r"^  ([a-z_]+): \[", body, re.M)]
    ends = [m.start() for m in re.finditer(r"^  \],", body, re.M)]
    out: dict[str, list[str]] = {}
    for i, (pos, key) in enumerate(starts):
        stop = ends[i] if i < len(ends) else len(body)
        seg = body[pos:stop]
        out[key] = re.findall(r"\[\s*'([A-Za-z_0-9]+)'", seg)
    return out


def _edit_spec(text: str) -> dict[str, list[dict[str, str]]]:
    """解析 EDIT_SPEC：实体 -> [{f,t,l}]。"""
    body = _block(text, "EDIT_SPEC")
    starts = [(m.start(), m.group(1)) for m in re.finditer(r"^  ([a-z_]+): \[", body, re.M)]
    ends = [m.start() for m in re.finditer(r"^  \],", body, re.M)]
    out: dict[str, list[dict[str, str]]] = {}
    for i, (pos, key) in enumerate(starts):
        stop = ends[i] if i < len(ends) else len(body)
        seg = body[pos:stop]
        rows = []
        # 条目可能写成一行（{ f: 'x', l: '..', t: '..' }）或多行（{ 换行 f: ... }),
        # 所以按 `f:` 出现的位置切片，而不是按 "{ f:" 切。
        marks = [m.start() for m in re.finditer(r"\bf: '", seg)]
        for i, start in enumerate(marks):
            chunk = seg[start : marks[i + 1] if i + 1 < len(marks) else len(seg)]
            f = re.search(r"\bf: '([A-Za-z_0-9]+)'", chunk)
            t = re.search(r"\bt: '([a-z]+)'", chunk)
            label = re.search(r"\bl: '([^']+)'", chunk)
            rows.append(
                {
                    "f": f.group(1) if f else "",
                    "t": t.group(1) if t else "",
                    "l": label.group(1) if label else "",
                }
            )
        out[key] = rows
    return out


def _col_labels(text: str) -> set[str]:
    body = _block(text, "COL_LABEL")
    return set(re.findall(r"([A-Za-z_]+):\s*'", body))


def _readonly_notes(text: str) -> set[str]:
    body = _block(text, "READONLY_NOTE")
    return set(re.findall(r"^  ([a-z_]+):", body, re.M))


def _detail_row_and_cols(key: str) -> tuple[dict, set[str]] | None:
    meta = ER.ENTITIES[key]
    rows, _ = meta["loader"]()
    if not rows:
        return None
    pk = meta["pk"]
    entity_id = str(rows[0].get(pk, ""))
    detail = ER.detail(key, entity_id)
    assert detail.get("ok"), f"{key} 详情接口失败：{detail.get('error')}"
    cols: set[str] = set()
    for rel in (detail.get("relations") or {}).values():
        declared = rel.get("cols") or []
        # 后端多数关系不带 cols，界面按首行键渲染表头——这些键同样要有中文名
        cols.update(declared or list((rel.get("rows") or [{}])[0].keys()))
    return detail.get("row") or {}, cols


def test_every_detail_field_has_chinese_label():
    """详情里出现的每个字段都必须有中文名——否则界面又变回原始键名。"""
    text = _read(FIELDS_JS)
    declared = _entity_fields(text)
    checked = 0
    missing_report: list[str] = []
    for key in ER.ENTITIES:
        got = _detail_row_and_cols(key)
        if got is None:
            continue
        row, _cols = got
        checked += 1
        missing = [f for f in row if f not in declared.get(key, [])]
        if missing:
            missing_report.append(f"{key}: 缺中文名 {sorted(missing)}")
    assert checked >= 10, f"只核到 {checked} 个实体有数据，测试库可能没播种，本门禁形同虚设"
    assert not missing_report, "字段中文名缺失（详情会显示原始键名）：\n" + "\n".join(
        missing_report
    )


def test_relation_columns_have_chinese_label():
    """详情里各关联 Tab 的表头也必须翻译。

    后端多数关系不带 cols，界面按首行键渲染，所以兜底靠字段字典里的同名标签。
    这里把 COL_LABEL 与全部字段名并起来当作「已知中文名」集合。
    """
    text = _read(FIELDS_JS)
    labels = _col_labels(text)
    for fields in _entity_fields(text).values():
        labels.update(fields)
    missing: list[str] = []
    checked = 0
    for key in ER.ENTITIES:
        got = _detail_row_and_cols(key)
        if got is None:
            continue
        _row, cols = got
        checked += 1
        for c in sorted(cols - labels):
            missing.append(f"{key}: 列 {c} 没有中文名")
    assert checked >= 10, "有数据的实体不足，关联表列名校验没真正跑起来"
    assert not missing, "关联表列名缺中文名：\n" + "\n".join(missing)


def test_edit_spec_matches_backend_writable_fields():
    """前端编辑控件字段 ≡ 后端允许写字段（双向）。"""
    spec = _edit_spec(_read(FIELDS_JS))
    assert set(spec) == set(EW.WRITABLE_FIELDS), (
        f"可写实体集合不一致：仅前端 {set(spec) - set(EW.WRITABLE_FIELDS)}，"
        f"仅后端 {set(EW.WRITABLE_FIELDS) - set(spec)}"
    )
    for key, fields in spec.items():
        front = [r["f"] for r in fields]
        back = list(EW.WRITABLE_FIELDS[key])
        assert sorted(front) == sorted(back), (
            f"{key} 编辑字段不一致：前端 {sorted(front)} vs 后端 {sorted(back)}"
            f"（多一个=假控件，少一个=能力没露出来）"
        )
        for r in fields:
            assert r["l"], f"{key}.{r['f']} 缺中文标签"
            assert r["t"] in ALLOWED_TYPES, f"{key}.{r['f']} 控件类型非法：{r['t']}"
        assert len({r["f"] for r in fields}) == len(fields), f"{key} 编辑字段重复"


def test_edit_spec_only_for_writable_entities():
    """声明了 edit/verify 才有编辑规格；没声明的不能有（否则就是假按钮）。"""
    spec = set(_edit_spec(_read(FIELDS_JS)))
    writable = {
        k for k, v in ER.ENTITIES.items() if "edit" in v["actions"] or "verify" in v["actions"]
    }
    assert spec == writable, (
        f"编辑规格与实体动作不一致：仅规格 {spec - writable}，仅动作 {writable - spec}"
    )


def test_readonly_entities_explain_themselves():
    """不可写实体必须写清为什么不能改——不留点不动的按钮，也不装作能改。"""
    notes = _readonly_notes(_read(FIELDS_JS))
    readonly = {k for k, v in ER.ENTITIES.items() if "edit" not in v["actions"]}
    assert readonly <= notes, f"这些只读实体没有只读说明：{sorted(readonly - notes)}"
    assert set(ER.ENTITIES) == readonly | {
        k for k, v in ER.ENTITIES.items() if "edit" in v["actions"]
    }


def test_v_model_never_binds_ref_value():
    """`v-model="xxxVisible.value"` 会让弹窗永远打不开。

    模板里 setup 返回的 ref 已自动解包，此时 `.value` 是 undefined，v-model 的写回
    落不到任何东西上——按钮点了没反应，也没有报错。这个 bug 真实存在于详情抽屉与
    编辑弹窗（UI-3 之前「查看/编辑点了没反应」就是它），所以上锁。
    """
    files = [EDITOR_JS, os.path.join(os.path.dirname(__file__), "..", "admin", "index.html")]
    bad: list[str] = []
    for path in files:
        text = _read(path)
        template = text[text.index("template: `") :] if "template: `" in text else text
        for m in re.finditer(r'v-model="([A-Za-z_][A-Za-z0-9_.]*)\.value"', template):
            bad.append(f'{os.path.basename(path)}: v-model="{m.group(1)}.value"')
    assert not bad, "v-model 绑到了 ref 的 .value（弹窗会点不开）：\n" + "\n".join(bad)


def test_entity_editor_renders_real_form():
    """编辑弹窗必须是按字段渲染的控件，不能退回「一个 JSON 文本框」。"""
    js = _read(EDITOR_JS)
    for ctrl in ("el-switch", "el-input-number", "el-select", 'type="textarea"'):
        assert ctrl in js, f"编辑表单缺控件 {ctrl}，又变成纯文本填写了"
    assert 'el-input v-model="editPayload"' not in js, "编辑弹窗又回退成 JSON 文本框"
    assert "buildPayload" in js and "submitEdit" in js, "编辑提交链路断了"

    # 只看模板段：注释里出现「当前实体」是正常的说明文字，不该被当成界面文案
    template = js[js.index("template: `") :]
    assert "当前实体" not in template, "「当前实体」这类开发口吻不该出现在界面上"
    assert "entity-switch" not in template, "实体切换下拉没删干净"
    assert "entityKey" in _read(
        os.path.join(os.path.dirname(__file__), "..", "admin", "index.html")
    )
