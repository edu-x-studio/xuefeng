"""共享测试夹具：保证测试套件在全新库上自封闭。

历史问题（2026-10-21 全新库复现）：school_lines 种子不在 init_db/sync_all 的
TARGETS 里，全新库要等到 test_school_line_seed（字母序靠后）才被写入 14019 行
estimated_real；此前全量测试「全绿」依赖共享库的历史存量，全新库上
alignment_evidence / api / official_table 家族会假红（gate_profile combos==0、
覆盖率 total==official 等）。

解决：会话开始时统一幂等预播种 estimated 种子（import_seed 本身幂等，
重复跑 inserted=0），任何库状态都成立。official 行仍须各用例显式落库/清理，
维持「默认库无官方行」的设计事实。
"""

import os

import pytest


def pytest_configure(config):
    """注册网络标记 + 为并行 worker 分配独立测试库（G4 测试隔离）。

    pytest-xdist 下每个 worker 是独立进程但继承主进程环境变量。这里按 ``workerid``
    覆盖成各自唯一的库路径，使 ``pytest -n auto`` 不再因共享 ``/tmp/xf_test.db``
    并发播种而互相冲突。单进程（无 xdist）沿用默认库名。

    必须在测试模块 import（触发 main.init_db）之前设置——pytest_configure 是
    最早的 hook，早于收集阶段，满足该约束。测试文件里的 ``setdefault`` 此时不会
    覆盖已设置的值。
    """
    config.addinivalue_line(
        "markers", "network: 需要真实外网访问的回归（默认跳过，避免网络波动影响单测）"
    )

    worker = getattr(config, "workerinput", {}).get("workerid")
    if worker:
        # 并行：强制每个 worker 独立库（覆盖继承来的主进程路径）
        if "XUEFENG_DATABASE_URL" not in os.environ:
            os.environ["XUEFENG_DB_PATH"] = f"/tmp/xf_test_{worker}.db"
    else:
        # 单进程：尊重外部显式配置，否则用默认库名
        os.environ.setdefault("XUEFENG_DB_PATH", "/tmp/xf_test.db")

    # G10：每次会话从空库开始。
    # 历史做法是"库文件永不清"，跨次运行累积状态（/tmp/xf_test.db 一度 45MB），
    # 结果依赖上一次跑过什么——conftest 文档里记录的"全新库假红"就是这么来的。
    # 只有显式设置 XUEFENG_KEEP_TEST_DB=1（调试用）才保留存量。
    if os.environ.get("XUEFENG_KEEP_TEST_DB") != "1" and "XUEFENG_DATABASE_URL" not in os.environ:
        path = os.environ["XUEFENG_DB_PATH"]
        for suffix in ("", "-wal", "-shm", "-journal"):
            target = path + suffix
            try:
                if os.path.exists(target):
                    os.remove(target)
            except OSError:
                pass


@pytest.fixture(scope="session", autouse=True)
def seed_school_lines_once():
    """预播种校线（estimated_real 14019 行，M15 修订后 14020-1），幂等。

    先 bootstrap 建表再 import_seed——import_seed 本身不建表，
    只跑单文件（如 test_rank_tables）时不能依赖套件里其它测试先行建表。

    G10：42 处 ``TestClient(main.app)`` 都不是 with 块，Starlette 不会执行 lifespan，
    所以这里必须显式调 ``main.bootstrap()``（与生产启动走同一条路径），
    否则「把初始化搬进 lifespan」会把整个测试套件打哑。
    """
    import main
    from services import school_lines as SL

    main.bootstrap()
    report = SL.import_seed(commit=True, include=["estimated"])
    assert "error" not in report, report
    yield
