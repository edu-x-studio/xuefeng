"""源文件存证 + 人工处理队列（数据权威性兑现期·缺口兜底）。

解决的真实问题
--------------
一分一段/投档表在部分省份只以**图片型 PDF / PNG / JPG 扫描件**发布，按既定纪律
不 OCR、不臆造。过去只是适配器 ``KNOWN_GAPS`` 写一句话就跳过——源文件抓到了也
丢弃，人工既拿不到原文件，也没有可点的考试院入口。本服务把「缺口」变成可执行
的待办：

- ``scan_gaps()``：从各省级适配器注册事实（SITE / NOTICES / PAGES / SOURCES /
  ATTACHMENTS / KNOWN_GAPS）汇总缺口，**不联网**，给每格补上可点击的考试院链接；
- ``archive_bytes()``：把联网抓到的原始文件（PDF/PNG/JPG/XLS）按 ``年/省`` 落盘
  存证，元数据（含状态列、sha256、相对路径）入库；
- ``mark()``：人工回写处理状态（待处理 → 处理中 → 已完成/已弃用）与备注；
- ``file_for()``：安全解析相对路径供下载，拒绝目录穿越。

纪律（与全项目数据口径一致）
----------------------------
- 存证文件**绝不**因此被当成已解析数据：不进 rank_segments / school_lines，
  不提升可信度等级；本表只表示「原文件已留存，待人工处理」。
- 官方行必须可溯源；缺口行也必须有可点链接（source_url 或 attachment_url 至少其一）。
- 联网抓取按需加载、单条失败不拖垮整批；不 OCR、不绕过任何反爬。
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select

from db.database import session_scope
from db.models import SourceArtifact

BACKEND = Path(__file__).resolve().parents[1]
ARCHIVE_DIR = BACKEND / "data" / "source_archive"

STATUSES = {
    "pending_manual": "待人工处理",
    "in_review": "处理中",
    "resolved": "已完成",
    "discarded": "已弃用",
}
REASONS = {
    "image_only_no_ocr": "官方仅图片/扫描件（不 OCR）",
    "site_unreachable": "源站不可达（HTTPS/沙箱）",
    "third_party_unavailable": "无可用第三方转录",
    "official_not_published": "官方不发布该数据",
    "source_not_published": "源站当年未发布/未采集",
    "parse_failed": "版式变化/解析失败",
}
CATEGORIES = {
    "rank_table": "一分一段表",
    "school_lines": "逐校投档",
    "control_lines": "省控线",
    "website": "院校官网核验",
    "military": "军校三源存证",
}

_URL_PAT = re.compile(r'https?://[^\s"\'<>）)]+')
_EXT_PAT = re.compile(r"\.([A-Za-z0-9]{1,5})(?:$|[?#])")


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _classify_reason(text: str) -> str:
    """把适配器的实证缺口文本归类为稳定的 reason 码（不臆造）。"""
    t = str(text or "")
    if "图片" in t or "OCR" in t or "JPG" in t or "PNG" in t or "扫描" in t:
        return "image_only_no_ocr"
    if "HTTPS" in t or "沙箱" in t or "不通" in t or "不可达" in t or "412" in t:
        return "site_unreachable"
    if "不发布" in t or "从不公布" in t:
        return "official_not_published"
    if "第三方" in t or "eol" in t:
        return "third_party_unavailable"
    return "source_not_published"


def _urls_in(value) -> list[str]:
    """递归地从任意结构（str/dict/list）里抽出 URL。"""
    out: list[str] = []
    if isinstance(value, str):
        for m in _URL_PAT.finditer(value):
            u = m.group(0).rstrip(".,;")
            if u not in out:
                out.append(u)
    elif isinstance(value, dict):
        for v in value.values():
            for u in _urls_in(v):
                if u not in out:
                    out.append(u)
    elif isinstance(value, (list, tuple)):
        for v in value:
            for u in _urls_in(v):
                if u not in out:
                    out.append(u)
    return out


def _links_for_year(mod, year: int) -> tuple[str, str]:
    """从适配器登记事实里取该年的 (公告页, 附件直链)。

    覆盖五种 URL 登记形态：NOTICES / PAGES / SOURCES / ATTACHMENTS / PDFS。
    只做只读提取，不联网、不猜文章 ID。
    """
    notice = ""
    attachment = ""
    for attr in (
        "NOTICES",
        "PAGES",
        "SOURCES",
        "ATTACHMENTS",
        "PDFS",
        "BLOCKED_PAGES",
        "MULTITRACK_PAGES",
    ):
        reg = getattr(mod, attr, None)
        if not isinstance(reg, dict) or year not in reg:
            continue
        node = reg[year]
        urls = _urls_in(node)
        if attr == "SOURCES" and isinstance(node, dict):
            # SOURCES 里 notice 是公告页，data/pdfs 是附件直链
            notice = notice or next(iter(_urls_in(node.get("notice", ""))), "")
            attachment = attachment or next(iter(_urls_in(node.get("data", ""))), "")
            pdfs = node.get("pdfs") or node.get("attachments")
            if isinstance(pdfs, dict):
                attachment = attachment or next(iter(_urls_in(pdfs)), "")
        if not notice:
            notice = next(iter(urls), "")
        if not attachment and len(urls) > 1:
            attachment = urls[1]
    # 公告页文本里也可能含裸 URL 或相对路径（如上海 2025 KNOWN_GAPS 只写 /page/...）
    origin = ""
    site = getattr(mod, "SITE", "") or ""
    m = re.match(r"(https?://[^/]+)", site)
    if m:
        origin = m.group(1)
    gaps = getattr(mod, "KNOWN_GAPS", None)
    if isinstance(gaps, dict) and year in gaps:
        text = str(gaps[year])
        inline = _urls_in(text)
        notice = notice or next(iter(inline), "")
        if not notice and origin:
            # 相对路径（/page/xxx.html）拼到考试院域名，人工可直接点开
            rel = re.search(r"(/(?:page|art|newsinfo|info)/[^\s，。）)]+\.html?)", text)
            if rel:
                notice = origin + rel.group(1)
    return notice, attachment


def scan_gaps() -> dict:
    """扫描全国缺口，登记为「待人工处理」的源文件待办（幂等，不联网）。

    数据事实来自 rank_sync 注册表 + 磁盘落盘覆盖：
    - 适配器登记的每一年，若磁盘无对应一分一段 JSON → 缺口；
    - KNOWN_GAPS 明确登记的年份 → 缺口（即便其它源可解析，也保留其待办价值）。
    每格都带可点开的考试院链接（来自适配器登记事实），人工可直接打开操作。
    """
    try:
        from rank_sync import overview as rank_overview

        ov = rank_overview()
        by_prov = {r["province"]: r for r in ov.get("provinces", [])}
    except Exception:
        by_prov = {}
    try:
        from rank_sync.provinces import REGISTRY
    except Exception:
        REGISTRY = {}

    created = 0
    seen: set[tuple] = set()
    for prov, mod in REGISTRY.items():
        entry = by_prov.get(prov, {})
        covered = set(entry.get("covered_years") or [])
        known_gaps = getattr(mod, "KNOWN_GAPS", {}) or {}
        site = getattr(mod, "SITE", "") or ""
        # 候选年：适配器已登记的年份 + KNOWN_GAPS 年份
        years = set()
        for attr in (
            "NOTICES",
            "PDFS",
            "PAGES",
            "SOURCES",
            "ATTACHMENTS",
            "BLOCKED_PAGES",
            "MULTITRACK_PAGES",
        ):
            years |= set(getattr(mod, attr, {}) or {})
        years |= set(known_gaps)
        for year in sorted(years, reverse=True):
            if year in covered and year not in known_gaps:
                continue
            notice, attachment = _links_for_year(mod, year)
            source_url = notice or attachment or site
            # G0 地基：缺口行的 source_url 必须是官方考试院链接。
            # 适配器历史登记的第三方源站（eol.cn / gk100）由注册中心替换为官方入口，
            # 原第三方链接降级为 mirror_url 留痕，永不标官方。
            try:
                from services import exam_authorities as EA

                resolved = EA.resolving(prov, source_url)
                source_url = resolved["source_url"]
                # 附件直链若是第三方，也一并换为官方入口（不臆造具体附件页）
                if (
                    resolved.get("mirror_url")
                    and resolved["mirror_url"] != source_url
                    and attachment
                    and not EA.is_official(attachment)
                ):
                    attachment = ""
            except Exception:
                pass
            reason_text = (
                str(known_gaps.get(year, "")) if year in known_gaps else "源站当年未发布/尚未采集"
            )
            reason = _classify_reason(reason_text)
            # 幂等键：与 ORM 唯一约束一致（省年类 + 附件URL + 文件名）
            key = (year, prov, "rank_table", attachment, "")
            if key in seen:
                continue
            seen.add(key)
            rec = upsert(
                year=year,
                province=prov,
                category="rank_table",
                source_url=source_url,
                attachment_url=attachment,
                reason=reason,
                reason_detail=reason_text,
                status="pending_manual",
                source="scan",
            )
            if rec.get("created"):
                created += 1
    return {
        "ok": True,
        "scanned": len(seen),
        "created": created,
        "statuses": STATUSES,
        "reasons": REASONS,
    }


def upsert(
    *,
    year: int,
    province: str,
    category: str = "rank_table",
    source_url: str = "",
    attachment_url: str = "",
    file_name: str = "",
    rel_path: str = "",
    file_type: str = "",
    size_bytes: int = 0,
    sha256: str = "",
    status: str = "pending_manual",
    reason: str = "image_only_no_ocr",
    reason_detail: str = "",
    note: str = "",
    operator: str = "system",
    fetched_at: str = "",
    source: str = "api",
) -> dict:
    """登记/更新一条存证（按唯一键幂等）。file_name 为空表示「仅链接待抓文件」。"""
    if status not in STATUSES:
        return {"ok": False, "error": f"未知状态：{status}"}
    if not source_url and not attachment_url:
        return {"ok": False, "error": "源文件待办必须带可点击链接（公告页或附件直链）"}
    with session_scope() as s:
        row = s.scalar(
            select(SourceArtifact).where(
                SourceArtifact.year == int(year),
                SourceArtifact.province == province,
                SourceArtifact.category == category,
                SourceArtifact.attachment_url == (attachment_url or ""),
                SourceArtifact.file_name == (file_name or ""),
            )
        )
        created = row is None
        if row is None:
            row = SourceArtifact(
                year=int(year),
                province=province,
                category=category,
                attachment_url=attachment_url or "",
                file_name=file_name or "",
            )
            s.add(row)
        # 只在提供新值时覆盖，避免扫描（无文件）抹掉已抓到的文件元数据
        if source_url:
            row.source_url = source_url
        if file_name:
            row.file_name = file_name
            row.rel_path = rel_path
            row.file_type = file_type
            row.size_bytes = int(size_bytes or 0)
            row.sha256 = sha256
            row.fetched_at = fetched_at or _now()
        if attachment_url:
            row.attachment_url = attachment_url
        if reason_detail:
            row.reason_detail = reason_detail
        if reason:
            row.reason = reason
        if note:
            row.note = note
        row.status = status
        row.operator = operator
        s.flush()
        rid = row.id
    return {"ok": True, "id": rid, "created": created, "source": source}


def archive_bytes(
    *,
    blob: bytes,
    year: int,
    province: str,
    category: str = "rank_table",
    source_url: str = "",
    attachment_url: str = "",
    file_name: str = "",
    reason: str = "image_only_no_ocr",
    reason_detail: str = "",
    operator: str = "system",
) -> dict:
    """把抓到的原始文件落盘存证 + 入库元数据（原子：先写盘成功再登记）。

    文件按 ``source_archive/<年>/<省>/<原文件名>`` 组织；同名用 sha256 前 8 位去重。
    """
    import hashlib

    digest = hashlib.sha256(blob).hexdigest()
    ext = ""
    m = _EXT_PAT.search(file_name or "")
    if m:
        ext = "." + m.group(1).lower()
    # 文件名清洗：只保留安全字符，防止路径注入
    stem = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff._-]", "_", Path(file_name or "source").stem)[:80]
    safe_name = f"{stem}-{digest[:8]}{ext or '.bin'}"
    folder = ARCHIVE_DIR / str(int(year)) / re.sub(r"[^\w\u4e00-\u9fff]", "", province)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / safe_name
    target.write_bytes(blob)
    rel = str(target.relative_to(ARCHIVE_DIR))
    res = upsert(
        year=year,
        province=province,
        category=category,
        source_url=source_url,
        attachment_url=attachment_url,
        file_name=safe_name,
        rel_path=rel,
        file_type=(ext.lstrip(".") or "bin"),
        size_bytes=len(blob),
        sha256=digest,
        status="pending_manual",
        reason=reason,
        reason_detail=reason_detail,
        operator=operator,
        fetched_at=_now(),
        source="archive",
    )
    return {**res, "rel_path": rel, "sha256": digest, "size_bytes": len(blob)}


def list_artifacts(
    *, province: str = "", year: int | None = None, status: str = "", category: str = ""
) -> dict:
    """列出待办，可按省/年/状态/数据类筛选；链接原样带出供前端直接点击。"""
    with session_scope() as s:
        q = select(SourceArtifact)
        if province:
            q = q.where(SourceArtifact.province == province)
        if year:
            q = q.where(SourceArtifact.year == int(year))
        if status:
            q = q.where(SourceArtifact.status == status)
        if category:
            q = q.where(SourceArtifact.category == category)
        q = q.order_by(SourceArtifact.year.desc(), SourceArtifact.province, SourceArtifact.id)
        rows = s.scalars(q).all()
        items = [
            {
                "id": r.id,
                "year": r.year,
                "province": r.province,
                "category": r.category,
                "source_url": r.source_url,
                "attachment_url": r.attachment_url,
                "file_name": r.file_name,
                "file_type": r.file_type,
                "size_bytes": r.size_bytes,
                "sha256": r.sha256,
                "has_file": bool(r.rel_path),
                "status": r.status,
                "reason": r.reason,
                "reason_detail": r.reason_detail,
                "note": r.note,
                "operator": r.operator,
                "fetched_at": r.fetched_at,
                "updated_at": r.updated_at.isoformat() if r.updated_at else "",
            }
            for r in rows
        ]
    by_status = {k: sum(1 for i in items if i["status"] == k) for k in STATUSES}
    return {
        "ok": True,
        "items": items,
        "total": len(items),
        "by_status": by_status,
        "statuses": STATUSES,
        "reasons": REASONS,
        "categories": CATEGORIES,
    }


def mark(artifact_id: int, *, status: str, note: str = "", operator: str = "system") -> dict:
    """人工回写处理状态与备注。"""
    if status not in STATUSES:
        return {"ok": False, "error": f"未知状态：{status}"}
    with session_scope() as s:
        row = s.get(SourceArtifact, int(artifact_id))
        if row is None:
            return {"ok": False, "error": "待办不存在"}
        row.status = status
        if note:
            row.note = note
        row.operator = operator
        s.flush()
    return {"ok": True, "id": int(artifact_id), "status": status}


def file_for(artifact_id: int) -> tuple[Path, str] | None:
    """安全解析存证文件路径供下载，返回 (绝对路径, 文件名)；无文件或越界返回 None。"""
    with session_scope() as s:
        row = s.get(SourceArtifact, int(artifact_id))
        if row is None or not row.rel_path:
            return None
        rel, name = row.rel_path, row.file_name
    base = ARCHIVE_DIR.resolve()
    target = (base / rel).resolve()
    if base not in target.parents or not target.is_file():
        return None
    return target, name


def fetch_and_archive(artifact_id: int) -> dict:
    """按需抓取该待办的原始文件并存证（受控、单条隔离失败）。

    只抓“看起来是文件”的链接（PDF/PNG/JPG/XLS/DOC 或含附件特征的 URL）；公告页
    HTML 只做链接登记、不落盘为假文件。抓到后落盘 + 补齐元数据 + 状态置 pending_manual
    （等人工处理，绝不自动当数据）。网络失败原样带回，由管理端显示给人。
    """
    with session_scope() as s:
        row = s.get(SourceArtifact, int(artifact_id))
        if row is None:
            return {"ok": False, "error": "待办不存在"}
        url = row.attachment_url or row.source_url
        year, prov, cat = row.year, row.province, row.category
        detail, reason, src, ann = row.reason_detail, row.reason, row.source_url, row.attachment_url
    if not url:
        return {"ok": False, "error": "该待办无可抓取链接"}
    # 判断是否是文件直链：有明确扩展名，或 URL 含 download/attach/pdf 特征
    path_part = url.split("?", 1)[0].lower()
    is_file = bool(re.search(r"\.(pdf|png|jpe?g|xlsx?|docx?|zip|txt)$", path_part)) or bool(
        re.search(r"(download|attach|\.pdf|/pdf)", path_part)
    )
    if not is_file:
        return {"ok": False, "error": "该链接是公告页而非文件直链；请人工打开登记附件地址后再抓取"}
    try:
        from rank_sync.common import http_get

        blob = http_get(url, timeout=120)
    except Exception as exc:  # noqa: BLE001 - 单条抓取失败带回给人，不拖垮队列
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    if not blob:
        return {"ok": False, "error": "抓取到空文件"}
    file_name = path_part.rstrip("/").split("/")[-1] or "source.bin"
    res = archive_bytes(
        blob=blob,
        year=year,
        province=prov,
        category=cat,
        source_url=src,
        attachment_url=ann or url,
        file_name=file_name,
        reason=reason,
        reason_detail=detail,
    )
    return {"ok": True, **res}


def summary() -> dict:
    """看板统计：待办总数 / 待人工数 / 已存证文件数，供采集台账顶部提示。"""
    with session_scope() as s:
        total = s.scalar(select(SourceArtifact.id).limit(1)) is not None
        rows = s.execute(select(SourceArtifact.status, SourceArtifact.rel_path)).all()
    by_status = dict.fromkeys(STATUSES, 0)
    with_file = 0
    for status, rel in rows:
        by_status[status] = by_status.get(status, 0) + 1
        if rel:
            with_file += 1
    return {
        "ok": True,
        "total": len(rows),
        "by_status": by_status,
        "with_file": with_file,
        "pending": by_status.get("pending_manual", 0),
        "has_any": bool(total),
    }
