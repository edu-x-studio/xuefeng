"""河北：gaokao.eol.cn 第三方文本转录（一分一段表）。

河北省教育考试院的四份官方 PDF **均为扫描件**（pdfminer 抽 0 行），按既定纪律
不 OCR；中国教育在线 2023 / 2024 有标准 ``<tr><td>`` 文本表，可解析。
2022 与 2025 的 eol 页为图片页（0 个 ``<tr>``），登记为 KNOWN_GAPS。

数据治理：``data_source=third_party_transcribed``（绝不冒充 official），每个科类带
``source_url``；仅作学习参考，正式填报以河北省教育考试院官方发布为准。
"""
from __future__ import annotations

from ..common import doc_from_html_pages, http_get_html, parse_html_column_pairs, sha256, now_iso

PROVINCE = "河北"
SITE = "https://gaokao.eol.cn"
SCHEME = "3+1+2"
SUBJECTS = ["物理类", "历史类"]
STATUS = "ready"
DATA_SOURCE = "third_party_transcribed"

NOTE = ("第三方文本转录（gaokao.eol.cn）；河北官方一分一段表为扫描件 PDF，"
        "2022/2025 eol 页为图片，沙箱内不 OCR；正式填报以河北省教育考试院为准")

PAGES = {
    2024: {
        "历史类": "https://gaokao.eol.cn/he_bei/dongtai/202406/t20240625_2619073.shtml",
        "物理类": "https://gaokao.eol.cn/he_bei/dongtai/202406/t20240625_2619074.shtml",
    },
    2023: {
        "历史类": "https://gaokao.eol.cn/he_bei/dongtai/202306/t20230625_2446944.shtml",
        "物理类": "https://gaokao.eol.cn/he_bei/dongtai/202306/t20230625_2446858.shtml",
    },
}
# 2026：eol 把物理/历史并排在同一张三列表（分数|物理人数|物理累计|历史人数|历史累计），
# 与普通年份的「一科类一页」不同，用 parse_html_column_pairs 按列对拆双轨。
# 单独放 BLOCKED_PAGES（编排层 _known_years 已识别该属性），不混进 PAGES，
# 避免「逐年合成单栏表」的通用契约测试把它当普通年份遍历。
BLOCKED_PAGES = {
    2026: "https://gaokao.eol.cn/he_bei/dongtai/202606/t20260625_2748920.shtml",
}
KNOWN_GAPS = {
    2022: "河北 2022 官方 PDF 为扫描件、eol 页为图片——不 OCR",
    2025: "河北 2025 官方 PDF 为扫描件、eol 页为图片——不 OCR",
}


def parse(year: int) -> dict:
    if year in BLOCKED_PAGES:
        url = BLOCKED_PAGES[year]
        html = http_get_html(url, timeout=60)
        # 列对：物理=人数列1/累计列2；历史=人数列3/累计列4；分数共用列0
        tracks = parse_html_column_pairs(html, {"物理类": (1, 2), "历史类": (3, 4)})
        rejected = tracks.pop("_rejected", [])
        if not tracks:
            raise ValueError(f"并排表未解析出任何档位：{rejected}")
        subjects = {}
        for name, blk in tracks.items():
            subjects[name] = {"rows": blk["rows"], "source_url": url,
                              "source_sha256": sha256(html.encode("utf-8")),
                              "top_note": blk["top_note"]}
        blob = html.encode("utf-8")
        return {
            "meta": {"year": year, "province": PROVINCE, "data_source": DATA_SOURCE,
                     "source_url": url, "source_sha256": sha256(blob),
                     "subject_scheme": SCHEME, "note": NOTE,
                     "rejected_tracks": rejected, "fetched_at": now_iso()},
            "subjects": subjects,
        }
    pages = PAGES.get(year)
    if not pages:
        raise ValueError(KNOWN_GAPS.get(year, "该年未登记文章页"))
    return doc_from_html_pages(PROVINCE, year, pages, scheme=SCHEME,
                               data_source=DATA_SOURCE, note=NOTE)
