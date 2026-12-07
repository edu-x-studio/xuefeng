"""军校图谱（用户端）回归：三源核实 + 10 军种分组 + 22 所 + 可点来源。"""

from fastapi.testclient import TestClient

from main import app
from services import military_graph as MG


def test_registry_three_sources():
    g = MG.graph()
    assert g["ok"] and g["total"] == 22
    assert g["source_tier"] == "official_transcribed"
    orgs = " ".join(c["org"] for c in g["cross_checks"])
    assert "阳光高考" in orgs and "招生考试" in orgs and "军校招生" in orgs
    assert g["wechat_authority"]
    assert str(g["registry_url"]).startswith("https://gaokao.chsi.com.cn")


def test_graph_grouped_by_service():
    g = MG.graph()
    labels = {grp["label"] for grp in g["groups"]}
    assert {"军委直属", "陆军", "海军", "空军", "火箭军", "武警部队"} <= labels
    assert sum(grp["count"] for grp in g["groups"]) == 22
    cmc = next(grp for grp in g["groups"] if grp["label"] == "军委直属")
    assert cmc["count"] == 1 and cmc["military"][0]["name"] == "国防科技大学"
    pap = next(grp for grp in g["groups"] if grp["label"] == "武警部队")
    assert pap["count"] == 2


def test_graph_each_school_has_clickable_source():
    g = MG.graph()
    rows = [m for grp in g["groups"] for m in grp["military"]]
    assert len(rows) == 22
    assert all(str(m["source_url"]).startswith("http") for m in rows)
    assert g["with_source"] == 22


def test_graph_qualification_honesty():
    g = MG.graph()
    assert "提前批" in g["qualification_note"]
    assert "位次仅供参考" in g["qualification_note"]
    assert "政审" in g["requirements"] or "政治审查" in g["qualification_note"]
    # 网络空间部队信息工程大学的特殊政治考核提示
    cyber = next(grp for grp in g["groups"] if grp["label"] == "网络空间部队")
    assert "政治考核" in cyber["military"][0]["note"]


def test_public_graph_endpoint():
    r = TestClient(app).get("/api/military/graph")
    assert r.status_code == 200
    j = r.json()
    assert j["ok"] and j["total"] == 22 and len(j["groups"]) == 10
