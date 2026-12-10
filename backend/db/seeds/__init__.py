"""种子模块（G6 拆分子包，barrel 导出——from db import seed 零变化）。"""

from ._common import *  # noqa: F401,F403
from .content import *  # noqa: F401,F403
from .core import *  # noqa: F401,F403
from .identity import *  # noqa: F401,F403
from .scores import *  # noqa: F401,F403


def ensure_admin(session) -> dict:
    """确保管理员账号与鉴权密钥存在（不覆盖已改过的密码）。"""
    stat = {"created": 0, "existing": 0}
    user = session.scalar(select(AdminUser).where(AdminUser.username == DEFAULT_ADMIN_USER))
    if user is None:
        pwd_hash, salt = hash_password(DEFAULT_ADMIN_PASSWORD)
        session.add(
            AdminUser(
                username=DEFAULT_ADMIN_USER,
                password_hash=pwd_hash,
                salt=salt,
                role="admin",
                must_change_password=True,
            )
        )
        stat["created"] = 1
    else:
        stat["existing"] = 1
    if _get_setting(session, "auth_secret") is None:
        _set_setting(session, "auth_secret", secrets.token_urlsafe(48))
    session.flush()
    return stat


def _run(session, targets: list[str]) -> dict:
    result = {}
    if "authoritative" in targets:
        from services import authoritative as AUTH

        result["authoritative"] = AUTH.seed_into(session)
    if "universities" in targets:
        result["universities"] = sync_universities(session)
        result["elite"] = sync_elite(session)
    if "admission" in targets:
        result["admission"] = sync_admission(session)
    if "school_lines" in targets:
        from services import school_lines as SL

        # 同一 session 内写库：与其余目标同事务，失败一起回滚（切库不能留半套数据）
        result["school_lines"] = SL.seed_into(session)
    if "content" in targets:
        result["content"] = sync_content(session)
    if "employment" in targets:
        result["employment"] = sync_employment(session)
    if "civil_service" in targets:
        result["civil_service"] = sync_civil_service(session)
    if "identity" in targets:
        result["identity"] = sync_identity(session)
    if "major_catalog" in targets:
        result["major_catalog"] = sync_major_catalog(session)
    if "military" in targets:
        result["military"] = sync_military(session)
    if "military_scores" in targets:
        result["military_scores"] = sync_military_scores(session)
    if "foundation_kv" in targets:
        result["foundation_kv"] = sync_foundation_kv(session)
    if "control_lines" in targets:
        result["control_lines"] = sync_control_lines_history(session)
    if "volunteer_limits" in targets:
        result["volunteer_limits"] = sync_volunteer_limits(session)
    if "rank_segments" in targets:
        result["rank_segments"] = sync_rank_segments(session)
    if "questions" in targets:
        result["questions"] = sync_questions(session)
    if "content_source" in targets:
        result["content_source"] = sync_content_source(session)
    if "school_graph" in targets:
        result["school_graph"] = sync_school_graph(session)
    if "glossary" in targets:
        result["glossary"] = sync_glossary(session)
    if "admin" in targets:
        ensure_admin(session)
        result["admin"] = {"total": 1, "inserted": 0, "updated": 0, "skipped": 1}
    return result


