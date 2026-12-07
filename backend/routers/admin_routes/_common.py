"""管理端 API：登录鉴权、数据看板、院校/基线检索、数据同步、日志与导出。"""

from __future__ import annotations

import contextlib
import csv
import io
import json
import os
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from db import repository as repo
from db import seed as seed_mod
from db.database import session_scope
from db.models import AdminUser, ContentSource, DataChange, Major, Question, Resource
from services import acquisition as ACQ
from services import admin_auth as auth
from services import admission as A
from services import data_quality as DQ
from services import data_sync as DS
from services import data_versions as DV
from services import db_config as DBC
from services import school_lines as SL
from services import source_archive as SA

router = APIRouter(prefix="/api/admin", tags=["admin"])


TARGET_LABEL = {
    "universities": "院校总表（教育部 2868 所 + 985/211 权威清单）",
    "admission": "录取基线（31 省估算 + 11 省官方覆盖）",
    "content": "内容数据（专业图谱 / 开源资源）",
    "admin": "管理员账号与密钥",
    "ingest_baseline": "重新生成录取基线（gaokao-advisor 参数）",
    "build_universities": "重新构建全国院校总表（教育部名单）",
}

MAX_UPLOAD_BYTES = 20 * 1024 * 1024

GROUND_RULE_LABELS = {
    "exam_authorities": "考试院权威源",
    "special_admission": "特殊招生类型",
    "batch_taxonomy": "批次分类口径",
    "volunteer_limits": "志愿数上限",
    "volunteer_limits_official": "志愿数官方版",
    "control_lines": "省控线",
    "university_websites": "院校官网核验",
    "province_admission_sources": "省级投档源",
    "civil_service_official": "考公官方数据",
    "employment_reports": "就业报告",
    # 批次 1 数据字典：公安类别由 police_registry 权威源支撑，纳入可写口径
    "police_registry": "公安院校权威源",
}


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class ChangePasswordRequest(BaseModel):
    old_password: str = Field(min_length=1)
    new_password: str = Field(min_length=8, max_length=128)


class SyncRequest(BaseModel):
    targets: list[str] = Field(default_factory=lambda: ["universities", "admission", "content"])
    force: bool = False
    refresh: bool = False  # pipeline 目标：拉取上游最新数据后再生成


class CloneRequest(BaseModel):
    from_year: int = Field(ge=2000, le=2100)
    to_year: int = Field(ge=2000, le=2100)
    dataset: str = "admission"
    note: str = ""


class PublishRequest(BaseModel):
    dataset: str = "admission"
    force: bool = False
    note: str = ""


class RollbackRequest(BaseModel):
    dataset: str = "admission"
    reason: str = ""


class BaselinePatch(BaseModel):
    min_score: int | None = None
    min_rank: int | None = None
    data_source: str | None = None
    line: str | None = None
    school: str | None = None
    source_url: str | None = None
    source_year: int | None = None
    carried: bool | None = None
    reason: str = ""
    publish: bool = False


class BaselineCreate(BaseModel):
    year: int
    province: str
    subject: str
    tier: str
    min_score: int
    min_rank: int
    data_source: str | None = "estimated"
    line: str | None = ""
    school: str | None = ""
    source_url: str | None = ""
    source_year: int | None = None
    carried: bool = False
    reason: str = ""


class DbConfigRequest(BaseModel):
    """多数据库配置。``password`` 留空且目标库未变时表示沿用已保存口令。"""

    dialect: str = "sqlite"
    mode: str = "form"  # form：按字段拼装 | url：直接填连接串
    host: str = ""
    port: int | None = None
    database: str = ""
    username: str = ""
    password: str = ""
    path: str = ""
    url: str = ""
    ssl: bool = False
    seed: bool = True  # apply 时是否立即播种（默认：配置成功即落盘数据）


class SeedImportRequest(BaseModel):
    dry_run: bool = True
    include: list[str] = Field(default_factory=lambda: ["estimated", "official"])


class OfficialImportRequest(BaseModel):
    """官方原表落库请求：行数据 + 文件级默认值（来源链接必填）。"""

    rows: list[dict] = Field(default_factory=list)
    year: int | None = None
    province: str | None = None
    subject: str | None = None
    batch: str | None = None
    source_url: str = ""
    source_org: str = ""
    dry_run: bool = True


class RankSyncRequest(BaseModel):
    """按省一键同步：province 必填；years 留空=该适配器登记的全部年份。"""

    province: str = Field(min_length=2, max_length=8)
    years: list[int] = Field(default_factory=list)
    dry_run: bool = False  # 只解析校验，不落盘不写库
    write_db: bool = True  # 落盘后同步写 rank_segments


