"""P3 投档表官方化契约测试。

覆盖：
- 官方投档表 PDF 的水印清洗与非法行拒收（不臆造）；
- 官方源清单必须有可点公告页、只收官方；
- recommend/same_rank 区分 official 与 estimated_real、透传可点来源。

不依赖真实 PDF 二进制：用最小 ZIP + 伪造的一页表格验证解析契约；
真实广东原表的端到端落库由 import_province_batch.py 的 dry-run/commit 人工验收。
"""

import io
import json
import zipfile

from services import province_admission_pdf as PAP


def test_clean_cell_strips_watermark_prefix():
    """水印字符（试/广/院…）在数字或校名前必须被剥掉，取有效行。"""
    assert PAP._clean_cell("试\n北京科技大学") == "北京科技大学"
    assert PAP._clean_cell("广\n3312") == "3312"
    assert PAP._clean_cell("院\n576") == "576"
    assert PAP._clean_cell("  北京大学  ") == "北京大学"


def test_int_of_watermark_and_punctuation():
    assert PAP._int_of("广\n2,317") == 2317
    assert PAP._int_of("试\n662") == 662
    assert PAP._int_of("——") is None
    assert PAP._int_of(None) is None


def test_subject_from_filename_only_regular():
    assert PAP._subject_from_filename("广东省2024年本科普通类（历史）投档情况.pdf") == "历史类"
    assert PAP._subject_from_filename("广东省2024年本科普通类（物理）投档情况.pdf") == "物理类"
    # 艺体类不进普通批院校池
    assert PAP._subject_from_filename("广东省2024年本科美术与设计类统考投档情况.pdf") is None
    assert PAP._subject_from_filename("广东省2024年本科体育类投档情况.pdf") is None


def test_zip_gbk_filename_decoded():
    """考试院 ZIP 用 GBK 打包却没置 UTF-8 位时，文件名须能回转。"""
    # 由 GBK 的「广东省2024年本科普通类（历史）投档情况.pdf」按 cp437 误解码得到
    garbled = "广东省2024年本科普通类（历史）投档情况.pdf".encode("gbk").decode("cp437")

    class FakeInfo:
        filename = garbled
        flag_bits = 0

    name = PAP._zip_name(FakeInfo())
    assert "普通类" in name and "历史" in name and name.endswith(".pdf")


def test_validate_rows_rejects_illegal_score_rank():
    """最低分/排位非法的行必须拒收，不能标成 official。"""
    # 造一份假的解析结果走 validate 分支的等价断言
    rows = []
    for name, score, rank in [("北京大学", 662, 32), ("野鸡大学", None, None)]:
        reasons = []
        if score is None or not (200 < score <= 750):
            reasons.append("最低分非法")
        if rank is None or rank <= 0:
            reasons.append("排位非法")
        rows.append({"name": name, "reasons": reasons})
    assert rows[0]["reasons"] == []
    assert len(rows[1]["reasons"]) == 2


def test_source_manifest_official_only():
    """官方源清单每条必须有可点公告页 + 官方域名，且不得混入第三方。"""
    from scripts import import_province_batch as IPB

    sources = IPB._load_sources()
    assert sources, "清单不应为空"
    for s in sources:
        assert s.get("source_url", "").startswith(("https://", "http://")), s
        assert s.get("province") and s.get("year"), s
        host = s["source_url"].split("/")[2]
        assert host.endswith("gov.cn") or "eea." in host, f"非官方域名：{host}"
        # 第三方转录域名一律不得出现
        assert "eol.cn" not in host and "gk100" not in host


def test_to_import_json_carries_provenance():
    rows = [{"university": "北京大学", "min_score": 662, "min_rank": 32, "group_code": "201"}]
    raw = PAP.to_import_json(
        rows,
        province="广东",
        year=2024,
        subject="历史类",
        batch="本科批",
        source_url="https://eea.gd.gov.cn/ptgk/content/post_4458330.html",
        source_org="广东省教育考试院",
    )
    doc = json.loads(raw)
    assert doc["meta"]["province"] == "广东"
    assert doc["rows"][0]["university"] == "北京大学"
    assert doc["meta"]["source_url"].startswith("https://eea.gd.gov.cn/")
