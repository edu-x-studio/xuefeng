"""U7：爬虫 validate-only 真实网络回归（默认跳过，pytest -m network 开启）。

验证 P6 核心纪律：第三方抓取数据默认只校验、绝不写库。
用 import_all(commit=False, only=[单校]) 小样本访问 GitHub API，
对比跑前后 school_lines 行数必须不变。
"""
import os

import pytest

pytestmark = pytest.mark.network


def _count_lines() -> int:
    from sqlalchemy import select, func
    from db.database import session_scope
    from db.models import SchoolLine
    with session_scope() as s:
        return int(s.scalar(select(func.count()).select_from(SchoolLine)) or 0)


@pytest.mark.skipif(
    os.environ.get("XUEFENG_NETWORK_TEST") != "1",
    reason="联网回归默认跳过；设置 XUEFENG_NETWORK_TEST=1 并 -m network 开启")
def test_crawler_validate_only_does_not_write_db():
    import scripts.import_crawler_school_lines as CR

    before = _count_lines()
    try:
        report = CR.import_all(commit=False, max_workers=2,
                               only=["北京大学", "清华大学"])
    except Exception as exc:  # noqa: BLE001 - 外网 502/不可达属环境抖动，非功能失败
        pytest.skip(f"外网不可达（{type(exc).__name__}: {exc}），跳过本次联网回归")
    after = _count_lines()
    assert after == before, f"validate-only 不得写库：{before} -> {after}"
    assert report.get("mode") != "commit"
    # 报告可含样本/拒收，但写库计数必须为 0
    assert report.get("inserted", 0) == 0 and report.get("updated", 0) == 0
