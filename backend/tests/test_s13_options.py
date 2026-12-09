"""S13-B6 门禁：静态资源目录单一真源。

省份此前在 `school_lines` / `acquisition` / `data_lineage` 各存一份手写列表，
前端 `constants/index.ts` 还有第四份。本测试用 AST 扫描锁死「只允许一处定义」，
并把前端副本与后端目录对齐（前端选择器需要同步数组，暂不做运行时拉取，
但漂移必须在 CI 就红）。
"""

import ast
import os
import re
import sys

from fastapi.testclient import TestClient

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import main
from services import options as OPT

SERVICES_DIR = os.path.join(os.path.dirname(__file__), "..", "services")
FRONTEND_CONST = os.path.join(
    os.path.dirname(__file__), "..", "..", "frontend", "src", "constants", "index.ts"
)
PROVINCE_NAMES = {"PROVINCES", "_ALL_PROVINCES"}

c = TestClient(main.app)


def _province_literal_owners() -> list[str]:
    owners = []
    for name in sorted(os.listdir(SERVICES_DIR)):
        if not name.endswith(".py"):
            continue
        path = os.path.join(SERVICES_DIR, name)
        tree = ast.parse(open(path, encoding="utf-8").read(), filename=path)
        for node in tree.body:
            if not isinstance(node, (ast.Assign, ast.AnnAssign)):
                continue
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if not any(isinstance(t, ast.Name) and t.id in PROVINCE_NAMES for t in targets):
                continue
            value = node.value
            if isinstance(value, (ast.List, ast.Tuple)) and len(value.elts) >= 10:
                owners.append(name)
    return owners


def test_province_list_defined_once():
    owners = _province_literal_owners()
    assert owners == ["options.py"], f"省份列表出现多处字面量：{owners}"


def test_options_catalog_shape():
    cat = OPT.catalog()
    assert set(cat) >= {"provinces", "levels", "subjects", "batches", "years", "source"}
    assert len(cat["provinces"]) == 31
    assert cat["levels"] == ["本科", "专科"]
    assert "物理类" in cat["subjects"] and "历史类" in cat["subjects"]
    assert cat["years"]["ingest_years"][0] == 2015
    assert cat["years"]["ingest_years"][-1] == 2030


def test_options_returns_copies():
    first = OPT.provinces()
    first.append("火星")
    assert len(OPT.provinces()) == 31, "目录必须返回副本，调用方改动不得污染全局"


def test_frontend_province_list_matches_backend():
    text = open(FRONTEND_CONST, encoding="utf-8").read()
    block = re.search(r"provinces:\s*\[(.*?)\]", text, re.S)
    assert block, "未在 constants/index.ts 找到省份列表"
    front = re.findall(r'"([^"]+)"', block.group(1))
    assert front == OPT.provinces(), (
        f"前端省份与后端目录不一致：仅前端 {set(front) - set(OPT.provinces())}，"
        f"仅后端 {set(OPT.provinces()) - set(front)}"
    )


def test_options_endpoint_matches_catalog():
    payload = c.get("/api/meta/options").json()
    assert payload["ok"] is True
    assert payload["provinces"] == OPT.provinces()
    assert payload["levels"] == OPT.levels()
    assert payload["years"]["ingest_years"] == OPT.years()["ingest_years"]
