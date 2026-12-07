"""省考试院「投档情况表」PDF/ZIP → 标准 official 行（P3 投档表官方化）。

数据权威性纪律
--------------
- **只解析官方原件**：广东考试院等 ``*.gov.cn`` 的投档情况表 PDF（含院校代码、
  院校名称、专业组代码、投档最低分、投档最低排位）。第三方转录一律不走这里。
- **水印清洗不臆造**：官方 PDF 正文叠了「广东省教育考试院」竖排水印，pdfplumber
  ``extract_tables`` 会把单个汉字（试/考/院/广/东/省/教/育）混进单元格前缀。
  清洗只做「去掉非数字前缀、取第一行有效值」，不改数字本身；清洗后仍非法的行
  **拒收并记原因**，绝不猜。
- **不冒充**：产出的行统一 ``data_source=official``，且必须带可点 ``source_url``
  （公告页），由 ``school_lines.import_official_table`` 的强校验把关。
- **军校诚实边界**：军校不在教育部普通高校名单，``match_university`` 匹配不上的
  行会被下游强校验拒收——这是正确行为，不为凑数把军校硬塞进普通院校池。

用法（通常由 scripts/import_province_batch.py 调用）::

    doc = parse_zip(raw_zip, province="广东", year=2024,
                    source_url="https://eea.gd.gov.cn/ptgk/content/post_4458330.html")
    # doc = {"历史类": [...rows...], "物理类": [...]}
    # 每个 subject 再交给 school_lines.import_official_table(JSON bytes, defaults)
"""

from __future__ import annotations

import io
import json
import re
import zipfile
from typing import Any

# 投档表列头别名（官方 PDF 表头）——与 school_lines.HEADER_ALIASES 对齐
_COL_SCORE = ("投档最低分", "最低分", "投档分", "投档最低成绩", "出档分")
_COL_RANK = ("投档最低排位", "最低排位", "最低位次", "投档位次", "排位")
_COL_GROUP = ("专业组代码", "院校专业组代码", "专业组", "组别", "专业组号")
_COL_NAME = ("院校名称", "学校名称", "院校", "学校")
_COL_CODE = ("院校代码", "学校代码")

# pdfplumber 水印字符（单个汉字出现在数字/校名前缀）
_WATERMARK = re.compile(r"^[广东省教育考试院试]{1,3}\s*[\r\n]+\s*")
_DIGITS = re.compile(r"-?\d[\d,]*")


def _clean_cell(value: Any) -> str:
    """把 pdfplumber 的单元格清洗成纯文本：去水印前缀、压空白。"""
    if value is None:
        return ""
    s = str(value).replace("\u3000", " ")
    # 水印常以「广\n3312」「试\n北京科技大学」形式出现：取最后一个非空行
    lines = [ln.strip() for ln in s.splitlines() if ln.strip()]
    return lines[-1] if lines else ""


def _int_of(value: Any) -> int | None:
    """从可能被水印污染的单元格里取整数（只认首段数字，取不到返回 None）。"""
    s = _clean_cell(value)
    m = _DIGITS.search(s)
    if not m:
        return None
    try:
        return int(m.group(0).replace(",", ""))
    except ValueError:
        return None


def _zip_name(info: zipfile.ZipInfo) -> str:
    """还原 ZIP 内文件名：部分考试院用 GBK 打包却没置 UTF-8 标志位，
    Python 按 cp437 解码成乱码（如 ``╣π╢½╩í``）。尝试 cp437→gbk 回转。"""
    name = info.filename
    if info.flag_bits & 0x800:  # 已标 UTF-8，直接用
        return name
    try:
        return name.encode("cp437").decode("gbk")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return name


def _subject_from_filename(name: str) -> str | None:
    """从官方 PDF 文件名判定科类：普通类（历史）/（物理）等。"""
    if "普通类" not in name and "艺术" not in name and "体育" not in name:
        return None
    if (
        "艺术" in name
        or "体育" in name
        or "书法" in name
        or "音乐" in name
        or "舞蹈" in name
        or "美术" in name
        or "播音" in name
        or "表(导)" in name
    ):
        return None  # 艺体类不走普通批院校池
    if "历史" in name or "文史" in name:
        return "历史类"
    if "物理" in name or "理工" in name:
        return "物理类"
    if "综合" in name or "不分文理" in name:
        return "综合"
    return None


