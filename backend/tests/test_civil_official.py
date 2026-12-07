"""U3：考公大类官方化工具链回归（mock 官方职位表，不联网）。

import_civil_positions.py 已实现「官方逐岗职位表 → official 大类行」聚合，
本测试验证其契约：聚合行 data_source=official、带可点 source_url 与原件 sha256，
未匹配专业不臆造大类，官方域名校验生效。
"""

import csv

import scripts.import_civil_positions as CP


def _csv(tmp_path, rows):
    p = tmp_path / "positions.csv"
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["招录机关", "职位名称", "专业", "招考人数"])
        w.writeheader()
        w.writerows(rows)
    return str(p)


def test_official_url_check():
    assert CP.is_official_url("https://www.scs.gov.cn/2026gkzwb.html")
    assert CP.is_official_url("https://www.12371.cn/pos.html")
    assert not CP.is_official_url("https://third-party.com/table.xlsx")


def test_aggregate_marks_official_with_source_and_sha256(tmp_path):
    path = _csv(
        tmp_path,
        [
            {
                "招录机关": "某部委",
                "职位名称": "科员A",
                "专业": "计算机科学与技术",
                "招考人数": "3",
            },
            {"招录机关": "某部委", "职位名称": "科员B", "专业": "会计学", "招考人数": "2"},
            {"招录机关": "某局", "职位名称": "科员C", "专业": "不限专业", "招考人数": "5"},
        ],
    )
    contract, report = CP.aggregate(path, 2026, "国考", "https://www.12371.cn/pos.html")
    assert report["ok"] and report["positions"] == 3
    # summary 行标 official + 可点来源 + sha256
    s = contract["summaries"][0]
    assert s["data_source"] == "official"
    assert s["source_url"] == "https://www.12371.cn/pos.html"
    assert len(s["source_sha256"]) == 64
    assert s["recruits"] == 10
    # by_major 聚合行：计算机类 3、财会审计类 2，均为 official
    bm = {m["major"]: m for m in contract["by_major"]}
    assert bm["计算机类"]["recruits"] == 3
    assert bm["财会审计类"]["recruits"] == 2
    for m in contract["by_major"]:
        assert m["data_source"] == "official" and m["source_url"].startswith("https://")
    # 「不限专业」不臆造大类
    assert "不限" not in "".join(bm.keys())


def test_aggregate_rejects_abnormal_headcount(tmp_path):
    path = _csv(
        tmp_path,
        [
            {"招录机关": "某部委", "职位名称": "科员A", "专业": "法学", "招考人数": "0"},
            {"招录机关": "某部委", "职位名称": "科员B", "专业": "法学", "招考人数": "99999999"},
        ],
    )
    contract, report = CP.aggregate(path, 2026, "国考", "https://www.12371.cn/pos.html")
    assert report["accepted_rows"] == 0 and report["rejected_rows"] == 2
    assert contract["by_major"] == []
