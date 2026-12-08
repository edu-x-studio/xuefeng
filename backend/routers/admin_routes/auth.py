"""管理端 auth 域路由（G5 从 admin.py 拆分）。"""

from typing import Any

from schemas import AccountCreate, AccountPatch, AccountReset

from ._common import (  # noqa: F401
    ACQ,
    DBC,
    DQ,
    DS,
    DV,
    GROUND_RULE_LABELS,
    MAX_UPLOAD_BYTES,
    SA,
    SL,
    TARGET_LABEL,
    UTC,
    A,
    AcquisitionUpdate,
    AdminUser,
    APIRouter,
    ArtifactMark,
    BaselineCreate,
    BaselinePatch,
    BaseModel,
    ChangePasswordRequest,
    CloneRequest,
    ContentSource,
    DataChange,
    DbConfigRequest,
    Depends,
    DraftCreateRequest,
    DraftDecisionRequest,
    EntityEditRequest,
    Field,
    File,
    FileResponse,
    Form,
    GroundRulePatch,
    HTTPException,
    LoginRequest,
    Major,
    MajorCodePatch,
    MilitaryEvidencePatch,
    MilitaryScoreIn,
    OfficialImportRequest,
    PublishRequest,
    Query,
    Question,
    RankSyncRequest,
    Request,
    Resource,
    RollbackRequest,
    SeedImportRequest,
    StreamingResponse,
    SyncRequest,
    UploadFile,
    _build_dictionary,
    _dispatch_write,
    _draft_dep,
    _entity_write_dep,
    _parse_official_upload,
    _pending_sync,
    _pool_filter,
    _source_signatures,
    auth,
    contextlib,
    csv,
    datetime,
    io,
    json,
    os,
    repo,
    require_action,
    router,
    seed_mod,
    select,
    session_scope,
)


@router.post("/login")
def login(req: LoginRequest, request: Request) -> dict[str, Any]:
    """账号密码登录：失败限流锁定（默认 5 次/5 分钟 → 锁 15 分钟），成功/失败均留审计。"""
    ip = (request.client.host if request.client else "") or ""
    ua = request.headers.get("user-agent", "")
    result = auth.login(req.username, req.password, ip=ip, user_agent=ua)
    if not result["ok"]:
        detail = result.get("detail", "用户名或密码错误")
        if result.get("reason") == "locked":
            raise HTTPException(
                status_code=429,
                detail=detail,
                headers={"Retry-After": str(int(result.get("retry_after", 60)))},
            )
        raise HTTPException(status_code=401, detail=detail)
    token = auth.create_token(
        result["user"]["username"], result["user"]["role"], pwd=result.get("pwd")
    )
    return {"ok": True, "user": result["user"], **token}


@router.get("/login-attempts")
def login_attempts(limit: int = 50, admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
    """最近登录审计（成功/失败/锁定），用于排查异常登录。"""
    return {"ok": True, "rows": auth.recent_attempts(max(1, min(limit, 200)))}


@router.get("/me")
def me(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
    """当前账号资料 + 角色权限（G11-B1 前端菜单裁剪用）。

    角色以库为准（require_admin 已加载），权限点来自 permissions 矩阵。
    后端仍是安全边界：菜单裁剪只是体验，真正的写保护在各端点的 require_action。
    """
    from services import permissions as PERM

    role = admin.get("role", "admin")
    return {
        "ok": True,
        "user": auth.admin_profile(admin["username"]),
        "role": role,
        "menus": PERM.visible_menus(role),
        "actions": list(PERM.perm_matrix(role).get("actions", [])),
    }


@router.post("/change-password")
def change_password(
    req: ChangePasswordRequest, request: Request, admin: dict = Depends(auth.require_admin)
) -> dict[str, Any]:
    """改密后旧令牌立即失效；响应返回新令牌，页面可直接续用。"""
    ip = (request.client.host if request.client else "") or ""
    result = auth.change_password(admin["username"], req.old_password, req.new_password, ip=ip)
    profile = auth.admin_profile(admin["username"])
    token = auth.create_token(profile["username"], profile["role"], pwd=result["pwd"])
    return {"ok": True, "message": "密码已更新，旧登录已全部失效", "user": profile, **token}


@router.get("/accounts")
def accounts(admin: dict = Depends(auth.require_admin)) -> dict[str, Any]:
    """账号清单（含启用状态）：读服务层，字段口径与写接口一致。"""
    from services import accounts as ACC

    return {"ok": True, "rows": ACC.list_accounts()}


@router.post("/accounts")
def create_account(
    req: AccountCreate, admin: dict = Depends(require_action("account_manage", ready=True))
) -> dict[str, Any]:
    """G11-B2：新建账号（强制首次登录改密），写 data_changes 审计。"""
    from services import accounts as ACC

    return {
        "ok": True,
        **ACC.create_account(req.username, req.password, req.role, admin["username"]),
    }


@router.patch("/accounts/{account_id}")
def update_account(
    account_id: int,
    req: AccountPatch,
    admin: dict = Depends(require_action("account_manage", ready=True)),
) -> dict[str, Any]:
    """G11-B2：停用/启用、改角色；禁止停用或降级自己。"""
    from services import accounts as ACC

    payload = req.model_dump(exclude_unset=True)
    return {
        "ok": True,
        **ACC.update_account(account_id, payload, admin["username"], admin["username"]),
    }


@router.post("/accounts/{account_id}/reset-password")
def reset_account_password(
    account_id: int,
    req: AccountReset,
    admin: dict = Depends(require_action("account_manage", ready=True)),
) -> dict[str, Any]:
    """G11-B2：管理员重置他人密码（旧令牌失效 + 强制改密）。"""
    from services import accounts as ACC

    return {"ok": True, **ACC.reset_password(account_id, req.password, admin["username"])}
