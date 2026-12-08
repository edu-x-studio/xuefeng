"""G11-B0-5 门禁：后台不留假按钮/占位提示。

说明：按钮是否绑定事件属于 UI 静态契约，无法用 HTTP 真请求验证，故本组用
AST 式的源码扫描（解析 <el-button> 开标签的属性），这是唯一可行手段。
其余四组门禁全部是真请求/真调用。

项目自己的 ARCHITECTURE.md 写明「不留假按钮」，但实测存在：
- EntityEditor.js / ImportWizard.js 共 6 个按钮无 @click；
- index.html 有 8 个按钮仅 notify() 提示、7 处「待开放」。
"""

import os
import re

ADMIN = os.path.join(os.path.dirname(__file__), "..", "admin")
FILES = [
    os.path.join(ADMIN, "index.html"),
    os.path.join(ADMIN, "src", "components", "EntityEditor.js"),
    os.path.join(ADMIN, "src", "components", "ImportWizard.js"),
]


def _buttons(path: str) -> list[tuple[str, str]]:
    with open(path, encoding="utf-8") as f:
        text = f.read()
    out = []
    # 注意：v-if="step > 1" 这类属性值里的 > 会提前结束 [^>]* 匹配，
    # 导致后续 @click 落进 body。因此把 attrs+body 合起来做事件检测。
    for m in re.finditer(r"<el-button\b([^>]*)>(.*?)</el-button>", text, re.S):
        raw, body = m.group(1), re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", m.group(2))).strip()
        out.append((raw + " " + m.group(2), body))  # 检测串包含被截断部分
    return out


def test_no_dead_buttons_without_click():
    dead = []
    for path in FILES:
        for attrs, label in _buttons(path):
            if (
                "@click" not in attrs
                and 'type="submit"' not in attrs
                and not label.startswith("确")
            ):
                dead.append(f"{os.path.basename(path)}:{label}")
    assert not dead, f"发现无事件按钮：{dead}"


def test_no_notify_placeholder_buttons():
    notify = []
    for path in FILES:
        for attrs, label in _buttons(path):
            if "notify(" in attrs:
                notify.append(f"{os.path.basename(path)}:{label}")
    assert not notify, f"发现仅提示不执行的按钮：{notify}"


def test_no_daikaifang_text():
    with open(os.path.join(ADMIN, "index.html"), encoding="utf-8") as f:
        text = f.read()
    assert "待开放" not in text, "仍存在「待开放」占位文案"