class AcquisitionUpdate(BaseModel):
    """采集进度登记：按 年|省|数据类 幂等更新一格。"""

    year: int = Field(ge=2000, le=2100)
    province: str = Field(min_length=2, max_length=8)
    category: str  # control_lines / school_lines / rank_table
    status: str  # pending / collected / ingested / na
    source_url: str = ""
    source_org: str = ""
    note: str = ""


class ArtifactMark(BaseModel):
    status: str
    note: str = ""


class MajorCodePatch(BaseModel):
    codes: list[str] = []
    mapping_type: str = ""
    needs_verification: bool = False
    reason: str = ""


class GroundRulePatch(BaseModel):
    payload: dict
    reason: str = ""


class MilitaryEvidencePatch(BaseModel):
    url: str = ""  # 补某源实例 URL（空不改）
    role: str = ""  # 源 id，如 S_WX
    add_link: str = ""  # 补某校逐校链接
    winner_source_id: str = ""  # 改裁决 winner
    reason: str = ""


class MilitaryScoreIn(BaseModel):
    code: str
    year: int
    province: str
    candidate_type: str = "生长军官学员"
    subject_combo: str = ""
    max_score: int
    avg_score: int
    min_score: int
    control_line: int
    source_url: str
    source_tier: str = "official_transcribed"
    artifact_sha256: str = ""


class EntityEditRequest(BaseModel):
    payload: dict = Field(default_factory=dict)
    reason: str = ""


class DraftCreateRequest(BaseModel):
    items: list[dict] = Field(default_factory=list)
    entity_key: str = "school_line"
    source_url: str = ""
    source_tier: str = ""


class DraftDecisionRequest(BaseModel):
    reason: str = ""


def _source_signatures() -> dict:
    return {
        "universities": seed_mod._signature(
            os.path.join(seed_mod.DATA_DIR, "universities_national.json"),
            os.path.join(seed_mod.DATA_DIR, "universities.json"),
        ),
        "admission": seed_mod._signature(
            os.path.join(seed_mod.DATA_DIR, "admission_real_baseline.json"),
            os.path.join(seed_mod.DATA_DIR, "admission_official_2024.json"),
        ),
        "content": seed_mod._signature(os.path.join(seed_mod.SHARED_DIR, "content.json")),
    }


def _pending_sync(sigs: dict | None = None) -> list[str]:
    sigs = sigs or _source_signatures()
    pending = []
    with session_scope() as s:
        for target, sig in sigs.items():
            from db.models import Setting

            row = s.get(Setting, f"seed_sig:{target}")
            if row is None or row.value != sig:
                pending.append(target)
    return pending


def _pool_filter(
    rows: list[dict],
    q: str | None,
    province: str | None,
    level: str | None,
    nature: str | None,
    tier: str | None,
) -> list[dict]:
    """统一院校池的通用筛选：关键词/省份/层次/性质/院校层次。

    B11：身份视图全部改走统一池后，所有分支共用这一套筛选，保证
    「同一实体源、同一套筛选语义」。tier 取值 985/211/dfc 对应池内标志位。
    """
    if q:
        kw = q.strip()
        rows = [u for u in rows if kw in u.get("name", "") or kw in " ".join(u.get("aliases", []))]
    if province:
        rows = [u for u in rows if u.get("province") == province]
    if level:
        rows = [u for u in rows if u.get("level") == level]
    if nature:
        rows = [u for u in rows if u.get("nature") == nature]
    if tier == "985":
        rows = [u for u in rows if u.get("is_985")]
    elif tier == "211":
        rows = [u for u in rows if u.get("is_211")]
    elif tier == "dfc":
        rows = [u for u in rows if u.get("is_dfc") or u.get("in_elite_list")]
    return rows


def _parse_official_upload(raw: bytes, filename: str) -> tuple[list[dict], dict]:
    """把上传的官方原表解析成行 + 文件级默认值（复用校线导入的表头识别）。"""
    lower = (filename or "").lower()
    if lower.endswith(".json"):
        try:
            doc = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            doc = json.loads(raw.decode("utf-8-sig", errors="replace"))
        if isinstance(doc, dict):
            return list(doc.get("rows") or []), dict(doc.get("meta") or {})
        return list(doc or []), {}
    parsed = SL.parse_table(raw, filename)
    if not parsed.get("ok"):
        return [], {"error": parsed.get("error", "表头无法识别")}
    mapping = parsed["mapping"]
    rows = [
        {field: (r[idx] if idx < len(r) else None) for field, idx in mapping.items()}
        for r in parsed["rows"]
    ]
    return rows, {}


