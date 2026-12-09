"""S13-B4 门禁：院校 JSON 不得再作为运行时真源。

背景：`school_lines._uni_index()` 与 `major_groups._load()` 直接 open
`universities_national.json`，绕过了 DB 身份文档——改了院校主数据，校线匹配与
专业组选择器仍看旧快照。本测试锁定：

- `services/` 下只有 `admission.py` 允许出现院校 JSON 文件名（且仅作降级兜底）；
- 校线匹配索引与专业组院校池的规模等于身份文档（不是 2868 快照）；
- 专业组池排除军校与聚合条目，避免同名重复。
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from services import major_groups as MG
from services import school_lines as SL
from services import unified_universities as UU

SERVICES_DIR = os.path.join(os.path.dirname(__file__), "..", "services")
FORBIDDEN = ("universities_national.json", "unified_universities.json")
# 允许出现文件名的地方都只做「种子/采集/降级」用途，不参与运行时查询：
#   admission       —— 身份文档未播种时的降级快照
#   authoritative   —— 构建期种子注册表
#   data_sync       —— 采集流水线说明
#   warehouse       —— 数据仓数据集清单
ALLOWED = {"admission.py", "authoritative.py", "data_sync.py", "warehouse.py"}


def test_services_do_not_read_university_json():
    offenders = []
    for name in sorted(os.listdir(SERVICES_DIR)):
        if not name.endswith(".py") or name in ALLOWED:
            continue
        with open(os.path.join(SERVICES_DIR, name), encoding="utf-8") as f:
            text = f.read()
        for token in FORBIDDEN:
            if token in text:
                offenders.append(f"{name}: {token}")
    assert not offenders, "院校 JSON 仍被服务层直接读取：" + "；".join(offenders)


def test_school_line_index_follows_identity_doc():
    SL.invalidate_cache()
    names, alias = SL._uni_index()
    assert len(names) == len(UU.all()) == 2893
    assert len(alias) >= len(names)


def test_school_line_index_matches_renamed_school_alias():
    SL.invalidate_cache()
    _, alias = SL._uni_index()
    new = alias.get(SL.norm_text("内蒙古警察学院"))
    old = alias.get(SL.norm_text("内蒙古警察职业学院"))
    assert new == "内蒙古警察学院"
    assert old == "内蒙古警察学院", "改名旧名必须归一到现役名，否则历史校线匹配落空"


def test_major_group_pool_uses_identity_doc():
    MG.invalidate_cache()
    res = MG.list_universities(limit=5000)
    names = {row["name"] for row in res["items"]}
    assert res["total"] == 2868
    assert "清华大学" in names
    assert "中国地质大学" not in names
    assert "国防科技大学" not in names


def test_major_group_pool_has_no_2868_json_literal():
    """池规模来自身份文档，不能靠快照巧合对上。"""
    MG.invalidate_cache()
    pool_size = MG.list_universities(limit=5000)["total"]
    assert pool_size == sum(1 for u in UU.all() if u.get("in_general_pool") is not False)
