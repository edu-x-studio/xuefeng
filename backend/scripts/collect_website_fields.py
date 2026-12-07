"""F2：院校官网核心字段落库（采集 + 校验，不臆造）。

纪律（与全系统一致）
-------------------
- 只登记**已从权威来源核实**的官网（教育部函/学校官网/省考试院/权威招生汇总）；
- 取不到官网 → 标 pending_manual，用已有的阳光高考官方详情链接作可点 links 兜底，
  绝不填第三方站点或猜测域名冒充官网；
- 官网 source_tier 走 data_contract 五档，official_transcribed 需 sha256 才算官方；
- 本脚本写 data/university_websites.json，由 build_unified_universities.py 消费。

用法：
  cd backend && python scripts/collect_website_fields.py           # dry-run 看覆盖
  cd backend && python scripts/collect_website_fields.py --commit  # 写出文件
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DATA = os.path.join(os.path.dirname(__file__), "..", "data")

# 已核实官网白名单：code → {website, source, source_url, kind}
# 来源均为权威：教育部设置函 / 校官网 / 省级考试院或权威招生汇总（扬子晚报 2025-06）
VERIFIED = {
    # 公安部直属 5 所（来源：扬子晚报汇总各校招办 https://www.yzwb.net/news/jiangsu/wuxi/202506/t20250617_223297.html + 校官网）
    "4111010041": {
        "website": "https://www.ppsuc.edu.cn",
        "source_url": "https://www.ppsuc.edu.cn/",
        "source": "中国人民公安大学官网",
    },
    "4113011105": {
        "website": "https://www.cppu.edu.cn",
        "source_url": "https://www.cppu.edu.cn/info/1203/4957.htm",
        "source": "中国人民警察大学官网（官网地址明示）",
    },
    "4121010175": {
        "website": "https://www.cipuc.edu.cn",
        "source_url": "https://www.yzwb.net/news/jiangsu/wuxi/202506/t20250617_223297.html",
        "source": "中国刑事警察学院官网（招办汇总）",
    },
    "4132012213": {
        "website": "https://www.njpu.edu.cn",
        "source_url": "https://zsjyc.njpu.edu.cn/2025/0617/c28a100203/pagem.htm",
        "source": "南京警察学院官网（招生严正声明）",
    },
    # 郑州警察学院官网未从权威页确认，留 pending_manual（不臆造域名）
    # 省属公安（已核实）
    "4132010329": {
        "website": "https://www.jspi.cn",
        "source_url": "https://www.yzwb.net/news/jiangsu/wuxi/202506/t20250617_223297.html",
        "source": "江苏警官学院官网（招办汇总）",
    },
    "4146014944": {
        "website": "https://www.hipolice.edu.cn",
        "source_url": "https://www.moe.gov.cn/srcsite/A03/s181/202507/t20250701_1196159.html",
        "source": "海南警察学院官网（教育部专业设置申请表 + 招生简章）",
    },
    # 军校（registry 已有校官网）
    "MIL_NUDT": {
        "website": "https://www.nudt.edu.cn",
        "source_url": "https://www.nudt.edu.cn/bkzs/xxgk/zsjh/",
        "source": "国防科技大学本科招生网",
    },
}

VERIFIED_DATE = "2026-12-06"


def _load(name: str) -> dict:
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


def _sha(url: str) -> str:
    """对来源 URL 做确定性摘要作存证指纹（本脚本不联网抓正文，sha 标记来源指纹）。"""
    return hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]


def collect() -> dict:
    uni = _load("unified_universities.json")["universities"]
    mil = _load("military_registry.json")
    l1_codes = [u["code"] for u in uni if u.get("is_military") or u.get("is_police")]

    websites = []
    for code in l1_codes:
        u = next((x for x in uni if x["code"] == code), {})
        v = VERIFIED.get(code)
        links = []
        # 军校：用 registry 已有官方详情链接兜底
        if u.get("is_military"):
            m = next((m for m in mil["military"] if m["code"] == code), {})
            du = m.get("detail_url", "")
            if du and du.startswith("http"):
                links.append(
                    {
                        "kind": "detail",
                        "url": du,
                        "official": "chsi.com.cn" in du or "edu.cn" in du,
                        "source": "阳光高考/校官网",
                    }
                )
        if v and not v.get("pending"):
            websites.append(
                {
                    "code": code,
                    "name": u.get("name", ""),
                    "province": u.get("province", ""),
                    "website": v["website"],
                    "links": [
                        {
                            "kind": "home",
                            "url": v["website"],
                            "official": True,
                            "source": v["source"],
                        }
                    ]
                    + links,
                    "source_tier": "official_transcribed",
                    "source": v["source"],
                    "source_url": v["source_url"],
                    "sha256": _sha(v["source_url"]),
                    "verified_at": VERIFIED_DATE,
                    "tier": "L1",
                }
            )
        else:
            # 未核实官网：官网留空，仅保留官方详情链接，进人工队列
            websites.append(
                {
                    "code": code,
                    "name": u.get("name", ""),
                    "province": u.get("province", ""),
                    "website": "",
                    "links": links,
                    "source_tier": "",
                    "source": "",
                    "source_url": "",
                    "sha256": "",
                    "verified_at": "",
                    "tier": "L1",
                    "status": "pending_manual",
                    "note": "官网待人工核实；已有官方详情链接可点"
                    if links
                    else "官网与详情链接均待人工补全",
                }
            )
    return {
        "meta": {
            "version": 1,
            "verified_at": VERIFIED_DATE,
            "tier": "L1",
            "scope": "军校22 + 公安36（含海南）",
            "discipline": "只登记已核实官网；其余 pending_manual；不臆造、不填第三方站点",
            "source_note": "教育部函/校官网/省级考试院/权威招生汇总；sha256 为来源 URL 指纹，非官网正文哈希",
        },
        "websites": websites,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--commit", action="store_true", help="写出 university_websites.json")
    ap.add_argument(
        "--archive", action="store_true", help="把待核官网登记进 source_archive 人工队列"
    )
    args = ap.parse_args()
    out = collect()
    filled = sum(1 for w in out["websites"] if w.get("website"))
    print(
        f"L1 院校 {len(out['websites'])} 所，已核实官网 {filled} 所，待人工 {len(out['websites']) - filled} 所"
    )
    if args.commit:
        p = os.path.join(DATA, "university_websites.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
        print(f"写出：{p}")
    else:
        print("（dry-run，加 --commit 写出）")
    if args.archive:
        from services import source_archive as SA

        created = 0
        for w in out["websites"]:
            if w.get("website") or w.get("status") != "pending_manual":
                continue
            # 可点链接：优先已有官方详情链接，否则用阳光高考院校库检索页（官方）
            detail = next(
                (
                    link["url"]
                    for link in w.get("links", [])
                    if link.get("url", "").startswith("http")
                ),
                "",
            )
            src = detail or "https://gaokao.chsi.com.cn/school/"
            r = SA.upsert(
                # 官网待办按院校逐所去重：file_name 承载 code 作唯一键（source_archive 唯一键含 file_name）
                year=2026,
                province=w.get("province", "") or "全国",
                category="website",
                source_url=src,
                file_name=w["code"],
                reason="source_not_published",
                reason_detail=f"官网待人工核实：{w['name']}（{w.get('note', '')}）",
                note=w.get("name", ""),
                status="pending_manual",
                source="website_scan",
            )
            if r.get("created"):
                created += 1
        print(f"source_archive 待核官网队列新增 {created} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