def _build_dictionary() -> list[dict]:
    """数据字典 6 类 26 项：值从权威源 / 源码常量实时读取，不臆造。

    与原型 dict 页的 DICT 定义一一对应。每项字段：
      key / name / value / ref / editable / source
    - editable=True 仅当有权威源 namespace 支撑（可用 ground-rules 通用写入 + 审计）；
    - editable=False 为代码级常量或展示型枚举，标注 source，不提供假编辑按钮。
    遵循施工图铁律 7：代码级配置不入库，业务口径值进权威源。
    """
    from services import permissions as PERM

    # 字典项 → 可写 namespace 映射：仅这些项提供编辑（复用 ground-rules 写入 + 审计）。
    # 有权威源支撑且写入端点已存在的项才 editable；其余为代码常量/派生展示，只读。
    EDITABLE_NS = {
        "exam.tier": "batch_taxonomy",
        "exam.volunteer_mode": "volunteer_limits",
        "edu.police_type": "police_registry",
    }

    # 阈值类：源码常量，只读镜像（决策：保留代码常量 + 字典只读，见施工图 §10 选项 B）
    safety, match_hi, reach_hi = A.SAFETY_RATIO, A.MATCH_HI, A.REACH_HI
    # 角色 / 状态枚举
    roles = "/".join(PERM.ROLES.keys())
    statuses = "draft/validated/published/archived"

    # 六类定义（顺序与原型一致）
    groups = [
        (
            "region",
            "行政区划",
            "省份、城市（原 acquisition.PROVINCES）",
            [
                (
                    "region.province",
                    "省份",
                    "31 省列表",
                    "采集/院校/基线",
                    False,
                    "acquisition.PROVINCES（代码常量）",
                ),
                (
                    "region.city",
                    "城市",
                    "按省下设",
                    "院校库",
                    False,
                    "unified_universities.city（派生展示）",
                ),
            ],
        ),
        (
            "edu",
            "院校属性",
            "层次、性质、主管类别、身份标志与编码口径",
            [
                (
                    "edu.level",
                    "层次",
                    "985/211/双一流/本科/专科",
                    "院校库/推荐",
                    False,
                    "unified_universities.meta（权威源）",
                ),
                (
                    "edu.nature",
                    "性质",
                    "公办/民办/中外合作",
                    "院校库",
                    False,
                    "unified_universities（派生展示）",
                ),
                (
                    "edu.supervisor",
                    "主管类别",
                    "教育部直属/省属/其他",
                    "院校库",
                    False,
                    "unified_universities.supervisor_category",
                ),
                (
                    "edu.identity_type",
                    "身份类型（源码取值）",
                    "national/merged_alias/virtual_group/military",
                    "院校管理",
                    False,
                    "unified_universities.identity_type",
                ),
                (
                    "edu.is_military",
                    "军校标志",
                    "true/false",
                    "院校视图·军校",
                    False,
                    "unified_universities.is_military",
                ),
                (
                    "edu.is_police",
                    "公安标志",
                    "true/false",
                    "院校视图·公安",
                    False,
                    "unified_universities.is_police",
                ),
                (
                    "edu.police_type",
                    "公安类别",
                    "公安/司法",
                    "院校视图·司法",
                    True,
                    "police_registry（权威源，可编辑）",
                ),
                (
                    "edu.supervisor_category",
                    "主管类别（源码取值）",
                    "教育部/地方/其他部委/其他/公安部/司法部/军校",
                    "院校管理",
                    False,
                    "unified_universities.supervisor_category",
                ),
                (
                    "edu.in_general_pool",
                    "普通批可投",
                    "true/false（军校均 false；公安口径待统一）",
                    "投档线匹配",
                    False,
                    "unified_universities.in_general_pool",
                ),
                (
                    "edu.code_space",
                    "编码口径",
                    "教育部标识码/MIL_* 虚拟码",
                    "院校主数据",
                    False,
                    "unified_universities.code",
                ),
            ],
        ),
        (
            "exam",
            "考试口径",
            "科类、批次、志愿模式、选科",
            [
                (
                    "exam.subject",
                    "科类",
                    "理科/文科/物理/历史",
                    "投档线/基线",
                    False,
                    "subject_registry（代码常量）",
                ),
                (
                    "exam.tier",
                    "批次",
                    "本科批/专科批/提前批",
                    "投档线",
                    True,
                    "batch_taxonomy（权威源，可编辑）",
                ),
                (
                    "exam.volunteer_mode",
                    "志愿模式",
                    "院校专业组/专业+院校/旧高考",
                    "志愿表",
                    True,
                    "volunteer_limits（权威源，可编辑）",
                ),
            ],
        ),
        (
            "biz",
            "业务判定",
            "原硬编码在 Python 的阈值",
            [
                (
                    "tier.safety",
                    "保底阈值",
                    str(safety),
                    "冲稳保判定",
                    False,
                    "admission.SAFETY_RATIO（代码常量，需发版修改）",
                ),
                (
                    "tier.match",
                    "稳妥阈值",
                    f"{match_hi:.2f}",
                    "冲稳保判定",
                    False,
                    "admission.MATCH_HI（代码常量，需发版修改）",
                ),
                (
                    "tier.reach",
                    "冲刺阈值",
                    f"{reach_hi:.2f}",
                    "冲稳保判定",
                    False,
                    "admission.REACH_HI（代码常量，需发版修改）",
                ),
                (
                    "match.method",
                    "匹配方式",
                    "exact/normalized/contains/fuzzy",
                    "投档线模块",
                    False,
                    "school_lines（代码常量）",
                ),
                ("evidence.grade", "证据等级", "A/B/C", "专业观点库", False, "opinion（代码常量）"),
            ],
        ),
        (
            "content",
            "内容分类",
            "观点方向、专业大类、资源分类",
            [
                (
                    "content.view",
                    "观点方向",
                    "推荐/慎报/视情况",
                    "专业观点库",
                    False,
                    "content.VIEWS（权威源）",
                ),
                (
                    "content.cat",
                    "专业大类",
                    "体制内/文科保底/理工硬核",
                    "八连问",
                    False,
                    "content.MAJORS（权威源）",
                ),
                (
                    "content.lic",
                    "许可",
                    "MIT/CC BY 4.0/…",
                    "开源资源",
                    False,
                    "content.RESOURCES（权威源）",
                ),
            ],
        ),
        (
            "sys",
            "系统枚举",
            "角色、状态、日志级别",
            [
                ("sys.role", "角色", roles, "RBAC", False, "permissions.ROLES（代码矩阵，不可改）"),
                ("sys.status", "状态", statuses, "发布管理", False, "data_versions 状态机"),
                (
                    "sys.loglevel",
                    "日志级别",
                    "error/warning/info",
                    "待办",
                    False,
                    "events（代码常量）",
                ),
            ],
        ),
    ]
    out = []
    for gkey, gname, gdesc, items in groups:
        rows = []
        for key, name, value, ref, editable, source in items:
            rows.append(
                {
                    "key": key,
                    "name": name,
                    "value": value,
                    "ref": ref,
                    "editable": editable,
                    "source": source,
                    "namespace": EDITABLE_NS.get(key, ""),
                }
            )
        out.append(
            {"group": gkey, "label": gname, "desc": gdesc, "items": rows, "count": len(rows)}
        )
    return out


