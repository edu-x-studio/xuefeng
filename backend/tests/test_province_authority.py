"""行政区划权威源 + 管理端基础数据接线门禁（测试驳回项 #2/#3/#4/#5）。

背景：测试驳回指出「八连问省份未与基础数据挂钩 / 行政区划未直接入库 /
数据字典未提供编辑 / 所有批量导入只有 3 个省」。根因是管理端 UI 里散落
着手写省份副本，而省份一直没有进库、也没有统一编辑出口。

本门禁锁四件事：
1. 省份入库：provinces 表存在、31 行、与 options.PROVINCES 同序同名；
2. 单一真源：options.provinces() 从库读，人为删一行后必须跟着变；
3. 字典可编辑：region.province 有权威源 namespace 且 editable=True；
4. 前端无手写副本：管理端三个取数点都不许再出现硬编码省份数组。
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import inspect, select, text

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import main  # noqa: E402
from db.database import session_scope  # noqa: E402
from db.models import Province  # noqa: E402
from services import options as OPT  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
ADMIN = BACKEND / "admin" / "src"
c = TestClient(main.app)


def _login() -> str:
    r = c.post("/api/admin/login", json={"username": "admin", "password": "xuefeng@2026"})
    assert r.status_code == 200, r.text
    return r.json()["token"]


# ---------- #4 行政区划入库 ----------


def test_provinces_table_registered_in_infra_whitelist():
    """新表必须登记：不是业务板块就进 INFRA_TABLES，不能靠漏检蒙混过关。"""
    t = (BACKEND / "tests" / "test_dataset_registry.py").read_text(encoding="utf-8")
    assert '"provinces"' in t, "provinces 未进 INFRA_TABLES 白名单"


def test_provinces_table_has_31_canonical_rows():
    from db.database import get_engine

    assert "provinces" in inspect(get_engine()).get_table_names()
    with session_scope() as s:
        rows = s.scalars(select(Province).order_by(Province.sort)).all()
    names = [p.name for p in rows]
    assert names == OPT.PROVINCES, f"库内省份与代码目录不一致：{names} != {OPT.PROVINCES}"
    assert len(rows) == 31
    assert [p.sort for p in rows] == list(range(1, 32))


def test_options_cache_invalidated_by_unified_cache():
    """切库/建库后 options 缓存必须被统一失效，不能永久固化 fallback 常量。

    只验证注册与失效行为本身，不调用 invalidate_all —— 那会连带清掉其它
    服务的缓存、污染同会话后续用例（全量跑时曾成片假红）。
    """
    import services.cache as CACHE

    assert "options" in CACHE._CACHED_MODULES, "options 未纳入统一缓存失效清单"
    found = CACHE._discover()
    assert callable(found.get("services.options")), "统一失效发现不到 options"
    OPT.invalidate_cache()
    assert "西藏" in OPT.provinces(), "失效后省份未恢复"


def test_options_reads_from_db_not_hardcoded_copy():
    """删一行后 options.provinces() 必须跟着变——否则库只是摆设。"""
    from db.database import get_engine

    OPT.invalidate_cache()
    with session_scope() as s:
        victim = s.scalars(select(Province).where(Province.name == "西藏")).one()
        s.delete(victim)
    OPT.invalidate_cache()
    try:
        names = OPT.provinces()
        assert "西藏" not in names, "options.provinces() 没读库，仍是代码常量副本"
        assert len(names) == 30
    finally:
        # 恢复，避免污染同会话内其它用例
        with session_scope() as s:
            s.add(Province(name="西藏", sort=OPT.PROVINCES.index("西藏") + 1, active=True))
        OPT.invalidate_cache()


def test_meta_options_serves_db_provinces():
    """公开选项接口要走同一个从库出口，前端下拉才能拿到真值。"""
    assert c.get("/api/meta/options").json()["provinces"] == OPT.provinces()


def test_province_write_endpoint_exists_and_audits():
    """数据字典编辑需要写出口：新增/改名/排序必须写 data_changes。"""
    from db.database import get_engine

    token = _login()
    H = {"Authorization": f"Bearer {token}"}
    # 改名再改回，验证写出口存在且留痕
    r = c.post(
        "/api/admin/provinces",
        json={"name": "测试省", "sort": 99, "active": True, "reason": "门禁自检"},
        headers=H,
    )
    assert r.status_code == 200, r.text
    try:
        with session_scope() as s:
            n = s.scalar(select(Province).where(Province.name == "测试省"))
            assert n is not None and n.sort == 99
            changes = s.execute(
                text("SELECT count(*) FROM data_changes WHERE action='province_upsert'")
            ).scalar()
            assert changes and changes >= 1, "省份写入没有留审计"
    finally:
        c.delete("/api/admin/provinces", params={"name": "测试省"}, headers=H)
        OPT.invalidate_cache()


# ---------- #3 数据字典可编辑 ----------


def test_dictionary_province_item_is_editable():
    token = _login()
    data = c.get("/api/admin/dictionary", headers={"Authorization": f"Bearer {token}"}).json()
    items = [
        it
        for g in data["groups"]
        if g["group"] == "region"
        for it in g["items"]
        if it["key"] == "region.province"
    ]
    assert len(items) == 1
    assert items[0]["editable"] is True, "行政区划字典项仍只读"
    assert items[0]["namespace"], "行政区划字典项没有写权威源"


def test_diagnose_province_options_come_from_authority():
    """八连问「高考省份」选项必须与行政区划同源，不读 content.json 手抄副本。"""
    import services.content as C

    qs = C.CONTENT.get("QUESTIONS", [])
    province_q = next((q for q in qs if q.get("id") == "province"), None)
    assert province_q is not None, "八连问缺高考省份题"
    assert province_q["options"] == OPT.provinces(), "八连问省份选项未与行政区划权威源联动"
    # 行为语句门禁：源码里必须按 id=='province' 覆盖选项（删分支就红）
    src = (BACKEND / "services" / "content.py").read_text(encoding="utf-8")
    assert 'q.id == "province"' in src and "province_options" in src, (
        "content.py 缺八连问省份联动分支"
    )


# ---------- #2/#5 管理端省份取数 ----------


def test_import_wizard_has_no_hardcoded_provinces():
    """批量导入省份必须走 /api/meta/options，不许再手抄河南/山东/湖南。"""
    wiz = (ADMIN / "components" / "ImportWizard.js").read_text(encoding="utf-8")
    for bad in ('label="河南省"', 'label="山东省"', 'label="湖南省"'):
        assert bad not in wiz, f"ImportWizard 仍有手写省份 {bad}"
    assert "/api/meta/options" in wiz or "metaOptions" in wiz, "ImportWizard 未接统一选项源"


def test_school_lines_import_uses_meta_not_rank_prov覆盖():
    """投档线导入省份应取全量 31 省，而非一分一段同步覆盖的少数省。"""
    page = (BACKEND / "admin" / "index.html").read_text(encoding="utf-8")
    line_block = page[page.index("page === 'school-lines'") :]
    line_block = line_block[: line_block.index("<!-- ") if "<!-- " in line_block else 8000]
    assert 'v-for="p in (meta ? meta.provinces : [])"' in line_block, (
        "投档线导入省份未取 meta.provinces"
    )


def test_nav_switch_keeps_sidebar_fixed():
    """#1：切页只滚右侧容器，不许 window.scrollTo 把侧栏也滚走。"""
    js = (ADMIN / "main.js").read_text(encoding="utf-8")
    css = (BACKEND / "admin" / "styles.css").read_text(encoding="utf-8")
    assert "window.scrollTo" not in js, "切页仍在滚整页（window.scrollTo）"
    assert "resetMainScroll" in js, "缺右侧容器回顶函数"
    assert js.count("resetMainScroll();") >= 4, "四处切页未都改为只滚右侧"
    assert ".shell > .side" in css and "height: 100vh" in css, "侧栏未固定高度"
    assert ".main { padding" in css and "overflow-y: auto" in css, "右侧未独立滚动"
    html = (BACKEND / "admin" / "index.html").read_text(encoding="utf-8")
    assert 'ref="mainScroll"' in html, "el-main 未挂滚动容器 ref"


def test_no_hardcoded_province_array_in_admin_js():
    """源码级兜底：管理端 js 里不许出现 >=10 项的省份字面量数组。"""
    bad: list[str] = []
    # JS 用正则做等价扫描：单文件出现 10 个以上省份字面量字符串即视为副本
    pat = re.compile(
        r'["\'](?:北京|天津|河北|山西|内蒙古|辽宁|吉林|黑龙江|上海|江苏|浙江|安徽|福建|江西|山东|河南|湖北|湖南|广东|广西|海南|重庆|四川|贵州|云南|西藏|陕西|甘肃|青海|宁夏|新疆)["\']'
    )
    for path in ADMIN.rglob("*.js"):
        hits = pat.findall(path.read_text(encoding="utf-8"))
        if len(hits) >= 10:
            bad.append(f"{path.name}:{len(hits)}")
    assert not bad, f"管理端仍有手写省份数组：{bad}"
