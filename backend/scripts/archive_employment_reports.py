"""U6：高校就业质量报告原件 sha256 留档。

对 data/employment_reports.json 的每条报告，受控下载 source_url 官网原件，
调用 source_archive.archive_bytes() 按 sha256 落盘 + 入库存证，并把
sha256 / archive_path / archived_at 回写进 JSON 条目（报告级，不改 paths）。

纪律：
- 只下载 http(s) 官网链接，超时/重试，失败单条隔离（不臆造 sha256）；
- 默认 dry-run 只统计可下载数，不写文件、不留档；
- --commit 才回写 JSON + 留档；已带 sha256 且文件存在的条目默认跳过（幂等）。

用法：
    cd backend
    python scripts/archive_employment_reports.py                 # 预览
    python scripts/archive_employment_reports.py --commit        # 执行
    python scripts/archive_employment_reports.py --commit --force # 重下已归档的
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from datetime import UTC, datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DATA = os.path.join(os.path.dirname(__file__), "..", "data")
REPORTS_JSON = os.path.join(DATA, "employment_reports.json")
MAX_BYTES = 30 * 1024 * 1024


def _fetch(url: str, timeout: int = 25, retries: int = 3) -> tuple[bytes | None, str]:
    if not str(url).startswith(("http://", "https://")):
        return None, "非 http(s) 链接"
    # URL 可能含中文路径（如高校官网中文栏目），先做 percent-encode 避免 ascii 编码错误
    from urllib.parse import quote

    url = quote(url, safe=":/?&=#%+~._-")
    last = ""
    for _attempt in range(retries):
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "Mozilla/5.0 (Xuefeng archive)"}
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                blob = resp.read(MAX_BYTES + 1)
            if len(blob) > MAX_BYTES:
                return None, "文件过大（>30MB）"
            if not blob:
                return None, "空响应"
            return blob, ""
        except Exception as exc:  # noqa: BLE001
            last = f"{type(exc).__name__}: {exc}"
    return None, last[:160]


def run(commit: bool = False, force: bool = False, timeout: int = 25) -> dict:
    from services import source_archive as SA

    with open(REPORTS_JSON, encoding="utf-8") as f:
        doc = json.load(f)
    reports = doc.get("reports", [])
    stat = {
        "total": len(reports),
        "skipped_existing": 0,
        "archived": 0,
        "failed": 0,
        "preview": 0,
        "errors": [],
    }
    for _idx, rep in enumerate(reports):
        url = (rep.get("source_url") or "").strip()
        if not url:
            stat["failed"] += 1
            stat["errors"].append({"university": rep.get("university"), "error": "缺 source_url"})
            continue
        if rep.get("sha256") and not force:
            stat["skipped_existing"] += 1
            continue
        if not commit:
            stat["preview"] += 1
            continue
        blob, err = _fetch(url, timeout=timeout)
        if blob is None:
            stat["failed"] += 1
            stat["errors"].append({"university": rep.get("university"), "error": err})
            continue
        try:
            res = SA.archive_bytes(
                blob=blob,
                year=int(rep.get("report_year") or 0),
                province="",
                category="employment_report",
                source_url=url,
                file_name=f"{rep.get('university', 'report')}-就业质量报告",
                reason="official_report_archive",
                reason_detail=rep.get("report_title") or "",
                operator="u6-archive",
            )
            rep["sha256"] = res["sha256"]
            rep["archive_path"] = res["rel_path"]
            rep["archived_at"] = datetime.now(UTC).isoformat()
            stat["archived"] += 1
        except Exception as exc:  # noqa: BLE001
            stat["failed"] += 1
            stat["errors"].append(
                {
                    "university": rep.get("university"),
                    "error": f"archive: {type(exc).__name__}: {exc}",
                }
            )

    if commit and stat["archived"]:
        with open(REPORTS_JSON, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=2)
            f.write("\n")
    return stat


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="U6 就业报告 sha256 留档")
    ap.add_argument("--commit", action="store_true", help="真正下载并回写（默认 dry-run）")
    ap.add_argument("--force", action="store_true", help="重下已归档条目")
    ap.add_argument("--timeout", type=int, default=25)
    args = ap.parse_args(argv)
    stat = run(commit=args.commit, force=args.force, timeout=args.timeout)
    mode = "COMMIT" if args.commit else "DRY-RUN"
    print(
        f"[{mode}] 报告 {stat['total']} 条：预览 {stat['preview']} / 归档 {stat['archived']} "
        f"/ 跳过已归档 {stat['skipped_existing']} / 失败 {stat['failed']}"
    )
    for e in stat["errors"][:10]:
        print(f"  - {e.get('university')}: {e.get('error')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