def _entity_write_dep(action_code: str):
    """统一实体写依赖：已改初始密码 + 角色具备对应操作权限。"""

    def _dep(admin: dict = Depends(auth.require_admin_ready)) -> dict:
        from services import permissions as PERM

        if not PERM.allows(admin.get("role", "admin"), "action", action_code):
            raise HTTPException(status_code=403, detail=f"无权执行 {action_code} 操作")
        return admin

    return _dep


def _dispatch_write(
    key: str, entity_id: str, req: EntityEditRequest, admin: dict, *, mode: str
) -> dict:
    """把统一写请求分发到实体原有 service；不支持写的实体明确拒绝。"""
    payload = req.payload or {}
    reason = req.reason or f"管理端 {mode} {key}/{entity_id}"
    operator = admin["username"]
    if key == "major":
        from services import major_catalog as MC

        if mode == "verify":
            return MC.set_codes(
                entity_id,
                codes=payload.get("codes", []),
                mapping_type=payload.get("mapping_type", ""),
                needs_verification=bool(payload.get("needs_verification", False)),
                reason=reason,
                operator=operator,
            )
        return MC.set_codes(
            entity_id,
            codes=payload.get("codes", []),
            mapping_type=payload.get("mapping_type", ""),
            needs_verification=bool(payload.get("needs_verification", True)),
            reason=reason,
            operator=operator,
        )
    if key == "military_claim":
        from services import military_graph as MG

        return MG.patch_evidence(
            entity_id,
            url=payload.get("url", ""),
            role=payload.get("role", ""),
            add_link=payload.get("add_link", ""),
            winner_source_id=payload.get("winner_source_id", ""),
            reason=reason,
            operator=operator,
        )
    # 内容对象写行级表（观点/问卷/资源/治理），写 data_changes 审计，不再写 blob。
    if key in ("opinion", "diagnose", "resource", "content_source"):
        from services import content as C
        from services import glossary as GL
        from services import school_graph as SG

        action = "verify" if mode == "verify" else "patch"
        with session_scope() as s:
            old_value = ""
            field = ""
            if key == "opinion":
                row = s.query(Major).filter(Major.name == str(entity_id)).first()
                if row is None:
                    return {"ok": False, "error": f"未找到 {key} 记录：{entity_id}"}
                updatable = (
                    "cat",
                    "view",
                    "reason",
                    "bias",
                    "verify",
                    "source_year",
                    "source_note",
                    "view_source",
                    "evidence_grade",
                    "source_url",
                    "reviewed_at",
                    "expires_at",
                )
                for k in updatable:
                    if k in payload:
                        old_value += f"{k}={getattr(row, k, '')};"
                        setattr(row, k, payload[k])
                        field = k
                if "tags" in payload:
                    row.tags = json.dumps(payload["tags"], ensure_ascii=False)
                dataset, entity = "majors", str(entity_id)
            elif key == "diagnose":
                row = s.get(Question, str(entity_id))
                if row is None:
                    return {"ok": False, "error": f"未找到 {key} 记录：{entity_id}"}
                for k in ("label", "type", "hint"):
                    if k in payload:
                        setattr(row, k, payload[k])
                        field = k
                if "options" in payload:
                    row.options = json.dumps(payload["options"], ensure_ascii=False)
                dataset, entity = "questions", str(entity_id)
            elif key == "resource":
                row = s.query(Resource).filter(Resource.name == str(entity_id)).first()
                if row is None:
                    return {"ok": False, "error": f"未找到 {key} 记录：{entity_id}"}
                for k in ("cat", "lic", "meta", "desc"):
                    if k in payload:
                        setattr(row, k, payload[k])
                        field = k
                if "links" in payload:
                    row.links = json.dumps(payload["links"], ensure_ascii=False)
                dataset, entity = "resources", str(entity_id)
            else:  # content_source
                val = payload.get("value", payload.get(entity_id, ""))
                if isinstance(val, (dict, list)):
                    val = json.dumps(val, ensure_ascii=False)
                row = s.get(ContentSource, str(entity_id))
                if row is None:
                    row = ContentSource(field=str(entity_id), value=str(val))
                    s.add(row)
                else:
                    row.value = str(val)
                field, dataset, entity = str(entity_id), "content_sources", str(entity_id)
                old_value = row.value
            s.add(
                DataChange(
                    dataset=dataset,
                    year=0,
                    action=action,
                    entity=entity,
                    field=field,
                    old_value=old_value[:500],
                    new_value=json.dumps(payload, ensure_ascii=False)[:500],
                    reason=reason,
                    operator=operator,
                )
            )
        # 统一缓存失效：content 重载 + 全部服务缓存清理，前端立即读到新值。
        # 见 services/cache.py——显式注册三大内容缓存 + 动态发现其余服务缓存，
        # 新增缓存只要提供 invalidate_cache() 即自动纳入，不再漏调。
        from services import cache as CACHE

        CACHE.register("services.content.reload_from_db", C.reload_from_db)
        CACHE.register("services.school_graph.invalidate_cache", SG.invalidate_cache)
        CACHE.register("services.glossary.invalidate_cache", GL.invalidate_cache)
        CACHE.invalidate_all()
        return {"ok": True, "dataset": dataset, "field": field, "entity": entity}
    return {"ok": False, "error": f"实体 {key} 不支持在线{mode}，请使用对应作业入口"}


def _draft_dep():
    """草稿操作：已改初始密码 + 具备 draft 操作码（auditor 只读被拒）。"""

    def _dep(admin: dict = Depends(auth.require_admin_ready)) -> dict:
        from services import permissions as PERM

        if not PERM.allows(admin.get("role", "admin"), "action", "draft"):
            raise HTTPException(status_code=403, detail="角色无权执行采集草稿操作")
        return admin

    return _dep