def _header_index(header: list) -> dict[str, int]:
    """把官方表头映射到 name/score/rank/group 的列下标。"""
    cells = [_clean_cell(c) for c in header]
    idx: dict[str, int] = {}
    for i, cell in enumerate(cells):
        if any(_clean_cell(a) == cell for a in _COL_NAME) and "name" not in idx:
            idx["name"] = i
        if any(_clean_cell(a) == cell for a in _COL_SCORE) and "score" not in idx:
            idx["score"] = i
        if any(_clean_cell(a) == cell for a in _COL_RANK) and "rank" not in idx:
            idx["rank"] = i
        if any(_clean_cell(a) == cell for a in _COL_GROUP) and "group" not in idx:
            idx["group"] = i
    return idx


def parse_pdf(
    blob: bytes,
    *,
    subject: str,
    year: int,
    province: str,
    batch: str = "本科批",
    source_url: str = "",
    source_org: str = "",
) -> dict:
    """解析单份官方投档表 PDF。返回 ``{ok, rows, rejected, stats}``。

    ``rows`` 为可直接喂给 ``school_lines.import_official_table`` 的 JSON rows
    （已带 subject/year/province/batch/source_url/source_org，data_source 由下游定）。
    """
    import pdfplumber

    if not source_url.startswith(("http://", "https://")):
        return {"ok": False, "error": "缺官方来源链接 source_url"}
    idx: dict[str, int] = {}
    raw_rows: list[list] = []
    with pdfplumber.open(io.BytesIO(blob)) as pdf:
        for page in pdf.pages:
            for table in page.extract_tables() or []:
                for r in table:
                    if not idx:
                        idx = _header_index(r)
                        continue
                    raw_rows.append(r)

    need = ("name", "score", "rank")
    if any(k not in idx for k in need):
        return {"ok": False, "error": f"表头缺列：{idx}，需要 name/score/rank"}

    rows: list[dict] = []
    rejected: list[dict] = []
    for i, r in enumerate(raw_rows):

        def cell(key: str, _r: list = r) -> Any:
            j = idx.get(key)
            return _r[j] if j is not None and j < len(_r) else None

        name = _clean_cell(cell("name"))
        score = _int_of(cell("score"))
        rank = _int_of(cell("rank"))
        group = _clean_cell(cell("group"))
        reasons = []
        if not name or len(name) < 2:
            reasons.append("院校名为空")
        if score is None or not (200 < score <= 750):
            reasons.append(f"最低分非法：{score}")
        if rank is None or rank <= 0 or rank > 2_000_000:
            reasons.append(f"最低排位非法：{rank}")
        if reasons:
            rejected.append({"index": i, "name": name, "reasons": reasons})
            continue
        rows.append(
            {
                "university": name,
                "min_score": score,
                "min_rank": rank,
                "group_code": group or "官方投档",
                "subject": subject,
                "year": year,
                "province": province,
                "batch": batch,
                "source_url": source_url,
                "source_org": source_org,
            }
        )

    return {
        "ok": bool(rows),
        "rows": rows,
        "rejected": rejected,
        "stats": {"parsed": len(raw_rows), "accepted": len(rows), "rejected": len(rejected)},
    }


def parse_zip(
    raw: bytes,
    *,
    year: int,
    province: str,
    source_url: str = "",
    source_org: str = "",
    batch: str = "本科批",
    subjects: list[str] | None = None,
) -> dict:
    """解析官方 ZIP 包（内含多份 PDF），按科类归组。

    返回 ``{"ok, by_subject: {科类: {ok,rows,rejected,stats}}, stats}``。
    """
    if not zipfile.is_zipfile(io.BytesIO(raw)):
        return {"ok": False, "error": "不是 ZIP 包"}
    by_subject: dict[str, dict] = {}
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        for info in zf.infolist():
            filename = _zip_name(info)
            if info.is_dir() or not filename.lower().endswith(".pdf"):
                continue
            subj = _subject_from_filename(filename)
            if not subj:
                continue
            if subjects and subj not in subjects:
                continue
            result = parse_pdf(
                zf.read(info),
                subject=subj,
                year=year,
                province=province,
                batch=batch,
                source_url=source_url,
                source_org=source_org,
            )
            result["file"] = filename
            by_subject.setdefault(subj, result)
    return {
        "ok": any(v.get("ok") for v in by_subject.values()),
        "by_subject": by_subject,
        "stats": {s: v.get("stats", {}) for s, v in by_subject.items()},
    }


def to_import_json(
    rows: list[dict],
    *,
    province: str,
    year: int,
    subject: str,
    batch: str,
    source_url: str,
    source_org: str = "",
) -> bytes:
    """把 rows 打包成 import_official_table 可吃的 JSON bytes。"""
    doc = {
        "meta": {
            "province": province,
            "year": year,
            "subject": subject,
            "batch": batch,
            "source_url": source_url,
            "source_org": source_org,
        },
        "rows": rows,
    }
    return json.dumps(doc, ensure_ascii=False).encode("utf-8")
