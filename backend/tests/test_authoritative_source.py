"""D0 架构翻转验收：DB 是功能数据唯一权威源，JSON 不得承载功能相关数据。

铁证方式：把各服务的模块级 *_DATA（JSON 种子路径）改指向不存在的文件，
若服务仍返回完整数据，说明其运行时只读权威表、不依赖 JSON 文件。
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

MISSING = "/nonexistent/seed-must-not-be-read.json"


def test_major_catalog_ignores_json_seed(monkeypatch):
    from services import major_catalog as M

    monkeypatch.setattr(M, "_DATA", MISSING)
    M.invalidate_cache()
    assert M.coverage()["total"] == 212
    assert M.code_of("计算机科学与技术") == "080901"


def test_unified_universities_ignores_json_seed():
    """S13：服务层已彻底不读 JSON 种子，连路径常量都不该留。

    以前靠把 ``_DATA`` 改指向不存在的文件来反证，现在 ``_DATA`` 已被删除，
    反证方式换成直接扫源码：出现任何 ``.json`` 字样即视为又接了文件读取。
    """
    import inspect

    from services import unified_universities as U

    src = inspect.getsource(U)
    assert "_DATA" not in src, "JSON 种子路径常量又被加回来了"
    assert ".json" not in src, "服务层源码里不该出现任何 JSON 文件路径"

    U.invalidate_cache()
    assert U.coverage()["total"] > 2800
    assert any(u["code"] == "MIL_NUDT" for u in U.military())


def test_ground_rules_ignore_json_seed(monkeypatch):
    from services import batch_taxonomy as BT
    from services import control_lines as CL
    from services import exam_authorities as EA
    from services import special_admission as SA

    for mod in (SA, EA, BT, CL):
        monkeypatch.setattr(mod, "_DATA", MISSING, raising=False)
        monkeypatch.setattr(mod, "_DATA_FILE", MISSING, raising=False)
        mod.invalidate_cache()
    assert SA.coverage()["total"] == 7
    assert len(EA.provinces()) == 31
    assert BT.coverage()["ok"]
    assert CL.available_years()["years"]


def test_military_ignores_json_seed(monkeypatch):
    from services import military_graph as MG
    from services import military_scores as MS

    monkeypatch.setattr(MG, "_DATA", MISSING)
    monkeypatch.setattr(MS, "_DATA", MISSING)
    g = MG.graph()
    assert g["total"] == 22
    assert "total" in MS.coverage()


def test_content_ignores_json_seed(monkeypatch):
    from services import content as C

    monkeypatch.setattr(C, "_SHARED", MISSING)
    C.reload_from_db()
    assert len(C.MAJORS) == 212
    assert C.APP_VERSION


def test_official_assets_reads_db(monkeypatch):
    from services import official_assets as OA

    monkeypatch.setattr(OA, "DATA_DIR", "/nonexistent")
    ov = OA.overview()
    assert ov["ok"] and ov["total"] == 4
    assert any(a.get("rows", 0) > 0 for a in ov["assets"])
