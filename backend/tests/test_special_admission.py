"""G3a 地基：特殊招生模型契约测试（回归守护）。

核心纪律：
- 7 类特殊招生都有配置，非普通池类型带资格提示；
- 军校/警校/公费师范等不进普通冲稳保池；
- major_groups 的排除集合由配置生成，与旧硬编码等价；
- 中外合作保留普通池但带学费提示。
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from services import special_admission as SA
from services import unified_universities as U


def test_all_types_configured():
    c = SA.coverage()
    assert c["ok"] is True
    assert c["total"] == 7
    for name in (
        "军校",
        "警校/公安类",
        "公费师范生",
        "定向士官",
        "艺术类",
        "体育类",
        "中外合作办学",
    ):
        assert SA.get(name), name


def test_military_not_in_general_pool():
    for name in ("军校", "警校/公安类", "公费师范生", "定向士官"):
        assert SA.in_general_pool(name) is False
        assert SA.batch_of(name) == "提前批" or "提前" in SA.batch_of(name)


def test_joint_program_kept_in_general_pool():
    assert SA.in_general_pool("中外合作办学") is True
    assert "学费" in SA.qualification_for("中外合作办学")


def test_qualification_note_present():
    assert "政治审查" in SA.qualification_for("军校")
    assert "位次仅供参考" in SA.qualification_for("军校")
    for name in SA.non_general_names():
        assert SA.qualification_for(name), f"{name} 缺资格提示"


def test_major_groups_non_general_from_config():
    from services import major_groups as MG

    # 配置生成的排除集合至少覆盖原硬编码的四类
    for name in ("军校", "警校/公安类", "公费师范生", "定向士官"):
        assert name in MG._NON_GENERAL


def test_military_identity_consistent():
    mil = U.military()
    assert len(mil) >= 10  # U2：军校地基扩编 3 → 14 所
    assert all(u["is_military"] and not u["in_national_list"] for u in mil)
    assert any(u["is_985"] for u in mil)  # 国防科大是 985
