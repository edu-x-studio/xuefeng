"""海南：gaokao.eol.cn 第三方文本转录（普通高考考生成绩分布表）。

海南省考试局（ea.hainan.gov.cn）站点可达，但 2022 / 2024 对应页无表格层；
eol 2023 / 2025 有标准 ``<tr><td>`` 文本表，可解析。

海南为 3+3 综合改革，**不分物理类/历史类**，只有一个全体考生的分布，故
``SUBJECTS = ["综合"]``。另注意海南用**标准分**（满分 900，非 750），
位次与分数都不可与其它省直接横比。

数据治理：``data_source=third_party_transcribed``（绝不冒充 official），带 ``source_url``；
仅作学习参考，正式填报以海南省考试局官方发布为准。
"""
from __future__ import annotations

from ..common import doc_from_html_pages, http_get_html, parse_html_column_pairs, sha256, now_iso

PROVINCE = "海南"
SITE = "https://gaokao.eol.cn"
SCHEME = "3+3"
SUBJECTS = ["综合"]
STATUS = "ready"
DATA_SOURCE = "third_party_transcribed"

NOTE = ("第三方文本转录（gaokao.eol.cn）；海南 2022/2024 页无表格层，不 OCR；"
        "3+3 综合=全体考生；且为标准分（满分 900，非 750），"
        "不可与其它省分数直接横比；正式填报以海南省考试局为准")

PAGES = {
    2025: {
        "综合": "https://gaokao.eol.cn/hai_nan/dongtai/202507/t20250702_2678468.shtml",
    },
    2023: {
        "综合": "https://gaokao.eol.cn/hai_nan/dongtai/202306/t20230625_2446964.shtml",
    },
}
# 2026：eol 页是「全体考生 + 选考物理/化学/…」多轨并排（列对 [人数,累计]），
# 只取「全体考生」轨作综合（与 3+3 口径一致），选考轨属派生子集不混用。
MULTITRACK_PAGES = {
    2026: "https://gaokao.eol.cn/news/202606/t20260625_2749368.shtml",
}
KNOWN_GAPS = {
    2022: "海南 2022 官方与 eol 页均无表格层（图片）——不 OCR",
    2024: "海南 2024 官方与 eol 页均无表格层（图片）——不 OCR",
}


def parse(year: int) -> dict:
    if year in MULTITRACK_PAGES:
        url = MULTITRACK_PAGES[year]
        html = http_get_html(url, timeout=60)
        # 全体考生=人数列1/累计列2；分数在列0
        tracks = parse_html_column_pairs(html, {"综合": (1, 2)})
        rejected = tracks.pop("_rejected", [])
        if not tracks:
            raise ValueError(f"多轨表未解析出全体考生轨：{rejected}")
        blk = tracks["综合"]
        blob = html.encode("utf-8")
        return {
            "meta": {"year": year, "province": PROVINCE, "data_source": DATA_SOURCE,
                     "source_url": url, "source_sha256": sha256(blob),
                     "subject_scheme": SCHEME, "note": NOTE,
                     "rejected_tracks": rejected, "fetched_at": now_iso()},
            "subjects": {"综合": {"rows": blk["rows"], "source_url": url,
                                  "source_sha256": sha256(blob),
                                  "top_note": blk["top_note"]}},
        }
    pages = PAGES.get(year)
    if not pages:
        raise ValueError(KNOWN_GAPS.get(year, "该年未登记文章页"))
    return doc_from_html_pages(PROVINCE, year, pages, scheme=SCHEME,
                               data_source=DATA_SOURCE, note=NOTE)
