"""G1 地基：构建统一院校主数据表（unified_universities.json）。

三套名单归一到稳定主键（code）：
- 底表：universities_national.json（2868 所，教育部《全国普通高等学校名单》，code 齐全）；
- 覆盖层：universities.json（112 所 985/211 权威清单，补 tier/short/belong）；
- 军校池：military_registry.json（G3a，22 所 2026 招生军校，阳光高考官方名单，
  现役名称为准，旧名作别名，全部带 source_url）。

军校不属教育部普通高校序列，用稳定虚拟 code（MIL_*），in_national_list=False、
in_general_pool=False，不混入普通池。985/211 身份从精英清单旧名继承到现役名
（国防科大 985、海军/空军军医大 211）。

生成物 ``data/unified_universities.json`` 是下游（院线 university_code / 推荐 /
军校 / 专业组）唯一院校身份真源。脚本幂等，可反复重跑。

用法：cd backend && python scripts/build_unified_universities.py
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DATA = os.path.join(os.path.dirname(__file__), "..", "data")
OUT = os.path.join(DATA, "unified_universities.json")


def _load(name: str) -> dict:
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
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
    elite_by_name = {u["name"]: u for u in elite}

    # 军校旧名 → 现役名（含精英清单里的 国防科学技术大学/第二军医大学/第四军医大学）
    alias_to_canon = dict(mil_reg.get("aliases", {}))
    for m in mil_reg["military"]:
        for a in m.get("alias", []):
            alias_to_canon[a] = m["name"]
    canon_names = {m["name"] for m in mil_reg["military"]}

    rows: list[dict] = []
    national_names: set[str] = set()
    for u in national:
        name = u["name"]
        national_names.add(name)
        e = elite_by_name.get(name, {})
        rows.append({
            "code": u["code"],
            "name": name,
            "short": e.get("short", ""),
            "province": u.get("province", ""),
            "city": u.get("city", ""),
            "level": u.get("level", ""),
            "nature": u.get("nature", ""),
            "category": u.get("category", "") or e.get("category", ""),
            "belong": u.get("supervisor", "") or e.get("belong", ""),
            "is_985": bool(u.get("is_985") or e.get("is_985")),
            "is_211": bool(u.get("is_211") or e.get("is_211")),
            "is_dfc": bool(u.get("is_dfc") or e.get("is_dfc")),
            "in_national_list": True,
            "in_elite_list": name in elite_by_name,
            "is_military": False,
            "identity_type": "national",
            "in_general_pool": True,
            "website": u.get("website", ""),
        })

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
        rows.append({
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
            "in_general_pool": True,
            "website": "",
        })

    # G3a：权威军校池——22 所现役名称，来自 military_registry.json（阳光高考官方名单）。
    # 每所带 source_url / source_tier（official_transcribed），旧名作 alias，
    # 985/211 身份从精英清单旧名继承（国防科大 985、海军/空军军医大 211）。
    m_meta = mil_reg["meta"]
    for m in mil_reg["military"]:
        name = m["name"]
        aliases = list(m.get("alias", []))
        # 从精英清单旧名继承 985/211/tier/belong
        inherited = {}
        for a in aliases:
            if a in elite_by_name:
                inherited = elite_by_name[a]
                break
        rows.append({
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
            "aliases": aliases,
            "group": m.get("group", ""),
            "group_label": next((g["label"] for g in mil_reg.get("groups", []) if g["key"] == m.get("group")), ""),
            "detail_url": m.get("detail_url", ""),
            "mil_note": m.get("note", ""),
            "source_url": m_meta["source_url"],
            "source_org": m_meta["source_org"],
            "source_tier": m_meta["source_tier"],
            "source_title": m_meta["source_title"],
            "cross_checks": m_meta.get("cross_checks", []),
            "website": "",
        })

    codes = [r["code"] for r in rows]
    assert len(codes) == len(set(codes)), "院校 code 必须唯一"
    names = [r["name"] for r in rows]
    assert len(names) == len(set(names)), "院校名称必须唯一（军校新旧名不得并存）"
    out = {
        "meta": {
            "version": 2,
            "source": "教育部《全国普通高等学校名单》+ 教育部 985/211 权威清单 + 阳光高考 2026 军队院校招生名单（22 所）",
            "national_count": len(national),
            "elite_count": len(elite),
            "total": len(rows),
            "military_count": sum(1 for r in rows if r["is_military"]),
            "military_source_url": m_meta["source_url"],
            "military_data_date": m_meta["data_date"],
            "note": "唯一院校身份真源。code 为主键：普通高校用教育部标识码，军校用稳定虚拟码（MIL_*）。军校 in_national_list=False、in_general_pool=False，现役名称为准、旧名作 alias。",
        },
        "universities": rows,
    }
    return out


def main() -> int:
    out = build()
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    m = out["meta"]
    print(f"统一院校主数据：{m['total']} 所（国家名单 {m['national_count']} + 特例 {m['total'] - m['national_count']}）")
    print(f"985: {sum(1 for u in out['universities'] if u['is_985'])} 所，军校: {m['military_count']} 所（{m['military_data_date']} 阳光高考官方名单）")
    print(f"写出：{OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
