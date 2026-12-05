"""U4：高校就业质量年度报告候选 URL 发现（只发现，不自动转录）。

按已收录报告的来源规律（信息公开网 xxgk.* / 就业网 job.*、jyw.*），
对给定高校域名生成候选检索入口，抓取页面并解析含「就业质量年度报告」的链接。
输出候选清单供人工逐条核验转录——本脚本**不下载正文、不自动转录、不臆造数据**。

用法：
    cd backend
    python scripts/discover_employment_reports.py --list                    # 列出已收录高校
    python scripts/discover_employment_reports.py --domains job.example.edu.cn,xxgk.example.edu.cn
    python scripts/discover_employment_reports.py --domains ... --commit    # 写候选清单 JSON
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DATA = os.path.join(os.path.dirname(__file__), "..", "data")
REPORTS_JSON = os.path.join(DATA, "employment_reports.json")
OUT = os.path.join(DATA, "employment_report_candidates.json")

# 报告标题关键词（与 employment_reports.json 现有 report_title 口径一致）
TITLE_KW = ("就业质量年度报告", "毕业生就业质量报告", "就业质量报告")
HREF_RE = re.compile(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', re.I | re.S)
TAG_RE = re.compile(r"<[^>]+>")


def enrolled_universities() -> list[str]:
    with open(REPORTS_JSON, encoding="utf-8") as f:
        doc = json.load(f)
    return sorted({(r.get("university") or "").strip()
                   for r in doc.get("reports", []) if r.get("university")})


def candidate_entry_urls(domain: str) -> list[str]:
    """按域名生成候选检索入口（信息公开网搜索 / 就业网报告栏目）。"""
    domain = domain.strip().strip("/")
    if not domain:
        return []
    base = domain if domain.startswith(("http://", "https://")) else "https://" + domain
    paths = ["/", "/xxgk/", "/jyw/", "/job/", "/info/", "/search.jsp?wbtreeid=1001"]
    return [base.rstrip("/") + p for p in paths]


def parse_report_links(html: str, base_url: str) -> list[dict]:
    """从页面 HTML 解析含报告关键词的链接（纯函数，便于离线测试）。"""
    out = []
    for href, text in HREF_RE.findall(html or ""):
        label = TAG_RE.sub("", text).strip()
        if not any(k in label for k in TITLE_KW):
            continue
        url = urllib.parse.urljoin(base_url, href)
        if not url.startswith(("http://", "https://")):
            continue
        out.append({"title": label[:120], "url": url})
    # 去重
    seen, uniq = set(), []
    for x in out:
        if x["url"] not in seen:
            seen.add(x["url"])
            uniq.append(x)
    return uniq


def _http_get(url: str, timeout: int = 15) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Xuefinder)"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read(2 * 1024 * 1024)
    for enc in ("utf-8", "gb18030"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def discover(domains: list[str], timeout: int = 15) -> dict:
    candidates: list[dict] = []
    errors: list[dict] = []
    for domain in domains:
        for entry in candidate_entry_urls(domain):
            try:
                html = _http_get(entry, timeout=timeout)
            except Exception as exc:  # noqa: BLE001 - 单入口失败隔离
                errors.append({"entry": entry, "error": f"{type(exc).__name__}: {exc}"})
                continue
            for link in parse_report_links(html, entry):
                candidates.append({**link, "domain": domain, "entry": entry})
    return {
        "ok": True,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "disclaimer": "仅候选链接，需人工逐条核验后按 employment_reports.json schema 转录；不自动转录。",
        "domains": domains, "candidates": candidates,
        "errors": errors[:20], "error_count": len(errors),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="U4 就业报告候选 URL 发现")
    ap.add_argument("--domains", help="待发现高校域名（逗号分隔，如 job.xidian.edu.cn）")
    ap.add_argument("--list", action="store_true", help="列出已收录高校")
    ap.add_argument("--commit", action="store_true", help="写候选清单 JSON（默认只打印）")
    ap.add_argument("--timeout", type=int, default=15)
    args = ap.parse_args(argv)
    if args.list:
        for u in enrolled_universities():
            print(u)
        return 0
    if not args.domains:
        print("请提供 --domains 或使用 --list", file=sys.stderr)
        return 2
    domains = [d.strip() for d in args.domains.split(",") if d.strip()]
    rep = discover(domains, timeout=args.timeout)
    if args.commit:
        with open(OUT, "w", encoding="utf-8") as f:
            json.dump(rep, f, ensure_ascii=False, indent=2)
            f.write("\n")
        print(f"候选 {len(rep['candidates'])} 条，写入 {OUT}")
    else:
        print(json.dumps(rep, ensure_ascii=False, indent=2, default=str)[:4000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
