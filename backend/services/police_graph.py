"""公安院校图谱（用户端）：公安类 + 司法类分组展示（F3）。

纪律：
- 公安院校属教育部普通高校名单、用真实标识码（与军校 MIL_* 不同）；
- 公安类走公安联考、司法类走司法联考，必须分开，不混为一谈；
- 更名旧名作别名，现役名为准；官网/详情链接可点可审计；
- 资格提示来自 special_admission「警校/公安类」，不做"能当警察"的断言。
"""

from __future__ import annotations

from services import data_contract as DC
from services import special_admission as SP
from services import unified_universities as UU


def graph() -> dict:
    rows = UU.police()
    police = [u for u in rows if u.get("is_police")]
    justice = [u for u in rows if u.get("police_type") == "司法"]

    def pack(u: dict) -> dict:
        web = u.get("website", "")
        return {
            "code": u["code"],
            "name": u["name"],
            "province": u.get("province", ""),
            "city": u.get("city", ""),
            "belong": u.get("belong", ""),
            "supervisor_category": u.get("supervisor_category", ""),
            "police_type": u.get("police_type", ""),
            "level": u.get("level", ""),
            "aliases": u.get("aliases", []),
            "website": web,
            "website_grade": DC.grade("official")
            if web and u.get("website_source")
            else "estimated",
            "links": u.get("links", []),
            "note": u.get("note", ""),
        }

    sa = SP.get("警校/公安类") or {}
    return {
        "ok": True,
        "total": len(police) + len(justice),
        "police_count": len(police),
        "justice_count": len(justice),
        "data_date": "2026",
        "source_org": "教育部全国高等学校名单 + 公安部公安院校目录",
        "source_tier": "official_transcribed",
        "qualification_note": sa.get("qualification_note", ""),
        "requirements": sa.get("requirements", []),
        "batch": sa.get("batch", "提前批"),
        "groups": [
            {
                "key": "police",
                "label": "公安类（公安联考）",
                "count": len(police),
                "military": [pack(u) for u in police],
            },
            {
                "key": "justice",
                "label": "司法类（司法联考）",
                "count": len(justice),
                "military": [pack(u) for u in justice],
            },
        ],
        "caveat": "只有公安学类/公安技术类公安专业可参加公安联考；司法类对口司法行政系统，两者不同。位次仅供参考，不构成入警结论。",
    }
