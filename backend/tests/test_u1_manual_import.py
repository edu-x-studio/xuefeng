"""U1：一分一段人工转录工具链回归（模板导出 + 强校验导入，不 OCR）。"""

import csv

import pytest

from rank_sync import manual_import as MI


def _csv(tmp_path, rows):
    p = tmp_path / "t.csv"
    with open(p, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["subject", "score", "segment", "cumulative", "official_url"])
        for r in rows:
            w.writerow(r)
    return str(p)


def test_read_template(tmp_path):
    path = _csv(
        tmp_path,
        [
            ["综合", 600, 10, 10, "https://x"],
            ["综合", 599, 5, 15, "https://x"],
        ],
    )
    out = MI.read_template(path)
    assert out == {"综合": [[600, 10, 10], [599, 5, 15]]}


def test_read_template_rejects_bad_columns(tmp_path):
    p = tmp_path / "bad.csv"
    with open(p, "w", encoding="utf-8-sig", newline="") as f:
        f.write("a,b,c\n1,2,3\n")
    with pytest.raises(ValueError, match="缺列"):
        MI.read_template(p)


def test_build_doc_validation_and_input_mode(tmp_path):
    path = _csv(
        tmp_path,
        [
            ["综合", 600, 10, 10, "https://x"],
            ["综合", 599, 5, 15, "https://x"],
        ],
    )
    doc = MI.build_doc(
        "测试省", 2026, MI.read_template(path), source_url="https://x", note="人工转录"
    )
    assert doc["meta"]["input_mode"] == "manual_transcription"
    assert doc["meta"]["data_source"] == "official"
    assert doc["subjects"]["综合"]["rows"] == [[600, 10, 10], [599, 5, 15]]


def test_build_doc_rejects_accumulation_break(tmp_path):
    path = _csv(
        tmp_path,
        [
            ["综合", 600, 10, 10, "https://x"],
            ["综合", 599, 5, 99, "https://x"],  # 累计断裂
        ],
    )
    with pytest.raises(ValueError, match="累计断裂"):
        MI.build_doc("测试省", 2026, MI.read_template(path), source_url="https://x")


def test_import_template_dry_run(tmp_path):
    path = _csv(
        tmp_path,
        [
            ["综合", 600, 10, 10, "https://x"],
            ["综合", 599, 5, 15, "https://x"],
        ],
    )
    rep = MI.import_template("测试省", 2026, path, commit=False, source_url="https://x")
    assert rep["ok"] and rep.get("dry_run") and not rep["committed"]
    assert rep["validated_rows"] == 2


def test_import_template_rejects_bad_file(tmp_path):
    rep = MI.import_template("测试省", 2026, tmp_path / "missing.csv", source_url="https://x")
    assert not rep["ok"] and "不存在" in rep["error"]
