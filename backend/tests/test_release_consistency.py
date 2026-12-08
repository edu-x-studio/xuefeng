"""发布一致性契约（G10-B0）。

两类漂移，成本都很高但发现都很晚：
1. **Python 版本**：CI 跑 3.11、镜像用 3.13、文档写 3.12——CI 绿不代表镜像能跑。
   本测试要求 6 处声明收敛到同一个 `主.次` 版本。
2. **依赖上界**：只有 ``fastapi`` 有上界，其余靠 ``>=`` 裸奔；CI 每天装到的版本
   都可能不同，同一次提交昨天绿今天红。本测试要求每条运行时依赖都带 ``<`` 上界。
"""

from __future__ import annotations

import pathlib
import re

BACKEND = pathlib.Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent


def _read(path: pathlib.Path) -> str:
    return path.read_text(encoding="utf-8")


def declared_python_versions() -> dict[str, tuple[int, int]]:
    """收集全仓 Python 版本声明（主.次），键为声明位置。"""
    found: dict[str, tuple[int, int]] = {}

    def put(label: str, text: str) -> None:
        m = re.search(r"(\d+)\.(\d+)", text)
        if m:
            found[label] = (int(m.group(1)), int(m.group(2)))

    for label, path in (
        ("根 .python-version", ROOT / ".python-version"),
        ("backend/.python-version", BACKEND / ".python-version"),
    ):
        if path.exists():
            put(label, _read(path).strip())

    pyproject = _read(BACKEND / "pyproject.toml")
    m = re.search(r'requires-python\s*=\s*"[^"]*?(\d+)\.(\d+)', pyproject)
    if m:
        found["pyproject requires-python"] = (int(m.group(1)), int(m.group(2)))
    m = re.search(r'^python_version\s*=\s*"(\d+)\.(\d+)"', pyproject, re.MULTILINE)
    if m:
        found["pyproject mypy"] = (int(m.group(1)), int(m.group(2)))

    ci = ROOT / ".github/workflows/ci.yml"
    if ci.exists():
        for value in re.findall(r'python-version:\s*"(\d+)\.(\d+)"', _read(ci)):
            found["CI python-version"] = (int(value[0]), int(value[1]))

    dockerfile = BACKEND / "Dockerfile"
    if dockerfile.exists():
        m = re.search(r"^FROM\s+python:(\d+)\.(\d+)", _read(dockerfile), re.MULTILINE)
        if m:
            found["Dockerfile FROM"] = (int(m.group(1)), int(m.group(2)))

    render = ROOT / "render.yaml"
    if render.exists():
        m = re.search(r'PYTHON_VERSION[\s\S]{0,120}?value:\s*"(\d+)\.(\d+)"', _read(render))
        if m:
            found["render.yaml PYTHON_VERSION"] = (int(m.group(1)), int(m.group(2)))

    return found


def test_python_version_is_single_source():
    versions = declared_python_versions()
    assert len(versions) >= 6, f"版本声明点少于预期（{sorted(versions)}），检查解析规则是否失效"
    distinct = sorted(set(versions.values()))
    assert len(distinct) == 1, "Python 版本声明不一致（CI 绿 ≠ 镜像能跑）：\n" + "\n".join(
        f"  - {label}: {v[0]}.{v[1]}" for label, v in versions.items()
    )


def test_runtime_requirements_have_upper_bounds():
    """每条运行时依赖都要有上界，避免 CI 每天装到不同大版本。"""
    missing: list[str] = []
    for raw in _read(BACKEND / "requirements.txt").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        if "<" not in line:
            missing.append(line)
    assert not missing, "以下运行时依赖缺少上界（应写成 `>=x.y,<z`）：\n" + "\n".join(
        f"  - {m}" for m in missing
    )


def _dist_name(line: str) -> str:
    """从 `pkg[extra]>=1,<2` 取归一化发行名。"""
    head = re.split(r"[<>=!\[;\s]", line, maxsplit=1)[0]
    return head.lower().replace("-", "_").replace(".", "_")


def test_lock_covers_every_runtime_requirement():
    """锁文件必须覆盖 requirements.txt 的每一条，否则镜像装的是旧版本。"""
    lock = BACKEND / "requirements.lock"
    assert lock.exists(), "缺少 requirements.lock：请跑 scripts/freeze_deps.sh"
    pinned = {
        _dist_name(line)
        for line in _read(lock).splitlines()
        if line.strip() and not line.startswith("#")
    }
    declared = []
    for raw in _read(BACKEND / "requirements.txt").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        declared.append(_dist_name(line))
    missing = [d for d in declared if d not in pinned]
    assert not missing, (
        "requirements.lock 与 requirements.txt 不同步（改依赖后请重跑 scripts/freeze_deps.sh）：\n"
        + "\n".join(f"  - {m}" for m in missing)
    )
