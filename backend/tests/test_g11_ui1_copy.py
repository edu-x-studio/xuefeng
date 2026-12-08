"""G11-UI1 门禁：后台界面不得把内部标识符与开发者文案印给使用者。

背景：产品/运营实测后反馈「像一坨屎，看都没法看」。根因不是功能缺失，
而是把架构说明书当界面正文：看板正中一块「设计原则」、每个工作台顶上一句
「配置驱动，新增实体无需写新页面」、登录页印 XUEFENG_ADMIN_USER 环境变量、
审计表直接渲染 auth:volunteer_limits_official / aggregate 这类内部值。

这条门禁只守「文案与标识符暴露」，守不住布局与密度（那要靠固定尺寸截图复看）。
"""

import os
import re

ADMIN = os.path.join(os.path.dirname(__file__), "..", "admin")
INDEX = os.path.join(ADMIN, "index.html")
MAIN_JS = os.path.join(ADMIN, "src", "main.js")
EDITOR_JS = os.path.join(ADMIN, "src", "components", "EntityEditor.js")

# 面向使用者可见的模板/脚本文件（组件与页面组合函数都算）
UI_FILES = [
    INDEX,
    MAIN_JS,
    EDITOR_JS,
    os.path.join(ADMIN, "src", "pages", "accounts.js"),
    os.path.join(ADMIN, "src", "pages", "settings.js"),
]


def _read(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


# 只在界面文案里出现即违规的词；注释里的施工术语不算（用 _strip_comments 处理）
FORBIDDEN_PHRASES = [
    "配置驱动，新增实体无需写新页面",
    "模块即完整工作台",
    "设计原则 · ",
    "能力没有删减",
    "这里只显示「现在该做什么」",
    "暂无专用作业端点",
    "暂不提供入口",
]

# 环境变量名不应出现在给用户看的界面里（部署文档里可以）
FORBIDDEN_ENV = [
    "XUEFENG_ADMIN_USER",
    "XUEFENG_ADMIN_PASSWORD",
    "XUEFENG_AUTH_SECRET",
    "XUEFENG_DATABASE_URL",
    "XUEFENG_DB_PATH",
]

# 内部标识符：审计数据集、血统取值、统一池表名
FORBIDDEN_IDENTIFIERS = [
    "auth:volunteer_limits_official",
    "auth:volunteer_limits",
    "auth:exam_authorities",
    "auth:major_catalog",
    "draft:school_line",
    "unified_universities",
    "MIL_*",
    "official_transcribed",
]


def _strip_comments(text: str) -> str:
    """去掉 HTML 注释与 JS 行注释，只留会渲染/会输出到界面的部分。"""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"^\s*//.*$", "", text, flags=re.M)
    return text


def test_no_developer_copy_in_ui():
    hits = []
    for path in UI_FILES:
        text = _strip_comments(_read(path))
        for phrase in FORBIDDEN_PHRASES:
            if phrase in text:
                hits.append(f"{os.path.basename(path)}: {phrase}")
    assert not hits, "界面仍存在开发者文案：" + "；".join(hits)


def test_no_env_var_names_in_ui():
    hits = []
    for path in (INDEX, MAIN_JS):
        text = _strip_comments(_read(path))
        for name in FORBIDDEN_ENV:
            if name in text:
                hits.append(f"{os.path.basename(path)}: {name}")
    assert not hits, "界面仍把环境变量名印给使用者：" + "；".join(hits)


def test_no_internal_identifiers_in_ui():
    """内部标识符只能作为映射表的 key 出现，不能作为可见文案输出。

    合法形态只有两种：
      `"auth:xxx": "中文"` 或 `auth_xxx: '中文'`（key 后面紧跟冒号）
    其余位置（模板文本、字符串拼接、直接渲染）一律算泄漏。
    另需按词边界匹配，否则 auth:volunteer_limits 会命中 auth:volunteer_limits_official。
    """
    hits = []
    for path in (INDEX, MAIN_JS, EDITOR_JS):
        text = _strip_comments(_read(path))
        for ident in FORBIDDEN_IDENTIFIERS:
            pattern = r"(?<![\w:-])" + re.escape(ident) + r"(?![\w:-])"
            for m in re.finditer(pattern, text):
                tail = text[m.end() : m.end() + 4]
                # key 位置：后面跟着引号+冒号，或直接冒号
                is_key = re.match(r'^\s*["\']?\s*:', tail) is not None
                if not is_key:
                    line_no = text.count("\n", 0, m.start()) + 1
                    hits.append(f"{os.path.basename(path)}:{line_no}: {ident}")
                    break
    assert not hits, "界面仍直接渲染内部标识符：" + "；".join(hits)


def test_default_landing_is_todos_not_raw_table():
    """落地页必须是人能看懂「今天该做什么」的待办页，不是一屏密表。"""
    js = _read(MAIN_JS)
    assert 'const page = ref("todos")' in js, "默认落地页应为今日待办"


def test_no_dark_theme_class_left():
    """浅色主题已切换完成，html 上不应再挂 dark 类。"""
    html = _read(INDEX)
    assert 'class="dark"' not in html, "index.html 仍挂着 dark 主题类"


def test_styles_are_light_theme():
    css = _read(os.path.join(ADMIN, "styles.css"))
    assert "--bg: #f4f6fa" in css, "样式变量未切换到浅色主题"
    assert "#0f1115" not in css, "样式里仍残留深色底"
