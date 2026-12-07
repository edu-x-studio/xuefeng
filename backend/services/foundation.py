"""数据地基可见性（A0）：聚合 G0–G4 九类地基的真实覆盖，供管理端只读展示。

纪律：不重造判定逻辑——每个子项直接调用对应服务的 ``coverage()`` / ``contract()``，
管理端只做聚合与口径标注。任一子项失败都被隔离，不影响其余项展示。
"""

from __future__ import annotations

from services import (
    batch_taxonomy,
    data_contract,
    data_lineage,
    exam_authorities,
    freshness,
    major_catalog,
    special_admission,
    subject_registry,
    unified_universities,
)

# (key, 展示名, 服务模块)；顺序即前端卡片顺序
_FOUNDATION = (
    ("exam_authorities", "G0 考试院源", exam_authorities),
    ("unified_universities", "G1 院校统一 ID", unified_universities),
    ("special_admission", "G3a 特殊招生/军校", special_admission),
    ("major_catalog", "G3b 专业目录", major_catalog),
    ("subject_registry", "G3c 科类", subject_registry),
    ("batch_taxonomy", "G3d 批次", batch_taxonomy),
    ("freshness", "G3e 时效", freshness),
    ("data_contract", "G4 契约五档", data_contract),
    ("data_lineage", "G4 数据血统", data_lineage),
)


def overview() -> dict:
    """返回九类地基的真实覆盖，逐项隔离失败。"""
    items = []
    for key, label, svc in _FOUNDATION:
        fn = getattr(svc, "coverage", None) or getattr(svc, "contract", None)
        try:
            if fn is None:
                raise TypeError(f"{key}: 无 coverage/contract 实现")
            data = fn() or {}
            # B4：G3a 暴露军校三源证据完整率（复用 military_graph.matrix summary，不重造判定）
            if key == "special_admission":
                try:
                    from services import military_graph as MG

                    mx = MG.matrix()
                    data = dict(data)
                    data["military_evidence"] = {
                        "registry_version": mx.get("version", 0),
                        "total": mx["summary"]["total"],
                        "evidence_complete": mx["summary"]["evidence_complete"],
                        "link_complete": mx["summary"]["link_complete"],
                        "pending_manual": mx["summary"]["pending_manual"],
                        "sources_pending": mx["summary"]["sources_pending"],
                    }
                except Exception:
                    pass
            items.append(
                {"key": key, "label": label, "ok": bool(data.get("ok", True)), "data": data}
            )
        except Exception as exc:  # noqa: BLE001 - 单项失败不拖垮整页
            items.append(
                {
                    "key": key,
                    "label": label,
                    "ok": False,
                    "error": f"{type(exc).__name__}: {exc}",
                    "data": None,
                }
            )
    ok_count = sum(1 for i in items if i["ok"])
    return {"ok": True, "items": items, "total": len(items), "ok_count": ok_count}
