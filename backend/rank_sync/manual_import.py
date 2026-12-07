"""U1：一分一段人工转录导入（不 OCR、不臆造、强校验后才落库）。

针对纯图片页省份（福建/河南/四川/贵州/云南/天津/甘肃/山西等），由运营按
``scripts/export_manual_template.py`` 导出的 CSV 模板逐行转录，本模块：
1. 读 CSV（每行：科类,分数,本段人数,累计人数）；
2. 走与自动适配器**同一条** ``common.validate_rows`` 强校验
   （分数严格降序、累计=前项+本段、行宽一致）；
3. 校验通过才组装成 doc（``{meta, subjects:{科类:{rows}}}``）并落盘 + 写库；
4. 校验不过整份拒收、不写半份文件。

用法：
    python -m rank_sync.manual_import 河南 2026 data/rank_tables/manual/2026/河南.csv --dry-run
    python -m rank_sync.manual_import 河南 2026 data/rank_tables/manual/2026/河南.csv --commit
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from rank_sync import common as RSC

ROOT = Path(__file__).resolve().parents[1]
MANUAL_DIR = ROOT / "data" / "rank_tables" / "manual"


def read_template(path: str | Path) -> dict[str, list[list[int]]]:
    """读 CSV 模板 → {科类: [[score, seg, cum], ...]}（保持文件行序）。"""
    p = Path(path)
    if not p.exists():
        raise ValueError(f"模板文件不存在：{p}")
    out: dict[str, list[list[int]]] = {}
    with open(p, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        required = {"subject", "score", "segment", "cumulative"}
        if not reader.fieldnames or not required <= set(reader.fieldnames):
            raise ValueError(f"模板缺列：需要 {sorted(required)}，实际 {reader.fieldnames}")
        for i, row in enumerate(reader, start=2):
            subject = (row.get("subject") or "").strip()
            try:
                rec = [int(str(row[k]).strip()) for k in ("score", "segment", "cumulative")]
            except (ValueError, TypeError, KeyError) as exc:
                raise ValueError(f"第 {i} 行数值非法：{exc}") from exc
            out.setdefault(subject, []).append(rec)
    if not out:
        raise ValueError("模板无任何数据行")
    return out


def build_doc(
    province: str,
    year: int,
    by_subject: dict[str, list[list[int]]],
    *,
    source_url: str = "",
    note: str = "",
) -> dict:
    """强校验全部科类后组装 doc；任一科类不过即整份拒收。"""
    subjects: dict[str, dict] = {}
    for subject, rows in by_subject.items():
        RSC.validate_rows(rows)  # 不过抛 ValueError → 整份拒收
        subjects[subject] = {"rows": rows, "top_note": note[:500]}
    meta = {
        "year": int(year),
        "province": province,
        "data_source": "official",  # 人工从官方公告/文本镜像逐行转录
        "source_url": source_url,
        "input_mode": "manual_transcription",  # 明确人工转录，非 OCR、非自动
        "columns": 3,
        "note": note[:500],
    }
    return {"meta": meta, "subjects": subjects}


def import_template(
    province: str,
    year: int,
    path: str | Path,
    *,
    commit: bool = False,
    source_url: str = "",
    note: str = "",
) -> dict:
    report: dict = {
        "ok": False,
        "province": province,
        "year": year,
        "file": str(path),
        "committed": False,
    }
    try:
        by_subject = read_template(path)
        report["parsed_subjects"] = {s: len(r) for s, r in by_subject.items()}
        doc = build_doc(province, year, by_subject, source_url=source_url, note=note)
    except ValueError as exc:
        report["error"] = str(exc)
        return report
    report["ok"] = True
    report["validated_rows"] = sum(len(r) for r in by_subject.values())
    if not commit:
        report["dry_run"] = True
        return report
    saved = RSC.save(doc)
    from services import rank_store

    db = rank_store.import_doc(doc, source="manual_transcription")
    report.update({"committed": True, "saved": str(saved), "db": db})
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="U1 一分一段人工转录导入（强校验，不 OCR）")
    ap.add_argument("province")
    ap.add_argument("year", type=int)
    ap.add_argument("csv_path")
    ap.add_argument("--source-url", default="")
    ap.add_argument("--note", default="人工从官方公告/文本镜像逐行转录")
    ap.add_argument("--commit", action="store_true", help="默认 dry-run；加此参数才落盘+写库")
    args = ap.parse_args(argv)
    rep = import_template(
        args.province,
        args.year,
        args.csv_path,
        commit=args.commit,
        source_url=args.source_url,
        note=args.note,
    )
    print(json.dumps(rep, ensure_ascii=False, indent=2, default=str))
    return 0 if rep.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
