"""后台免构建 ESM 跨模块导出一致性检查。

背景：后台用原生 <script type="module">，不做打包。若某模块 import 的命名导出
在目标模块中不存在，浏览器在「模块解析阶段」即报错，整个 main.js 不执行、
app.mount() 不运行 → 页面一片空白，且服务端日志完全看不到（纯前端错误）。

node --check 只校验单文件语法，抓不到这类跨模块问题；本测试填补该空白。
"""
import pathlib
import re

SRC = pathlib.Path(__file__).resolve().parents[1] / "admin" / "src"

_IMPORT_RE = re.compile(r"import\s*\{([^}]+)\}\s*from\s*[\"']([^\"']+)[\"']", re.S)
_EXPORT_DESTRUCT_RE = re.compile(r"export\s+const\s*\{([^}]+)\}\s*=", re.S)
_EXPORT_CONST_RE = re.compile(r"export\s+const\s+([A-Za-z_$][\w$]*)")
_EXPORT_FUN_RE = re.compile(r"export\s+(?:async\s+)?function\s+([A-Za-z_$][\w$]*)")
_EXPORT_LIST_RE = re.compile(r"export\s*\{([^}]+)\}", re.S)


def _clean(name: str) -> str:
    name = name.strip()
    if ":" in name:          # export { local as public } 取 public；解构 {a: b} 取 b
        name = name.split(":", 1)[1].strip()
    if " as " in name:       # import { a as b } 实际取 a
        name = name.split(" as ", 1)[0].strip()
    return name


def _exported_names(path: pathlib.Path) -> set[str]:
    text = path.read_text(encoding="utf-8")
    names: set[str] = set()
    for m in _EXPORT_DESTRUCT_RE.finditer(text):
        names.update(_clean(part) for part in m.group(1).split(",") if _clean(part))
    names.update(_EXPORT_CONST_RE.findall(text))
    names.update(_EXPORT_FUN_RE.findall(text))
    for m in _EXPORT_LIST_RE.finditer(text):
        names.update(_clean(part) for part in m.group(1).split(",") if _clean(part))
    return names


def test_all_named_imports_resolve():
    problems: list[str] = []
    for src in sorted(SRC.rglob("*.js")):
        text = src.read_text(encoding="utf-8")
        for m in _IMPORT_RE.finditer(text):
            spec = m.group(2)
            if not spec.startswith("."):        # 忽略裸模块（vue/element 等）
                continue
            target = (src.parent / spec).resolve()
            rel = src.relative_to(SRC)
            if not target.exists():
                problems.append(f"{rel}: 导入目标不存在 -> {spec}")
                continue
            exported = _exported_names(target)
            for raw in m.group(1).split(","):
                name = _clean(raw)
                if not name:
                    continue
                if name not in exported:
                    problems.append(
                        f"{rel}: 导入 {{{name}}} 自 {spec}，但目标未导出 "
                        f"(目标导出: {sorted(exported)})"
                    )
    assert not problems, "\n" + "\n".join(problems)


def test_main_js_no_duplicate_const_in_setup():
    """回归护栏：main.js 的 setup() 作用域内不得重复声明同名 const/let。

    背景：第 41 与 133 行曾各声明一次 `const entityKey`，node --check 按 CommonJS
    解析抓不到，但浏览器以 ESM 加载时会抛
    `SyntaxError: Identifier 'entityKey' has already been declared`，
    导致 app.mount() 不执行、整个后台白屏，且服务端日志无痕。
    """
    main = (SRC / "main.js").read_text(encoding="utf-8")
    lines = main.splitlines()
    # 定位 setup() {...} 的行区间（到函数返回 app.use 前的 setup 结束）
    start = next((i for i, l in enumerate(lines) if re.search(r"\bsetup\s*\(\s*\)\s*\{", l)), None)
    assert start is not None, "main.js 未找到 setup()"
    depth = 0
    end = len(lines)
    for i in range(start, len(lines)):
        depth += lines[i].count("{") - lines[i].count("}")
        if i > start and depth == 0:
            end = i
            break
    scope = "\n".join(lines[start:end])
    declared: dict[str, int] = {}
    problems: list[str] = []
    for m in re.finditer(r"\b(const|let)\s+([A-Za-z_$][\w$]*)\s*=", scope):
        name = m.group(2)
        if name in declared:
            # 排除合法的块级作用域重复（if/for 块内）——这里只看缩进层级为 setup 顶层的声明
            line_no = scope[:m.start()].count("\n") + start + 1
            indent = len(lines[line_no - 1]) - len(lines[line_no - 1].lstrip())
            if indent <= 4:  # setup 顶层声明统一 4 空格缩进
                problems.append(f"第 {declared[name]} 与 {line_no} 行重复声明 const/let {name}")
        else:
            declared[name] = scope[:m.start()].count("\n") + start + 1
    assert not problems, "main.js setup() 重复声明：\n" + "\n".join(problems)


def test_entity_editor_imports_define_component():
    """回归护栏：EntityEditor 依赖 defineComponent，vue.js 桥接层必须导出它。"""
    vue = (SRC / "vue.js").read_text(encoding="utf-8")
    assert "defineComponent" in _exported_names(SRC / "vue.js"), (
        "vue.js 未导出 defineComponent，EntityEditor 导入会失败导致整页空白"
    )


def test_vendor_sourcemap_refs_resolve():
    """vendor 脚本若声明 sourceMappingURL，对应 .map 必须存在，否则 DevTools 报 404。"""
    vendor = SRC.parent / "vendor"
    dangling: list[str] = []
    for js in sorted(vendor.glob("*.js")):
        text = js.read_text(encoding="utf-8", errors="ignore")
        for m in re.finditer(r"sourceMappingURL=([^\s]+)", text):
            map_path = (js.parent / m.group(1)).resolve()
            if not map_path.exists():
                dangling.append(f"{js.name} -> {m.group(1)} (不存在)")
    assert not dangling, "悬空的 sourcemap 引用:\n" + "\n".join(dangling)


def test_admin_static_no_cache_middleware():
    """后台静态资源必须禁缓存，否则 pull 新代码后浏览器仍加载旧的 ESM 导致整页空白。"""
    main_py = (SRC.parents[1] / "main.py").read_text(encoding="utf-8")
    assert "@app.middleware(\"http\")" in main_py, "缺少 HTTP 中间件"
    assert "no-cache" in main_py, "未给静态资源设置 no-cache"
    assert "path.startswith(\"/admin/\")" in main_py, "no-cache 中间件未限定 /admin 路径"
