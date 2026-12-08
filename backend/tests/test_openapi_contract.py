"""G7 OpenAPI 契约守卫。

锁定三件事，防止后续路由改造回退：
1. app 可导入、OpenAPI schema 可生成（返回注解不会触发 FastAPIError）；
2. 所有路由函数都有返回类型注解（类型可检查，文档可信赖）；
3. JSON 响应端点在 schema 中有明确 object schema（无 `any` 类型泄漏）；
   文件/流式下载端点则明确「无 JSON schema」，避免误判为泄漏。
"""

import ast
from pathlib import Path

import main

BACKEND_DIR = Path(__file__).resolve().parents[1]
HTTP_METHODS = {"get", "post", "put", "delete", "patch"}
DOWNLOAD_PATHS = {
    "/api/admin/export/health-snapshot.json",
    "/api/admin/export/universities.csv",
    "/api/admin/export/baselines.csv",
    "/api/admin/source-archive/{artifact_id}/file",
    "/api/admin/backups/download",
}


def _route_functions():
    """收集所有被 HTTP 方法装饰器修饰的路由函数及其返回注解。"""
    files = list((BACKEND_DIR / "routers").rglob("*.py")) + [BACKEND_DIR / "main.py"]
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            is_route = False
            for deco in node.decorator_list:
                fn = deco.func if isinstance(deco, ast.Call) else deco
                if isinstance(fn, ast.Attribute) and fn.attr in HTTP_METHODS:
                    is_route = True
            if is_route:
                yield path, node


def test_openapi_schema_generates():
    schema = main.app.openapi()
    assert "paths" in schema
    assert len(schema["paths"]) >= 100


def test_all_routes_have_return_annotation():
    missing = []
    for path, node in _route_functions():
        if node.returns is None:
            missing.append(f"{path.relative_to(BACKEND_DIR)}:{node.lineno} {node.name}")
    assert not missing, "以下路由缺少返回类型注解:\n" + "\n".join(missing)


def test_json_responses_have_object_schema():
    schema = main.app.openapi()
    no_schema = []
    for path, item in schema["paths"].items():
        for method, op in item.items():
            if method not in HTTP_METHODS:
                continue
            r200 = op.get("responses", {}).get("200", {})
            js = r200.get("content", {}).get("application/json")
            if not js or not js.get("schema"):
                no_schema.append(f"{method.upper()} {path}")
    # 仅允许已知的非 JSON 端点没有 JSON schema：文件/流式下载 + Prometheus 文本指标
    allowed_non_json = {f"GET {p}" for p in DOWNLOAD_PATHS} | {"GET /metrics"}
    unexpected = sorted(set(no_schema) - allowed_non_json)
    assert not unexpected, "JSON 端点出现空/any 响应 schema:\n" + "\n".join(unexpected)


def test_download_endpoints_declared_as_response():
    """下载端点返回注解必须是 Response 子类（FastAPI 才跳过响应校验）。"""
    response_types = {"Response", "StreamingResponse", "FileResponse", "JSONResponse"}
    checked = 0
    for _path, node in _route_functions():
        ann = ast.unparse(node.returns) if node.returns else ""
        if ann in response_types:
            checked += 1
    # 3 个 StreamingResponse + 1 个 FileResponse（root 用 Any，因为 include_in_schema=False）
    assert checked >= 4, f"Response 子类注解不足，仅找到 {checked} 个"