def sync_all(targets: list[str] | None = None, force: bool = False) -> dict:
    """执行同步（管理端调用，force=True 时忽略签名强制重灌）。"""
    targets = [t for t in (targets or list(TARGETS)) if t in TARGETS]
    started = time.time()
    stats: dict = {}
    with session_scope() as session:
        for target in targets:
            sig_key = f"seed_sig:{target}"
            if target == "authoritative":
                from services.authoritative import DIR_SEEDS as _DIRS
                from services.authoritative import SEEDS as _AUTH_SEEDS
                from services.authoritative import SHARED_SEEDS as _SHARED

                # B1：seed 分散在 data/ 与 shared/，目录型用聚合签名；
                # 用权威源模块自己的常量拼路径，避免拼出不存在的 shared/ 路径。
                _paths = []
                for _ns, _f in _AUTH_SEEDS.items():
                    if _ns in _DIRS:
                        continue  # 目录型单独用 _dir_signature
                    _base = SHARED_DIR if _ns in _SHARED else DATA_DIR
                    _paths.append(os.path.join(_base, os.path.basename(_f)))
                sig = _signature(*_paths)
                for _ns in _DIRS:
                    sig += "|" + _dir_signature(os.path.join(DATA_DIR, _AUTH_SEEDS[_ns]))
            elif target == "universities":
                sig = _signature(
                    os.path.join(DATA_DIR, "universities_national.json"),
                    os.path.join(DATA_DIR, "universities.json"),
                )
            elif target == "admission":
                sig = _signature(
                    os.path.join(DATA_DIR, "admission_real_baseline.json"),
                    os.path.join(DATA_DIR, "admission_official_2024.json"),
                )
            elif target == "school_lines":
                from services.school_lines import _resolve_seed as _sl_seed

                sig = _signature(_sl_seed())
            elif target == "content":
                sig = _signature(os.path.join(SHARED_DIR, "content.json"))
            elif target == "employment":
                sig = _signature(
                    os.path.join(DATA_DIR, "employment_paths.json"),
                    os.path.join(DATA_DIR, "employment_reports.json"),
                )
            elif target == "civil_service":
                sig = _signature(
                    os.path.join(DATA_DIR, "civil_service.json"),
                    os.path.join(DATA_DIR, "civil_service_official.json"),
                )
            elif target == "identity":
                sig = _signature(os.path.join(DATA_DIR, "unified_universities.json"))
            elif target == "major_catalog":
                sig = _signature(os.path.join(DATA_DIR, "major_catalog.json"))
            elif target == "military":
                sig = _signature(os.path.join(DATA_DIR, "military_registry.json"))
            elif target == "military_scores":
                sig = _signature(os.path.join(DATA_DIR, "military_scores.json"))
            elif target == "foundation_kv":
                sig = _signature(
                    os.path.join(DATA_DIR, "exam_authorities.json"),
                    os.path.join(DATA_DIR, "special_admission_types.json"),
                    os.path.join(DATA_DIR, "batch_taxonomy.json"),
                    os.path.join(DATA_DIR, "volunteer_limits.json"),
                    os.path.join(DATA_DIR, "volunteer_limits_official.json"),
                    os.path.join(DATA_DIR, "admission_control_lines_2022_2026.json"),
                    os.path.join(DATA_DIR, "university_websites.json"),
                    os.path.join(DATA_DIR, "province_admission_sources.json"),
                )
            elif target == "rank_segments":
                # 94 个文件的签名：用目录聚合 stamp（文件名+大小+mtime）
                sig = _dir_signature(os.path.join(DATA_DIR, "rank_tables"))
            elif target == "control_lines":
                sig = _signature(
                    os.path.join(DATA_DIR, "admission_control_lines_2022_2026.json"),
                    os.path.join(DATA_DIR, "admission_real_baseline.json"),
                )
            elif target == "volunteer_limits":
                sig = _signature(os.path.join(DATA_DIR, "volunteer_limits.json"))
            elif target in ("questions", "content_source"):
                sig = _signature(os.path.join(SHARED_DIR, "content.json"))
            elif target == "school_graph":
                sig = _signature(os.path.join(SHARED_DIR, "school_graph.json"))
            elif target == "glossary":
                sig = _signature(os.path.join(SHARED_DIR, "domain_glossary.json"))
            else:
                sig = "-"
            if not force and _get_setting(session, sig_key) == sig:
                stats[target] = {
                    "total": 0,
                    "inserted": 0,
                    "updated": 0,
                    "skipped": 0,
                    "note": "签名未变化，已跳过",
                }
                continue
            partial = _run(session, [target])
            stats.update(partial)
            if target != "admin":
                _set_setting(session, sig_key, sig)
            stats.setdefault(target, {"total": 0, "inserted": 0, "updated": 0, "skipped": 0})
    stats["duration_ms"] = int((time.time() - started) * 1000)
    return stats


def ensure_seeded(strict: bool = False) -> dict:
    """启动时调用：仅在数据缺失或源文件变化时播种。

    ``strict=True`` 时不吞异常——**切换数据库**必须走这条路：启动期可以带病上线
    （页面降级提示），但「切库」如果播种失败却报成功，用户会得到一个空库，
    而且重启后配置已落盘，等于把服务钉死在空库上（2026-12-09 真实故障）。
    """
    try:
        return sync_all(force=False)
    except Exception as exc:  # 播种失败不应导致服务无法启动
        if strict:
            raise
        return {"error": f"{type(exc).__name__}: {exc}"}
