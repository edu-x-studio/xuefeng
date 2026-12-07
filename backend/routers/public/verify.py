"""公开 API verify 域路由（G5 从 main.py 拆分）。"""

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from db import repository as repo
from services import admission as A
from services import content as C
from services import equiv_score as E
from services import recommend as R
from services import verdict as VD
from services import verify as V

from ._common import (  # noqa: F401
    ClientSyncRequest,
    VerifyBatchRequest,
    VerifyRequest,
)

router = APIRouter()


@router.post("/api/verify")
def verify(req: VerifyRequest) -> dict[str, Any]:
    major = next((m for m in C.MAJORS if m["name"] == req.major_name), None)
    if not major:
        raise HTTPException(status_code=404, detail=f"未找到专业：{req.major_name}")
    result = V.verify_major_entry(req.province, req.subject, req.user_rank, major)
    if not result["ok"]:
        raise HTTPException(status_code=404, detail=result["error"])
    best = result.get("best_reachable") or {}
    repo.record_event(
        "verify",
        province=req.province,
        subject=req.subject,
        user_rank=req.user_rank,
        major_name=req.major_name,
        alignment=result.get("alignment", ""),
        best_tier=best.get("tier", ""),
    )
    return result


@router.post("/api/verify/batch")
def verify_batch(req: VerifyBatchRequest) -> dict[str, Any]:
    """P1→P2 打通：一次核验多个专业（诊断画布的推荐方向 / 数据侧冲稳保列表）。

    结果按「冲突 → 需谨慎 → 一致」排序，让用户先看风险项。
    """
    names = [n.strip() for n in req.major_names if isinstance(n, str) and n.strip()]
    if not names:
        raise HTTPException(status_code=400, detail="major_names 不能为空")
    if len(names) > V.MAX_BATCH:
        raise HTTPException(status_code=400, detail=f"单次最多核验 {V.MAX_BATCH} 个专业")

    index = {m["name"]: m for m in C.MAJORS}
    picked = [n for n in names if n in index]
    unknown = [n for n in names if n not in index]
    if not picked:
        raise HTTPException(status_code=404, detail=f"未找到专业：{unknown[0]}")

    result = V.verify_many(req.province, req.subject, req.user_rank, [index[n] for n in picked])
    if not result["ok"]:
        raise HTTPException(status_code=400, detail=result["error"])
    if unknown:
        result["unknown"] = unknown

    for r in result["results"]:
        best = r.get("best_reachable") or {}
        repo.record_event(
            "verify",
            province=req.province,
            subject=req.subject,
            user_rank=req.user_rank,
            major_name=r["major"],
            alignment=r["reachability"],
            best_tier=best.get("tier", ""),
        )
    s = result["summary"]
    repo.record_event(
        "verify_batch",
        province=req.province,
        subject=req.subject,
        user_rank=req.user_rank,
        major_name=f"{len(result['results'])}个专业",
        alignment=f"不可及{s['out_of_reach']}/低{s['low']}/一本{s['mid']}/高{s['high']}",
    )
    return result


@router.get("/api/equiv/years")
def equiv_years(province: str, subject: str) -> dict[str, Any]:
    """某省/科类可用年份：官方省控线年 + 估算基线年 + 可选的一分一段表年。"""
    return {
        "ok": True,
        "province": province,
        "subject": subject,
        "years": E.available_years(province, subject),
    }


@router.get("/api/equiv/curve")
def equiv_curve(
    province: str, subject: str, year: int = Query(..., ge=2000, le=2100)
) -> dict[str, Any]:
    """某年「位次 → 分数」锚点曲线（一分一段的稀疏近似）。"""
    r = E.curve(province, subject, year)
    if not r["ok"]:
        raise HTTPException(status_code=404, detail=r["error"])
    return r


@router.get("/api/equiv/convert")
def equiv_convert(
    province: str,
    subject: str,
    year: int = Query(..., ge=2000, le=2100),
    target_year: int = Query(..., ge=2000, le=2100),
    score: float = Query(None, ge=0, le=750),
    rank: int = Query(None, ge=1, le=A.MAX_USER_RANK),
    method: str = Query("rank", pattern="^(rank|percentile)$"),
) -> dict[str, Any]:
    """跨年等位分换算：分数/位次 → 目标年的等效分数与位次。

    score 与 rank 至少给一个（同时给出以 rank 为准）。
    method=rank（同位次等效分，默认）或 percentile（按考生规模归一，需 cohort_size）。
    """
    r = E.convert(province, subject, year, target_year, score=score, rank=rank, method=method)
    if not r["ok"]:
        code = 404 if "暂无" in r["error"] else 400
        raise HTTPException(status_code=code, detail=r["error"])
    repo.record_event(
        "equiv",
        province=province,
        subject=subject,
        user_rank=r["from"]["rank"],
        alignment=f"{year}->{target_year}",
    )
    return r


@router.get("/api/verdict")
def verdict(
    province: str, subject: str, user_rank: int = Query(..., gt=0, le=A.MAX_USER_RANK)
) -> dict[str, Any]:
    """位次 → 一句判断 + 放弃/主攻/保底三个动作。

    与 `/api/recommend/schools` 的区别：那个给「池子」，这个给「结论」。
    结论页不铺口径，来源与沿用年份收在 basis 一行。
    """
    r = VD.build(province=province, subject=subject, user_rank=user_rank)
    if not r["ok"]:
        code = 404 if "暂无" in r["error"] else 400
        raise HTTPException(status_code=code, detail=r["error"])
    repo.record_event(
        "verdict",
        province=province,
        subject=subject,
        user_rank=user_rank,
        best_tier=r.get("case") or "",
    )
    return r


@router.get("/api/recommend/schools")
def recommend_schools(
    province: str,
    subject: str,
    user_rank: int = Query(..., gt=0, le=A.MAX_USER_RANK),
    major_name: str | None = None,
    limit: int = Query(12, ge=1, le=R.MAX_LIMIT),
    nature: str | None = None,
    category: str | None = None,
    q: str | None = None,
    prefer_local: bool = True,
) -> dict[str, Any]:
    """按位次给出 冲/稳/保 三档院校清单（教育部 2868 所名单 + 各省批次门槛位次）。"""
    r = R.recommend_schools(
        province=province,
        subject=subject,
        user_rank=user_rank,
        major_name=major_name,
        limit=limit,
        nature=nature,
        category=category,
        q=q,
        prefer_local=prefer_local,
    )
    if not r["ok"]:
        code = 404 if "暂无" in r["error"] else 400
        raise HTTPException(status_code=code, detail=r["error"])
    top = next((t for t in r["tiers"] if t["level"] != "不可及"), None)
    repo.record_event(
        "recommend",
        province=province,
        subject=subject,
        user_rank=user_rank,
        major_name=major_name or "",
        best_tier=top["tier"] if top else "",
    )
    return r
