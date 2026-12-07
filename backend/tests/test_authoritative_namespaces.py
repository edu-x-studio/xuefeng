"""B1 验收：全对象后台的权威源 namespace 补齐 + 目录型种子索引。

铁律：DB 是唯一权威源；种子文件仅在构建期灌库；目录型大表只入索引，
明细仍走既有端点，避免 2MB 文档破坏权威表单文档口径。
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def test_all_namespaces_registered():
    from services import authoritative as A

    need = {"police_registry", "employment_paths", "rank_tables"}
    assert need <= set(A.SEEDS)
    assert len(A.SEEDS) == 17
    # 内容三类已改行级表，不再是 blob namespace
    assert not ({"content", "school_graph", "domain_glossary"} & set(A.SEEDS))


def test_shared_seed_dirs():
    from services import authoritative as A

    # 内容类已删除 blob 种子；shared 种子集合为空
    assert set() == A.SHARED_SEEDS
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
    assert "police_registry" in after
    # 内容三类不再作为 blob namespace 入库
    assert not ({"content", "school_graph", "domain_glossary"} & after)


def test_purge_legacy_content_namespaces():
    """迁移辅助：清理历史库残留的内容 blob（幂等，手动触发）。"""
    from db.database import session_scope
    from db.models import AuthoritativeDoc
    from services import authoritative as A

    with session_scope() as s:
        # 人为插入一条历史 blob
        s.merge(AuthoritativeDoc(namespace="content", payload="{}", sha256="x"))
    first = A.purge_legacy_namespaces()
    assert "content" in first["deleted"]
    second = A.purge_legacy_namespaces()  # 幂等
    assert second["deleted"] == []
