"""G11-UI2 门禁：G11 交付的 4 组接口必须有界面入口。

背景：G11 验收只看「804 个测试通过」，结果待办认领、异步作业、备份、审批
四组接口全部只有 API、界面一个按钮都没有。产品点不到，等于没做。

这条门禁守「接线」：接口路径与调用点必须同时存在。
守不住的是好不好用（那要靠 1440×900 截图给产品复看）。

注意：断言的是「调用点存在」而非「字符串出现」，否则把地址写进注释也能过。
"""

import json
import os
import re

ADMIN = os.path.join(os.path.dirname(__file__), "..", "admin")
INDEX = os.path.join(ADMIN, "index.html")
MAIN_JS = os.path.join(ADMIN, "src", "main.js")
TODOS_JS = os.path.join(ADMIN, "src", "pages", "todos.js")
SYNC_JS = os.path.join(ADMIN, "src", "pages", "sync.js")
SETTINGS_JS = os.path.join(ADMIN, "src", "pages", "settings.js")
VERSIONS_JS = os.path.join(ADMIN, "src", "pages", "versions.js")
APPROVALS_JS = os.path.join(ADMIN, "src", "pages", "approvals.js")

NEW_UI_FILES = [TODOS_JS, SYNC_JS, SETTINGS_JS, VERSIONS_JS, APPROVALS_JS]

# 与 test_g11_ui1_copy 同口径：这些词只该出现在架构文档里
# （内部标识符的 key 位置豁免由 test_g11_ui1_copy 负责，这里只管纯文案词）
FORBIDDEN_PHRASES = [
    "配置驱动",
    "模块即完整工作台",
    "unified_universities",
    "XUEFENG_DB_PATH",
]


def _read(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


def _strip_comments(text: str) -> str:
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"^\s*//.*$", "", text, flags=re.M)
    return text


def test_todo_actions_are_wired():
    """待办认领/完成/退回：JS 有请求、模板有按钮。"""
    js = _strip_comments(_read(TODOS_JS))
    assert "/api/admin/todos/" in js, "待办动作没有请求地址"
    for action in ("claim", "complete", "reopen"):
        assert re.search(r'_submit\([^)]*"' + action + '"', js), (
            f"待办 {action} 没有调用点，界面无法完成闭环"
        )

    html = _strip_comments(_read(INDEX))
    for handler in ("claimTodo", "openComplete", "openReopen"):
        assert handler in html, f"待办清单缺少 {handler} 按钮"


def test_todo_state_is_rendered():
    """后端已回 task_state，界面必须显示状态，否则认领了也看不出来。"""
    js = _read(TODOS_JS)
    assert "task_state" in js, "未读取后端回传的任务状态"
    html = _strip_comments(_read(INDEX))
    assert "todoStateLabel" in html, "待办行未渲染任务状态"


def test_async_job_is_wired():
    """异步同步：提交走 /sync/async，进度靠 /jobs/{id} 轮询。"""
    js = _strip_comments(_read(SYNC_JS))
    assert "/api/admin/sync/async" in js, "同步仍只有阻塞式入口"
    assert "jobs/" in js, "缺少作业进度查询"
    assert "setInterval" in js and "clearInterval" in js, "轮询必须能停，否则离开页面还在刷"

    html = _strip_comments(_read(INDEX))
    assert "runSyncAsync" in html, "同步页没有接异步入口"
    assert "activeJob" in html, "同步页没有展示作业状态"


def test_backup_panel_is_wired():
    """备份：清单/创建/校验/下载四个动作都要能点到。"""
    js = _strip_comments(_read(SETTINGS_JS))
    assert "/api/admin/backups" in js, "备份清单未接"
    assert "/api/admin/backups/verify" in js, "备份校验未接"
    assert "/api/admin/backups/download" in js, "备份下载未接"

    html = _strip_comments(_read(INDEX))
    for handler in ("createBackup", "verifyBackup", "downloadBackup"):
        assert handler in html, f"备份面板缺少 {handler}"
    assert "数据库备份" in html, "设置页没有备份面板"


