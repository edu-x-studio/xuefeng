"""军校录取分（对应权威站点"录取分数"页，用户图2）。

纪律：
- 军校录取分与普通批 SchoolLine 不同构（考生类型=生长军官学员、选考科目组合、
  最高/平均/最低/特控线），独立存储，绝不塞进 SchoolLine 污染冲稳保；
- 分数只认官方转录：source_tier=official_transcribed 必须 source_url + sha256
  齐全才标"官方"，否则只显示"参考"（data_contract.can_be_official）；
- 不臆造：无官方原表时数据文件为空，前端显示"待核"并给逐校官网入口；
- 特控线用省考试院"特殊类型招生控制线"交叉校验，偏差超阈值进体检告警；
- 生长军官学员行永不进普通批 recommend（in_general_pool=False 一致）。
"""

from __future__ import annotations

import json
import os
from datetime import datetime

from services import data_contract as DC

_DATA = os.path.join(os.path.dirname(__file__), "..", "data", "military_scores.json")
_CONTROL = os.path.join(
    os.path.dirname(__file__), "..", "data", "admission_control_lines_2022_2026.json"
)


def _load() -> dict:
    # D2：DB 权威源唯一读取；military_scores.json 仅为构建期种子。
    from services import authoritative as AUTH

    doc = AUTH.doc("military_scores")
    if isinstance(doc, dict) and "scores" in doc:
        return doc
    return {"meta": {}, "scores": []}


def _save(d: dict, *, operator: str = "admin", reason: str = "") -> dict:
    """D2：写权威表 + data_changes 审计（不再写回 JSON 种子文件）。"""
    from services import authoritative as AUTH

    return AUTH.put(
        "military_scores", d, operator=operator, reason=reason or "军校录取分变更", action="patch"
    )


def all_scores() -> list[dict]:
    """对外查询用：每条带 grade/official_display 与特控线校验结果。"""
    rows = []
    for r in _load().get("scores", []):
        row = dict(r)
        url = r.get("source_url", "")
        sha = r.get("artifact_sha256", "")
        row["grade"] = DC.grade(r.get("source_tier", "estimated"))
        row["official_display"] = DC.can_be_official(
            r.get("source_tier", ""), source_url=url, sha256=sha
        )
        row["control_line_check"] = cross_check_control_line(
            r.get("province", ""), str(r.get("year", "")), r.get("control_line")
        )
        rows.append(row)
    return rows


def query(year: str = "", province: str = "", candidate_type: str = "") -> list[dict]:
    rows = all_scores()
    if year:
        rows = [r for r in rows if str(r.get("year")) == str(year)]
    if province:
        rows = [r for r in rows if r.get("province") == province]
    if candidate_type:
        rows = [r for r in rows if r.get("candidate_type") == candidate_type]
    return rows


def cross_check_control_line(province: str, year: str, value) -> dict:
    """与省考试院"特殊类型招生控制线"交叉校验；无省线数据返回 no_reference。"""
    if value in (None, ""):
        return {"status": "no_value", "detail": "未提供特控线"}
    try:
        with open(_CONTROL, encoding="utf-8") as f:
            ctrl = json.load(f)
        batch = (ctrl.get("by_year", {}).get(str(year), {}) or {}).get("batch_lines", {}) or {}
        prov = batch.get(province, {}) or {}
        ref = None
        for subj in prov.values():
            if not isinstance(subj, dict):
                continue
            one = subj.get("普通一本") or {}
            if "特殊类型" in str(one.get("line", "")):
                ref = one.get("score")
                break
        if ref is None:
            return {"status": "no_reference", "detail": f"{year} {province} 无特控线参考值"}
        diff = abs(int(value) - int(ref))
        return {
            "status": "ok" if diff <= 5 else "mismatch",
            "reference": ref,
            "diff": diff,
            "detail": "与省考试院特控线一致" if diff <= 5 else "与省考试院特控线偏差过大",
        }
    except Exception as exc:  # noqa: BLE001 - 校验失败不阻断查询
        return {"status": "error", "detail": f"{type(exc).__name__}: {exc}"}


def add_score(
    *,
    code: str,
    year: int,
    province: str,
    candidate_type: str,
    subject_combo: str,
    max_score: int,
    avg_score: int,
    min_score: int,
    control_line: int,
    source_url: str,
    source_tier: str = "official_transcribed",
    artifact_sha256: str = "",
    operator: str = "admin",
) -> dict:
    """管理端补录一条军校分数。无可点 source_url 拒收（不臆造）。"""
    if not code or not DC.website_is_clickable(source_url):
        return {"ok": False, "error": "必须提供真实军校 code 与可点官方来源 URL"}
    d = _load()
    row = {
        "code": code,
        "year": int(year),
        "province": province,
        "candidate_type": candidate_type or "生长军官学员",
        "subject_combo": subject_combo,
        "max_score": int(max_score),
        "avg_score": int(avg_score),
        "min_score": int(min_score),
        "control_line": int(control_line),
        "source_url": source_url,
        "source_tier": source_tier,
        "artifact_sha256": artifact_sha256,
        "recorded_by": operator,
        "recorded_at": datetime.now().isoformat(timespec="seconds"),
    }
    d.setdefault("scores", []).append(row)
    saved = _save(d, operator=operator, reason=f"军校 {code} {year} {province} 录取分补录")
    return {
        "ok": True,
        "row": row,
        "source": "db",
        "sha256": saved.get("sha256", ""),
        "official_display": DC.can_be_official(
            source_tier, source_url=source_url, sha256=artifact_sha256
        ),
    }


def coverage() -> dict:
    rows = _load().get("scores", [])
    official = sum(
        1
        for r in rows
        if DC.can_be_official(
            r.get("source_tier", ""),
            source_url=r.get("source_url", ""),
            sha256=r.get("artifact_sha256", ""),
        )
    )
    return {
        "total": len(rows),
        "official": official,
        "reference": len(rows) - official,
        "provinces": sorted({r.get("province", "") for r in rows if r.get("province")}),
        "years": sorted({str(r.get("year", "")) for r in rows if r.get("year")}),
        "candidate_types": sorted(
            {r.get("candidate_type", "") for r in rows if r.get("candidate_type")}
        ),
        "note": _load().get("meta", {}).get("note", ""),
    }
