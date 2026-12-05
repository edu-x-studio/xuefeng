"""G1 地基：构建统一院校主数据表（unified_universities.json）。

三套名单归一到教育部院校标识码（code）这个稳定主键：
- 底表：universities_national.json（2868 所，教育部《全国普通高等学校名单》，code 齐全）；
- 覆盖层：universities.json（112 所 985/211 权威清单，补 tier/short/belong）；
- 特例：elite 中不在普通高校名单的院校（军校 + 异地办学同名校）用稳定虚拟 code 补齐，
  标注 in_national_list=False，is_military=True（军校）。

生成物 ``data/unified_universities.json`` 是下游（院线 university_code / 推荐 / 军校 /
专业组）唯一院校身份真源。脚本幂等，可反复重跑。

用法：cd backend && python scripts/build_unified_universities.py
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DATA = os.path.join(os.path.dirname(__file__), "..", "data")
OUT = os.path.join(DATA, "unified_universities.json")

# elite 中不在教育部普通高校名单的院校 → 稳定虚拟 code + 分类
# 军校不属教育部普通高校序列；中国石油/地质大学在名单里带校区写法，此处是总称条目。
SPECIAL_CODES = {
    # 军队院校（G3a）：不属教育部普通高校序列，稳定虚拟码 MIL_*；2026 面向高考招生的主体院校。
    # 注：军校名称以当年军队人才网/省考试院提前批计划为准，位次仅供参考（需政审/体检/面试）。
    "国防科学技术大学": ("MIL_NUDT", "military"),
    "第二军医大学": ("MIL_2MMU", "military"),     # 海军军医大学（旧名）
    "第四军医大学": ("MIL_4MMU", "military"),     # 空军军医大学（旧名）
    "海军军医大学": ("MIL_NMU", "military"),
    "空军军医大学": ("MIL_AFMU", "military"),
    "陆军工程大学": ("MIL_ACE", "military"),
    "海军工程大学": ("MIL_NUE", "military"),
    "空军工程大学": ("MIL_AFE", "military"),
    "火箭军工程大学": ("MIL_RPE", "military"),
    "信息工程大学": ("MIL_IEU", "military"),       # 战略支援部队信息工程大学
    "武警工程大学": ("MIL_PAPEU", "military"),
    "陆军军事交通学院": ("MIL_AMTC", "military"),
    "海军大连舰艇学院": ("MIL_DLNA", "military"),
    "空军航空大学": ("MIL_AVU", "military"),
    "中国石油大学": ("VG_CNPC", "virtual_group"),
    "中国地质大学": ("VG_CUG", "virtual_group"),
}


def build() -> dict:
    with open(os.path.join(DATA, "universities_national.json"), encoding="utf-8") as f:
        national = json.load(f)["universities"]
    with open(os.path.join(DATA, "universities.json"), encoding="utf-8") as f:
        elite = json.load(f)["universities"]
    elite_by_name = {u["name"]: u for u in elite}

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
            "website": u.get("website", ""),
        })

    # elite 中不在普通高校名单的院校
    for name, e in elite_by_name.items():
        if name in national_names:
            continue
        code, kind = SPECIAL_CODES.get(name, ("X_" + str(abs(hash(name)) % 10**8), "special"))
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
            "is_military": kind == "military",
            "identity_type": kind,
            "website": "",
        })

    # G3a：独立军校池——SPECIAL_CODES 中 is_military 且尚未写入的院校（多不在 elite 名单）。
    # 军校按提前批特殊口径管理：in_national_list=False、in_general_pool=False，不混入普通池。
    written_names = {r["name"] for r in rows}
    for name, (code, kind) in SPECIAL_CODES.items():
        if kind != "military" or name in written_names:
            continue
        rows.append({
            "code": code, "name": name, "short": "", "province": "", "city": "",
            "level": "本科", "nature": "公办", "category": "军事", "belong": "军队",
            "is_985": False, "is_211": False, "is_dfc": False,
            "in_national_list": False, "in_elite_list": False,
            "is_military": True, "identity_type": "military",
            "in_general_pool": False, "website": "",
        })

    codes = [r["code"] for r in rows]
    assert len(codes) == len(set(codes)), "院校 code 必须唯一"
    out = {
        "meta": {
            "version": 1,
            "source": "教育部《全国普通高等学校名单》+ 教育部 985/211 权威清单",
            "national_count": len(national),
            "elite_count": len(elite),
            "total": len(rows),
            "military_count": sum(1 for r in rows if r["is_military"]),
            "note": "唯一院校身份真源。code 为主键：普通高校用教育部标识码，军校/同名总称用稳定虚拟码（MIL_*/VG_*）。军校 in_national_list=False。",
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
    print(f"985: {sum(1 for u in out['universities'] if u['is_985'])} 所，军校: {m['military_count']} 所")
    print(f"写出：{OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
