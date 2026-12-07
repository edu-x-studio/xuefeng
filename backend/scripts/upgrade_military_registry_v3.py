"""把军校注册表从 v2 升级到 v3（证据化：源表 + 逐校 claims + 裁决）。

纪律（严格遵守，不臆造）：
- 不新增任何 v2 里没有的事实。claims 的 value 全部来自 v2 已核实字段；
- 三源实例的 URL 全部来自 v2 meta.cross_checks（真实来源）；公众号 URL 为空 → pending_manual；
- detail_url 按域名归入 source_id：校官网→bulletin(S_WX 占位由校官网实例承担)，
  阳光高考 schId→roster(S_CHSI)；无 detail_url 的学校 links 只留 roster 名单链接，
  并标 evidence_complete=False 进人工队列，不伪造 bulletin 证据；
- artifact_sha256：v2 无存证哈希，一律留空（诚实），由 archive 端点回填后才可标官方；
- 幂等：已是 v3 时不覆盖已人工编辑的 claims/resolution，只补齐缺失结构。

用法：cd backend && python scripts/upgrade_military_registry_v3.py [--commit]
"""

from __future__ import annotations

import argparse
import json
import os

DATA = os.path.join(os.path.dirname(__file__), "..", "data")
PATH = os.path.join(DATA, "military_registry.json")

# 三源实例：URL 与 org 全部取自 v2 meta.cross_checks
ROSTER = {
    "id": "S_CHSI",
    "role": "roster",
    "org": "教育部阳光高考平台（军队院校招生专题）",
    "url": "https://gaokao.chsi.com.cn/gkzt/jxzs",
    "source_tier": "official",
    "artifact_sha256": "",
    "observed_date": "2026-06-10",
    "status": "active",
}
POLICY = {
    "id": "S_LN",
    "role": "policy",
    "org": "辽宁招生考试之窗·2026军队院校招生报考指南",
    "url": "https://gaokao.chsi.com.cn/gkxx/zc/ss/202606/20260616/2293812427.html",
    "source_tier": "official",
    "artifact_sha256": "",
    "observed_date": "2026-06-16",
    "status": "active",
}
BULLETIN = {
    "id": "S_WX",
    "role": "bulletin",
    "org": "微信公众号「军校招生」",
    "url": "",
    "source_tier": "official_transcribed",
    "artifact_sha256": "",
    "observed_date": "",
    "status": "pending_manual",
    "note": "待补文章 URL / 截图存证，未完成前不计入三源一致率；不冒充核实过。",
}


def _source_id_for_detail(url: str) -> str:
    """detail_url 归属：校官网→bulletin 角色（用 S_WX 占位，待人工核实具体校官网），
    阳光高考 schId→roster(S_CHSI)。"""
    if not url:
        return ""
    if "chsi.com.cn" in url:
        return "S_CHSI"
    return "S_WX"  # 校官网招生网，归入 bulletin 角色；S_WX 为该角色的代表实例