def test_no_fake_auto_backup_claim():
    """全仓没有定时任务，就不许在界面写「每周自动备份」。"""
    html = _strip_comments(_read(INDEX))
    assert not re.search(r"每周自动备份|每天自动备份|定时备份", html), (
        "界面宣称自动备份，但代码里没有任何定时任务（services/ 与 main.py 均无 scheduler）"
    )


def test_publish_goes_through_approval_or_superadmin_confirm():
    """非管理员走复核；管理员允许弹框确认后直发，但旧 publish/rollback 端点不得出现在界面。"""
    js = _strip_comments(_read(VERSIONS_JS))
    assert "/approvals/prepare" in js, "非管理员发布/回滚未走复核"
    assert "/publish-direct" in js, "管理员缺少确认后直接发布入口"
    assert 'role === "admin"' in js or "role === 'admin'" in js, "直发入口未按 admin 角色分流"
    assert re.search(r"if \(isAdmin\.value\)\s*\{[\s\S]{0,400}?publish-direct", js), (
        "publish-direct 未实际放在管理员分支内"
    )
    assert not re.search(r"/versions/\$\{year\}/(publish|rollback)(?=[\"'`])", js), (
        "发布/回滚仍直连已封死的旧端点"
    )
    html = _strip_comments(_read(INDEX))
    assert "提交复核发布" in html, "版本表按钮未改成提交复核"


def test_approval_page_blocks_self_confirm():
    """审批页必须存在，且把「自己不能确认自己」写在界面上。"""
    assert os.path.isfile(APPROVALS_JS), "缺少复核审批页"
    js = _strip_comments(_read(APPROVALS_JS))
    assert "proposed_by" in js and "confirm" in js, "审批页未调用确认接口"
    assert "!isSelf" in js, "待我确认列表未排除本人提交的审批"

    html = _strip_comments(_read(INDEX))
    assert "page === 'approvals'" in html, "审批页未注册到界面"
    assert "自己提的审批自己确认不了" in html, "界面没有说明禁止自确认"


def test_approval_page_is_in_nav():
    """页面存在但导航里点不到，等于不存在。"""
    js = _strip_comments(_read(MAIN_JS))
    assert '"approvals"' in js and "复核审批" in js, "导航缺少复核审批入口"
    assert "loadApprovals" in js, "进入审批页不加载数据"


def test_no_duplicate_label_helpers():
    """各页面组合函数同名导出会互相覆盖（main.js 按顺序 spread，后者赢）。

    真事：warehouse.js 与 versions.js 都导出 statusLabel，仓储那个展开在后，
    版本表状态因此显示成 published 原文而不是「生效中」。改名的同时上锁。
    """
    pages = os.path.join(ADMIN, "src", "pages")
    seen: dict[str, list[str]] = {}
    for name in sorted(os.listdir(pages)):
        if not name.endswith(".js"):
            continue
        text = _read(os.path.join(pages, name))
        for m in re.finditer(r"^  const (\w*Label) = ", text, re.M):
            seen.setdefault(m.group(1), []).append(name)
    dup = {k: v for k, v in seen.items() if len(v) > 1}
    assert not dup, "页面导出重名，模板会取到错误实现：" + json.dumps(dup, ensure_ascii=False)


def test_new_ui_files_keep_language_clean():
    """新增页面同样不印开发者词。"""
    hits = []
    for path in [INDEX, MAIN_JS, *NEW_UI_FILES]:
        text = _strip_comments(_read(path))
        for phrase in FORBIDDEN_PHRASES:
            if phrase in text:
                hits.append(f"{os.path.basename(path)}: {phrase}")
    assert not hits, "新增界面泄漏开发者词：" + "；".join(hits)
