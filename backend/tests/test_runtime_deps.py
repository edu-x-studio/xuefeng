"""运行时依赖契约（G10-B0）。

为什么需要这条护栏
------------------
G1 把配置收敛到 ``services/config.py`` 时引入了 ``pydantic_settings``，但它只写进了
``requirements-dev.txt``；生产镜像（Dockerfile / render.yaml）只装 ``requirements.txt``，
于是「CI 全绿、镜像启动即 ModuleNotFoundError」。同类问题还有懒加载的 ``pdfplumber``
（PDF 投档表解析用，未声明则调用即 500）。

契约
----
1. **模块级（eager）第三方导入**必须能在 ``requirements.txt`` 找到同名发行包；
2. **函数内（lazy）导入**允许是可选项，但必须登记在 ``LAZY_ALLOWED`` 并写明原因，
   否则同样失败——避免"懒加载"变成"永不声明的后门"；
3. 只检查运行时清单，不看 ``requirements-dev.txt``：测试环境装得全，永远抓不到生产缺口。
"""

from __future__ import annotations

import ast
import pathlib
import re
import sys

BACKEND = pathlib.Path(__file__).resolve().parents[1]
REQUIREMENTS = BACKEND / "requirements.txt"
REQ_LINE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")

# 惰性导入的可选能力：{导入名: 缺失时的行为说明}
# 只要在这里登记，就必须在代码里给出可读的降级提示（不能直接 500）。
LAZY_ALLOWED: dict[str, str] = {}

# 发行名与导入名不一致的特例（左边是 import，右边是 requirements 里的名字）
DIST_ALIAS: dict[str, str] = {
    "pydantic_settings": "pydantic-settings",
    "yaml": "pyyaml",
    "pil": "pillow",
    "bs4": "beautifulsoup4",
    "cv2": "opencv-python",
}


def _normalize(name: str) -> str:
    """按 PEP 503 归一化：小写，`-`/`.` 统一成 `_`。"""
    return name.lower().replace("-", "_").replace(".", "_")


def _declared() -> set[str]:
    names: set[str] = set()
    for raw in REQUIREMENTS.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        m = REQ_LINE.match(line)
        if m:
            names.add(_normalize(m.group(1)))
    return names


def _local_packages() -> set[str]:
    """仓库内的本地模块：顶层目录/入口模块 + routers|services|db 下的单文件模块。

    后者必须算本地，否则 ``services/equiv_score.py`` 里那句
    ``import rank_tables as _RT``（脚本模式回退）会被误判成第三方包。
    """
    local = {p.name for p in BACKEND.iterdir() if p.is_dir() and not p.name.startswith(".")}
    local |= {p.stem for p in BACKEND.glob("*.py")}
    for sub in ("routers", "services", "db"):
        directory = BACKEND / sub
        if directory.is_dir():
            local |= {p.stem for p in directory.glob("*.py")}
    return local


def _source_files() -> list[pathlib.Path]:
    files = [BACKEND / "main.py"]
    for sub in ("routers", "services", "db"):
        files.extend(sorted((BACKEND / sub).rglob("*.py")))
    return [f for f in files if f.exists()]


def _collect_imports(tree: ast.AST, *, eager: bool) -> set[str]:
    """收集模块级（eager=True）或函数体内（eager=False）的第三方导入。

    用 ancestor 标记而不是"抓所有 Import"，才能区分「启动就要有」和「用到才需要」。
    """
    found: set[str] = set()

    def visit(node: ast.AST, in_function: bool) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            in_function = True
        matched_scope = (not in_function) if eager else in_function
        if matched_scope and isinstance(node, ast.Import):
            found.update(alias.name.split(".")[0] for alias in node.names)
        elif matched_scope and isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            # 相对导入（level>0）与 `from . import x` 都是本地模块
            found.add(node.module.split(".")[0])
        for child in ast.iter_child_nodes(node):
            visit(child, in_function)

    visit(tree, False)
    return found


def _eager_imports(tree: ast.AST) -> set[str]:
    """模块级第三方导入（含模块级 try/if 块内的），不含函数体内的懒加载。"""
    return _collect_imports(tree, eager=True)


def _lazy_imports(tree: ast.AST) -> set[str]:
    """函数体内的第三方导入（可选能力）。"""
    return _collect_imports(tree, eager=False)


def _third_party(names: set[str]) -> set[str]:
    local = _local_packages()
    return {n for n in names if n not in sys.stdlib_module_names and n not in local}


def _collect(collector) -> set[str]:
    out: set[str] = set()
    for path in _source_files():
        out |= _third_party(collector(ast.parse(path.read_text(encoding="utf-8"))))
    return out


def effective_dist(name: str) -> str:
    return _normalize(DIST_ALIAS.get(name, name))


def test_eager_third_party_imports_are_declared():
    """模块级导入的第三方包必须在 requirements.txt 声明（P0：生产镜像不再缺包）。"""
    declared = _declared()
    missing = sorted(n for n in _collect(_eager_imports) if effective_dist(n) not in declared)
    assert not missing, (
        "以下模块级导入未在 requirements.txt 声明（生产镜像会启动失败）：\n"
        + "\n".join(f"  - {n}（应声明为 {effective_dist(n)}）" for n in missing)
    )


def test_lazy_imports_are_declared_or_allowlisted():
    """懒加载的第三方包：要么声明，要么进 LAZY_ALLOWED 并写明降级行为。"""
    declared = _declared()
    undeclared = {n for n in _collect(_lazy_imports) if effective_dist(n) not in declared}
    unexpected = sorted(undeclared - set(LAZY_ALLOWED))
    assert not unexpected, "以下函数内导入既未声明也未登记 LAZY_ALLOWED：\n" + "\n".join(
        f"  - {n}" for n in unexpected
    )
    for name, reason in LAZY_ALLOWED.items():
        assert reason.strip(), f"LAZY_ALLOWED[{name}] 必须写明缺失时的降级行为"


def test_requirements_cover_dev_only_gap():
    """``pydantic-settings`` 这类运行时配置依赖绝不能只出现在 dev 清单。"""
    runtime = _declared()
    assert "pydantic_settings" in runtime, (
        "requirements.txt 缺少 pydantic-settings：services/config.py 在模块级导入它"
    )
