"""B1 验收：全对象后台的权威源 namespace 补齐 + 目录型种子索引。

铁律：DB 是唯一权威源；种子文件仅在构建期灌库；目录型大表只入索引，
明细仍走既有端点，避免 2MB 文档破坏权威表单文档口径。
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def test_all_namespaces_registered():
    from services import authoritative as A
    need = {
        "police_registry", "employment_paths", "school_graph",
        "domain_glossary", "rank_tables",
    }
    assert need <= set(A.SEEDS)
    assert len(A.SEEDS) == 20


def test_shared_seed_dirs():
    from services import authoritative as A
    assert {"content", "school_graph", "domain_glossary"} <= A.SHARED_SEEDS
    assert "rank_tables" in A.DIR_SEEDS


def test_dir_index_is_summary_not_raw():
    from services import authoritative as A
    idx = A._dir_index("rank_tables/")
    assert idx["years"] == [2022, 2023, 2024, 2025, 2026]
    assert len(idx["provinces"]) >= 30
    assert "_sync_status" not in idx["provinces"]
    assert idx["files"] > 0
    assert "source_dir" in idx


def test_seed_into_is_idempotent():
    from db.database import session_scope
    from services import authoritative as A
    with session_scope() as s:
        A.seed_into(s)  # 首轮（已有库则 skip）
        before = set(A.namespaces())
        A.seed_into(s)  # 重跑不应新增/覆盖
        after = set(A.namespaces())
    assert before == after
    assert {"school_graph", "domain_glossary", "police_registry"} <= after
