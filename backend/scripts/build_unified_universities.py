"""G1 地基：构建统一院校主数据表（unified_universities.json）。

四套名单归一到稳定主键（code）：
- 底表：universities_national.json（2868 所，教育部《全国普通高等学校名单》，code 齐全，快照不篡改）；
- 覆盖层：universities.json（112 所 985/211 权威清单，补 tier/short/belong）；
- 军校池：military_registry.json（G3a，22 所 2026 招生军校，MIL_* 虚拟码）；
- 公安池：police_registry.json（F1，公安36 + 司法17，真实标识码，更名旧名作 alias）。

军校不属教育部普通高校序列，用稳定虚拟 code（MIL_*），in_national_list=False、
in_general_pool=False。公安院校属教育部名单、用真实标识码，与军校根本不同。
核心字段：官网来自 university_websites.json（F2），主管类别由 belong 规范映射。

生成物 ``data/unified_universities.json`` 是下游（院线 university_code / 推荐 /
军校 / 公安 / 专业组）唯一院校身份真源。脚本幂等，可反复重跑。

用法：cd backend && python scripts/build_unified_universities.py
"""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services import data_contract as DC

DATA = os.path.join(os.path.dirname(__file__), "..", "data")
OUT = os.path.join(DATA, "unified_universities.json")


def _load(name: str) -> dict:
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


def _load_optional(name: str) -> dict:
    """可选数据文件（官网落库等）：不存在返回空结构，不打断构建。"""
    p = os.path.join(DATA, name)
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8") as f:
        return json.load(f)


# 异地办学同名校总称（在教育部名单里带校区写法，此处补总称条目）
VIRTUAL_GROUPS = {
    "中国石油大学": "VG_CNPC",
    "中国地质大学": "VG_CUG",
}


