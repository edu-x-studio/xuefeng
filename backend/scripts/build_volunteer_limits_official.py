"""把志愿数上限（政策事实）挂到各省考试院官方入口（P2 去第三方）。

输入：
- data/volunteer_limits.json   —— 30 省的本科批/专科批志愿数（事实数字，源自各省招生规定）
- data/exam_authorities.json   —— G0 的 31 省考试院官网（教育部 2025-12 官方清单）

输出：data/volunteer_limits_official.json
- 每省 ``source_url`` 指向本省考试院官网（官方域名，可点、稳定），
  ``data_source=official``；数字本身是各省招生规定的政策事实。
- 去掉原 xinshinet.com 第三方来源。链接指向考试院官网而非易失效的具体文章页，
  并诚实标注「以本省考试院当年规定为准」。

用法：python scripts/build_volunteer_limits_official.py [--commit]
默认 dry-run 只打印；--commit 才写文件。幂等，可反复重跑。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import UTC, datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services import exam_authorities as EA  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(HERE), "data")
SRC = os.path.join(DATA, "volunteer_limits.json")
OUT = os.path.join(DATA, "volunteer_limits_official.json")


def build() -> dict:
    with open(SRC, encoding="utf-8") as f:
        base = json.load(f)
    provinces = base.get("provinces", {})
    built = {}
    no_official = []
    for prov, item in provinces.items():
        home = EA.home(prov)
        ok = EA.is_official(home)
        if not ok:
            no_official.append(prov)
            continue
        e = dict(item)
        e["source_url"] = home  # 本省考试院官网（官方域名）
        e["source_org"] = EA.authority(prov)  # 官方机构名
        e["data_source"] = "official"
        e["source_is_official"] = True
        built[prov] = e
    return {
        "meta": {
            "reference_year": base.get("meta", {}).get("reference_year"),
            "data_date": datetime.now(UTC).strftime("%Y-%m-%d"),
            "source_type": "provincial_exam_authority",
            "source": "各省教育考试院招生规定（志愿个数为政策事实）；官方入口依据教育部 2025-12 公布的 31 省考试院网址清单",
            "source_url": EA.meta().get("source_url", ""),
            "note": "志愿个数是各省招生规定的政策事实，source_url 指向本省考试院官网供核验；每年可能调整，正式填报以本省考试院当年规定为准。已去除 xinshinet.com 第三方来源。",
            "authority_list_source": EA.meta().get("source", ""),
        },
        # 原 split_presets（冲/稳/保建议分布）属派生算法，保留但标 derived
        "split_presets": base.get("split_presets", {}),
        "split_presets_source": "derived",
        "provinces": built,
        "no_official_url": no_official,
    }


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--commit", action="store_true")
    args = p.parse_args(argv)
    out = build()
    print(
        json.dumps(
            {
                "provinces": len(out["provinces"]),
                "no_official_url": out["no_official_url"],
                "all_official": all(v["source_is_official"] for v in out["provinces"].values()),
                "sample": {
                    k: out["provinces"][k]["source_url"] for k in list(out["provinces"])[:3]
                },
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    if not args.commit:
        print("\n[预览] 未写文件。加 --commit 落盘。")
        return 0
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"\n[写入] {os.path.relpath(OUT, os.path.dirname(HERE))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
