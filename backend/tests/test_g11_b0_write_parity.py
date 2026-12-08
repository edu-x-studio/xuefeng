"""G11-B0-4 门禁：实体写「声明 ⊆ 实现」+ 前后端注册表对齐（真请求/真调用）。

背景：注册表 19 实体，声明可写 7 个（major/military_claim/opinion/diagnose/
resource/content_source/exam_authority），entity_write.dispatch 实际支持 6 个
（无 exam_authority）。本测试对每个声明可写的 key 真调一次 dispatch，断言不返回
「不支持在线」；并对前后端 actions/pk 逐 key 比对。
"""

import os
import re

os.environ.setdefault("XUEFENG_DB_PATH", "/tmp/xf_test.db")

from services import entity_registry as ER
from services import entity_write as EW

DECLARED = [
    k
    for k, v in ER.ENTITIES.items()
    if "edit" in v["actions"] or "verify" in v["actions"]
]


def test_declared_writable_has_implementation():
    for key in DECLARED:
        result = EW.dispatch(
            key, "__parity_probe__", {}, operator="g11", reason="parity", mode="edit"
        )
        assert "不支持在线" not in result.get("error", ""), (
            f"实体 {key} 声明了 edit/verify，但 dispatch 未实现：{result}"
        )


def _parse_frontend_ui(text: str) -> dict[str, set[str]]:
    """按位置配对解析 ENTITY_UI：先找顶层 key 起点，再找其后的 actions 行。

    不能用 ``\\{[^}]*?actions`` —— columns 里的对象字面量 ``}`` 会截断。
    """
    key_starts = [(m.start(), m.group(1)) for m in re.finditer(r"^  ([a-z_]+): \{", text, re.M)]
    action_starts = [
        (m.start(), set(re.findall(r"'([^']+)'", m.group(1))))
        for m in re.finditer(r"^    actions: \[([^\]]*)\]", text, re.M)
    ]
    out: dict[str, set[str]] = {}
    for idx, (kpos, key) in enumerate(key_starts):
        end = key_starts[idx + 1][0] if idx + 1 < len(key_starts) else len(text)
        for apos, acts in action_starts:
            if kpos < apos < end:
                out[key] = acts
                break
    return out


def test_frontend_backend_registry_actions_aligned():
    """前端 ENTITY_UI 与后端 ENTITIES 的 key 集合与 actions 必须一致。"""
    admin_src = os.path.join(
        os.path.dirname(__file__), "..", "admin", "src", "registry", "entities.js"
    )
    with open(admin_src, encoding="utf-8") as f:
        ui = _parse_frontend_ui(f.read())
    assert set(ui) == set(ER.ENTITIES), (
        f"前后端实体 key 不一致：仅前端 {set(ui) - set(ER.ENTITIES)}，"
        f"仅后端 {set(ER.ENTITIES) - set(ui)}"
    )
    for key in ER.ENTITIES:
        assert ui[key] == set(ER.ENTITIES[key]["actions"]), (
            f"{key} actions 不一致：前端 {ui[key]} vs 后端 {set(ER.ENTITIES[key]['actions'])}"
        )