def build() -> dict:
    national = _load("universities_national.json")["universities"]
    elite = _load("universities.json")["universities"]
    mil_reg = _load("military_registry.json")
    pol_reg = _load_optional("police_registry.json")
    web_reg = _load_optional("university_websites.json")
    elite_by_name = {u["name"]: u for u in elite}

    # F1 公安池：code → {type, aliases, website}
    police_by_code = {}
    for item in pol_reg.get("police", []) + pol_reg.get("justice", []):
        police_by_code[item["code"]] = item
    # 更名映射：code → {canonical, aliases}
    rename_by_code = {v["code"]: v for v in pol_reg.get("rename_map", {}).values()}
    # 排除集（消防专科等，已非公安院校）
    excluded_codes = {v["code"] for v in pol_reg.get("excluded", {}).values()}
    # 合并旧校（安徽公安职业学院等升格前 code）：不标公安、不进普通池
    merged_codes = {v["code"]: v for v in pol_reg.get("merged_schools", {}).values()}
    # 官网：code → {website, links, source_tier, verified_at}
    websites = {w["code"]: w for w in web_reg.get("websites", [])}

    # 军校旧名 → 现役名（含精英清单里的 国防科学技术大学/第二军医大学/第四军医大学）
    alias_to_canon = dict(mil_reg.get("aliases", {}))
    for m in mil_reg["military"]:
        # v3 用 aliases，v2 用 alias，兼容两者（F-B2 证据化升级）
        for a in m.get("aliases") or m.get("alias") or []:
            alias_to_canon[a] = m["name"]
    canon_names = {m["name"] for m in mil_reg["military"]}

    rows: list[dict] = []
    national_names: set[str] = set()
    for u in national:
        name = u["name"]
        code = u["code"]
        # F1 更名归一：底表保留旧名快照，统一池用现役名 + 旧名 alias
        rename = rename_by_code.get(code)
        pol = police_by_code.get(code)
        aliases: list[str] = []
        if rename:
            name = rename["canonical"]
            aliases.append(rename["old"])
        if pol and pol.get("alias"):
            for a in pol["alias"]:
                if a not in aliases:
                    aliases.append(a)
        national_names.add(u["name"])  # 底表原名也登记，避免精英层重复建条目
        e = elite_by_name.get(name, {}) or elite_by_name.get(u["name"], {})
        belong = u.get("supervisor", "") or e.get("belong", "")
        web = websites.get(code, {})
        merged = merged_codes.get(code)
        # is_police 仅公安类为 True；司法类 police_type="司法"、is_police=False
        is_police = (
            bool(pol)
            and pol.get("type") == "公安"
            and code not in excluded_codes
            and code not in merged_codes
        )
        is_justice = (
            bool(pol)
            and pol.get("type") == "司法"
            and code not in excluded_codes
            and code not in merged_codes
        )
        row = {
            "code": code,
            "name": name,
            "short": e.get("short", ""),
            "province": u.get("province", ""),
            "city": u.get("city", ""),
            "level": u.get("level", ""),
            "nature": u.get("nature", ""),
            "category": u.get("category", "") or e.get("category", ""),
            "belong": belong,
            "is_985": bool(u.get("is_985") or e.get("is_985")),
            "is_211": bool(u.get("is_211") or e.get("is_211")),
            "is_dfc": bool(u.get("is_dfc") or e.get("is_dfc")),
            "in_national_list": True,
            "in_elite_list": name in elite_by_name or u["name"] in elite_by_name,
            "is_military": False,
            "identity_type": "national" if not merged else "merged_alias",
            "in_general_pool": not bool(merged),
            # F0/F1/F2 核心字段：身份优先判定主管类别，避免文本误判（如空军装备部高职）
            "supervisor_category": (
                "公安部"
                if is_police
                else "司法部"
                if is_justice
                else DC.supervisor_category(belong)
            ),
            "is_police": is_police,
            "police_type": ((pol or {}).get("type", "") if (is_police or is_justice) else ""),
            "aliases": aliases,
            "website": web.get("website", "")
            or (pol or {}).get("website", "")
            or u.get("website", ""),
            "links": web.get("links", []),
            "website_source": web.get("source_tier", ""),
            "website_sha256": web.get("sha256", ""),
            "website_verified_at": web.get("verified_at", ""),
        }
        if aliases:
            row["_rename_from"] = u["name"]
        rows.append(row)

    # 精英清单中不在教育部普通高校名单的院校。
    # 军校旧名（国防科学技术大学等）不在此建条目——它们在军校池里以现役名出现，
    # 旧名仅作别名，985/211 身份继承到现役名，避免重复与身份分裂。
    for name, e in elite_by_name.items():
        if name in national_names:
            continue
        if name in alias_to_canon or name in canon_names:
            continue
        code = VIRTUAL_GROUPS.get(name, "X_" + str(abs(hash(name)) % 10**8))
        kind = "virtual_group" if name in VIRTUAL_GROUPS else "special"
        rows.append(
            {
                "code": code,
                "name": name,
                "short": e.get("short", ""),
                "province": e.get("province", ""),
                "city": e.get("city", ""),
                "level": "本科",
                "nature": e.get("type", ""),
                "category": e.get("category", ""),
                "belong": e.get("belong", ""),
                "is_985": bool(e.get("is_985")),
                "is_211": bool(e.get("is_211")),
                "is_dfc": bool(e.get("is_dfc")),
                "in_national_list": False,
                "in_elite_list": True,
                "is_military": False,
                "identity_type": kind,
                # S13-D2：聚合条目（中国地质大学/中国石油大学）只是检索入口，
                # 与其北京/武汉、北京/华东分校并列会重复，故不进通用池。
                "in_general_pool": kind != "virtual_group",
                "supervisor_category": DC.supervisor_category(e.get("belong", "")),
                "is_police": False,
                "police_type": "",
                "aliases": [],
                "website": web_reg and websites.get(code, {}).get("website", "") or "",
                "links": websites.get(code, {}).get("links", []),
            }
        )

    # G3a：权威军校池——22 所现役名称，来自 military_registry.json（阳光高考官方名单）。
    # 每所带 source_url / source_tier（official_transcribed），旧名作 alias，
    # 985/211 身份从精英清单旧名继承（国防科大 985、海军/空军军医大 211）。
    m_meta = mil_reg["meta"]
    for m in mil_reg["military"]:
        name = m["name"]
        aliases = list(m.get("aliases") or m.get("alias") or [])
        # 从精英清单旧名继承 985/211/tier/belong
        inherited = {}
        for a in aliases:
            if a in elite_by_name:
                inherited = elite_by_name[a]
                break
        rows.append(
            {
                "code": m["code"],
                "name": name,
                "short": inherited.get("short", ""),
                "province": inherited.get("province", ""),
                "city": m.get("city", "") or inherited.get("city", ""),
                "level": "本科",
                "nature": "公办",
                "category": "军事",
                "belong": "军队",
                "is_985": bool(m.get("is_985") or inherited.get("is_985")),
                "is_211": bool(m.get("is_211") or inherited.get("is_211")),
                "is_dfc": bool(inherited.get("is_dfc")),
                "in_national_list": False,
                "in_elite_list": any(a in elite_by_name for a in aliases) or name in elite_by_name,
                "is_military": True,
                "identity_type": "military",
                "in_general_pool": False,
                "supervisor_category": "军校",
                "is_police": False,
                "police_type": "",
                "aliases": aliases,
                "group": m.get("group", ""),
                "group_label": next(
                    (g["label"] for g in mil_reg.get("groups", []) if g["key"] == m.get("group")),
                    "",
                ),
                "detail_url": m.get("detail_url", ""),
                "mil_note": m.get("note", ""),
                "source_url": m_meta["source_url"],
                "source_org": m_meta["source_org"],
                "source_tier": m_meta["source_tier"],
                "source_title": m_meta["source_title"],
                "cross_checks": m_meta.get("cross_checks", []),
                "website": websites.get(m["code"], {}).get("website", ""),
                "links": websites.get(m["code"], {}).get("links", []),
                "website_source": websites.get(m["code"], {}).get("source_tier", ""),
                "website_sha256": websites.get(m["code"], {}).get("sha256", ""),
                "website_verified_at": websites.get(m["code"], {}).get("verified_at", ""),
            }
        )

    # F1：教育部名单底表未收录的公安新校（如海南警察学院，教发函 2025-303）
    for ns in pol_reg.get("new_schools", []):
        web = websites.get(ns["code"], {})
        rows.append(
            {
                "code": ns["code"],
                "name": ns["name"],
                "short": "",
                "province": ns.get("province", ""),
                "city": ns.get("city", ""),
                "level": ns.get("level", "本科"),
                "nature": ns.get("nature", "公办"),
                "category": "公安",
                "belong": ns.get("belong", ""),
                "is_985": False,
                "is_211": False,
                "is_dfc": False,
                "in_national_list": True,
                "in_elite_list": False,
                "is_military": False,
                "identity_type": "national",
                "in_general_pool": True,
                "supervisor_category": DC.supervisor_category(ns.get("belong", "")),
                "is_police": True,
                "police_type": ns.get("police_type", "公安"),
                "aliases": [],
                "website": web.get("website", "") or ns.get("website", ""),
                "links": web.get("links", []),
                "source_tier": pol_reg.get("meta", {}).get("source_tier", ""),
                "note": ns.get("note", ""),
                "authority": ns.get("authority", ""),
            }
        )

    codes = [r["code"] for r in rows]
    assert len(codes) == len(set(codes)), "院校 code 必须唯一"
    names = [r["name"] for r in rows]
    assert len(names) == len(set(names)), "院校名称必须唯一（军校新旧名不得并存）"
    out = {
        "meta": {
            "version": 3,
            "source": "教育部《全国普通高等学校名单》+ 教育部 985/211 权威清单 + 阳光高考 2026 军队院校招生名单（22 所）+ 公安部/教育部公安院校目录（F1）",
            "national_count": len(national),
            "elite_count": len(elite),
            "total": len(rows),
            "military_count": sum(1 for r in rows if r["is_military"]),
            "military_source_url": m_meta["source_url"],
            "military_data_date": m_meta["data_date"],
            "police_count": sum(1 for r in rows if r.get("is_police")),
            "justice_count": sum(1 for r in rows if r.get("police_type") == "司法"),
            "website_filled": sum(1 for r in rows if r.get("website")),
            "note": "唯一院校身份真源。code 为主键：普通高校/公安用教育部标识码，军校用 MIL_*。军校 in_national_list=False；公安属教育部名单用真实码。更名旧名作 alias 不建独立条目。官网来自 university_websites.json，取不到留空待核。",
        },
        "universities": rows,
    }
    return out


def main() -> int:
    out = build()
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    m = out["meta"]
    print(
        f"统一院校主数据：{m['total']} 所（国家名单 {m['national_count']} + 特例 {m['total'] - m['national_count']}）"
    )
    print(
        f"985: {sum(1 for u in out['universities'] if u['is_985'])} 所，军校: {m['military_count']} 所（{m['military_data_date']} 阳光高考官方名单）"
    )
    print(f"写出：{OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