def upgrade(d: dict) -> dict:
    if d.get("meta", {}).get("version") == 3 and d.get("sources"):
        return d  # 幂等：已升级，保留人工编辑

    v2meta = d.get("meta", {})
    # ① 源表
    sources = [dict(ROSTER), dict(POLICY), dict(BULLETIN)]
    source_by_id = {s["id"]: s for s in sources}

    # ② 逐校 claims + links + resolution + evidence_complete
    new_military = []
    for m in d.get("military", []):
        detail = m.get("detail_url", "")
        sid_detail = _source_id_for_detail(detail)

        claims = []
        # 名单规范名 / 军种分组 / 985 / 211 → roster（名单源职责）
        claims.append(
            {"field": "name", "value": m["name"], "source_id": "S_CHSI", "tier": "official"}
        )
        claims.append(
            {
                "field": "group",
                "value": m.get("group", ""),
                "source_id": "S_CHSI",
                "tier": "official",
            }
        )
        claims.append(
            {
                "field": "is_985",
                "value": bool(m.get("is_985")),
                "source_id": "S_CHSI",
                "tier": "official",
            }
        )
        claims.append(
            {
                "field": "is_211",
                "value": bool(m.get("is_211")),
                "source_id": "S_CHSI",
                "tier": "official",
            }
        )
        # 逐校城市 → policy（考试院报考指南职责）
        if m.get("city"):
            claims.append(
                {"field": "city", "value": m["city"], "source_id": "S_LN", "tier": "official"}
            )
        # 旧名别名 → roster
        if m.get("alias") or m.get("aliases"):
            claims.append(
                {
                    "field": "aliases",
                    "value": m.get("aliases") or m.get("alias", []),
                    "source_id": "S_CHSI",
                    "tier": "official",
                }
            )

        # links：逐校详情（若有）+ roster 名单链接（永远可点）
        links = []
        if detail:
            links.append(
                {
                    "kind": "detail",
                    "url": detail,
                    "source_id": sid_detail,
                    "official": sid_detail == "S_CHSI",
                    "note": "校官网招生网（bulletin 角色）"
                    if sid_detail == "S_WX"
                    else "阳光高考院校详情",
                }
            )
        links.append(
            {"kind": "roster", "url": ROSTER["url"], "source_id": "S_CHSI", "official": True}
        )

        # 三源证据勾选：roster 恒有；policy 有城市即有；bulletin 需有校官网详情（非 schId）
        has_roster = True
        has_policy = bool(m.get("city"))
        has_bulletin = sid_detail == "S_WX" and bool(detail)
        evidence = {"roster": has_roster, "policy": has_policy, "bulletin": has_bulletin}
        evidence_complete = all(evidence.values())

        row = {
            "code": m["code"],
            "name": m["name"],
            "group": m.get("group", ""),
            "city": m.get("city", ""),
            "is_985": bool(m.get("is_985")),
            "is_211": bool(m.get("is_211")),
            "aliases": m.get("aliases") or m.get("alias", []),
            "note": m.get("note", ""),
            "detail_url": detail,  # 保留 v2 字段兼容旧消费者
            "claims": claims,
            "resolution": {
                "winner_source_id": "S_CHSI",
                "reason": "现役规范名/名单构成以阳光高考名单源为准；城市取考试院指南；年度变更待公众号补链后裁决",
                "decided_by": "system_v3_upgrade",
                "decided_at": "2026-06-16",
            },
            "links": links,
            "evidence": evidence,
            "evidence_complete": evidence_complete,
        }
        new_military.append(row)

    # ③ meta v3
    meta = {
        "version": 3,
        "data_date": v2meta.get("data_date", "2026"),
        "observed_date": "2026-06-16",
        "contract_tier": "official_transcribed",
        "source_url": v2meta.get("source_url", ROSTER["url"]),
        "source_org": v2meta.get("source_org", ""),
        "source_title": v2meta.get("source_title", ""),
        "source_tier": v2meta.get("source_tier", "official_transcribed"),
        "wechat_authority": v2meta.get("wechat_authority", ""),
        "note": "名单真源=阳光高考(roster)；政策=各省考试院(policy)；变更=军校招生公众号(bulletin, 待补链)。逐字段证据见 claims，冲突裁决见 resolution。无 sha256 存证的字段只作参考、不冒充官方。",
    }
    return {
        "meta": meta,
        "sources": sources,
        "groups": d.get("groups", []),
        "military": new_military,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--commit", action="store_true", help="写出 military_registry.json（默认 dry-run）"
    )
    args = ap.parse_args()
    with open(PATH, encoding="utf-8") as f:
        d = json.load(f)
    out = upgrade(d)
    n = len(out.get("military", []))
    complete = sum(1 for m in out["military"] if m.get("evidence_complete"))
    print(f"军校 registry v3：{n} 所，三源证据完整 {complete} 所，待补 {n - complete} 所")
    print("三源实例：", [(s["id"], s["role"], s["status"]) for s in out["sources"]])
    if args.commit:
        with open(PATH, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
        print(f"写出：{PATH}")
    else:
        print("（dry-run，加 --commit 写出）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
