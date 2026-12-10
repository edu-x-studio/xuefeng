"""W5 口径同源门禁：2868/2893/112/115 只能来自统计出口，不能在业务代码里写死。"""

import ast
import os
import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
WHITELIST = {
    BACKEND / "services" / "university_stats.py",
    BACKEND / "services" / "options.py",
    REPO / "frontend" / "src" / "constants" / "stats.ts",
}
ELITE_CONTEXT = re.compile(r"elite|985|211|身份|精英", re.IGNORECASE)
TOTAL_NUMBERS = {2868, 2893}
ELITE_NUMBERS = {112, 115}


def _rel(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def _python_violations(path: Path) -> list[str]:
    source = path.read_text(encoding="utf-8")
    lines = source.splitlines()
    tree = ast.parse(source, filename=str(path))
    out: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Constant) or type(node.value) is not int:
            continue
        value = node.value
        is_elite = value in ELITE_NUMBERS and bool(ELITE_CONTEXT.search(lines[node.lineno - 1]))
        if value in TOTAL_NUMBERS or is_elite:
            out.append(f"{_rel(path, BACKEND)}:{node.lineno}: {value}")
    return out


def _ts_violations(path: Path) -> list[str]:
    out: list[str] = []
    for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith(("//", "*", "/*")):
            continue
        for match in re.finditer(r"(?<!\d)(2868|2893|112|115)(?!\d)", line):
            value = int(match.group(1))
            if value in TOTAL_NUMBERS or ELITE_CONTEXT.search(line):
                out.append(f"{_rel(path, REPO)}:{lineno}: {value}")
    return out


def test_backend_business_code_has_no_hardcoded_metrics():
    violations: list[str] = []
    for base in (BACKEND / "services", BACKEND / "routers"):
        for path in base.rglob("*.py"):
            if path in WHITELIST:
                continue
            violations.extend(_python_violations(path))
    assert not violations, (
        "口径数字必须从 university_stats / options 取，发现硬编码：\n" + "\n".join(violations)
    )


def test_frontend_code_reads_metrics_from_stats():
    violations: list[str] = []
    root = REPO / "frontend" / "src"
    for path in list(root.rglob("*.ts")) + list(root.rglob("*.vue")):
        if path in WHITELIST:
            continue
        violations.extend(_ts_violations(path))
    assert not violations, "前端不得写死院校规模/精英数：\n" + "\n".join(violations)


def test_scanner_catches_negative_sample(tmp_path):
    """扫描器自检：写死的比较必须被识别，注释和志愿数不误伤。"""
    bad = tmp_path / "bad.py"
    bad.write_text("def f(n):\n    return n == 2868\n", encoding="utf-8")
    assert _python_violations(bad)

    allowed = tmp_path / "allowed.py"
    allowed.write_text("MAX_VOLUNTEERS = 112\n", encoding="utf-8")
    assert not _python_violations(allowed)

    bad_ts = tmp_path / "bad.ts"
    bad_ts.write_text("const elite = 115;\n", encoding="utf-8")
    assert _ts_violations(bad_ts)

    allowed_ts = tmp_path / "allowed.ts"
    allowed_ts.write_text("const undergrad = 112; // 志愿数\n", encoding="utf-8")
    assert not _ts_violations(allowed_ts)
