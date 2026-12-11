"""ORM 模型：院校、录取基线、精英院校、内容、运营数据。"""

import hashlib
from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Index, Integer, String, Text, UniqueConstraint, event
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


def _now() -> datetime:
    return datetime.now(UTC)


class Province(Base):
    """行政区划权威表：31 省，sort 即前端下拉顺序。

    S13 原本只在 options.py 里放代码常量，管理端 UI 又手抄了多份副本，
    导致八连问/批量导入/数据字典各自一套。此表是运行期唯一真源，
    options.provinces() 从库读；种子初值仍来自 options.PROVINCES（建库时）。
    """

    __tablename__ = "provinces"

    name: Mapped[str] = mapped_column(String(32), primary_key=True)
    sort: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)


class University(Base):
    """全国普通高等学校（教育部官方名单，2868 所）。"""

    __tablename__ = "universities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    province: Mapped[str] = mapped_column(String(32), index=True, default="")
    city: Mapped[str] = mapped_column(String(64), default="")
    level: Mapped[str] = mapped_column(String(16), index=True, default="")  # 本科 / 专科
    nature: Mapped[str] = mapped_column(String(32), default="")  # 公办/民办/中外合作
    supervisor: Mapped[str] = mapped_column(String(128), default="")  # 主管部门
    code: Mapped[str] = mapped_column(String(32), default="")  # 标识码
    category: Mapped[str] = mapped_column(String(32), index=True, default="")  # 门类（部分院校）
    is_985: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    is_211: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    is_dfc: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    website: Mapped[str] = mapped_column(String(255), default="")
    source: Mapped[str] = mapped_column(String(64), default="moe")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )

    __table_args__ = (Index("ix_uni_province_level", "province", "level"),)


class SchoolLine(Base):
    """院校投档线（逐校真实数据，D1 导入）。

    与 ``AdmissionBaseline`` 的区别：基线是「省×科类×批次」的门槛，
    本表是「省×科类×院校（×专业组）」的逐校最低分/最低位次。
    ``university`` 存匹配到教育部 2868 所名单后的规范校名，``university_input``
    保留原始写法，便于回溯导入质量。
    """

    __tablename__ = "school_lines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    year: Mapped[int] = mapped_column(Integer, index=True, default=0)
    province: Mapped[str] = mapped_column(String(32), index=True, default="")
    subject: Mapped[str] = mapped_column(String(16), index=True, default="")
    batch: Mapped[str] = mapped_column(String(32), default="")
    university: Mapped[str] = mapped_column(String(128), index=True, default="")
    university_code: Mapped[str] = mapped_column(
        String(32), index=True, default=""
    )  # G1 统一院校主键（教育部标识码/MIL_*）
    university_input: Mapped[str] = mapped_column(String(128), default="")
    group_code: Mapped[str] = mapped_column(String(32), default="")  # 院校专业组/专业代码
    min_score: Mapped[int] = mapped_column(Integer, default=0)
    min_rank: Mapped[int] = mapped_column(Integer, default=0)
    data_source: Mapped[str] = mapped_column(String(32), default="official")
    match_method: Mapped[str] = mapped_column(
        String(16), default="exact"
    )  # exact/normalized/contains/fuzzy
    source_url: Mapped[str] = mapped_column(String(512), default="")
    note: Mapped[str] = mapped_column(Text, default="")
    operator: Mapped[str] = mapped_column(String(64), default="system")
    # 时效四件套（B0）：观测日只有官方原件能给出，未知即 NULL，不臆造
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    ingested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=_now)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )

    __table_args__ = (
        UniqueConstraint(
            "year", "province", "subject", "university", "group_code", name="uq_school_line_key"
        ),
        Index("ix_school_line_scope", "year", "province", "subject", "min_rank"),
    )


class EliteUniversity(Base):
    """985/211 权威清单（112 所，含军校与拆分校区）。"""

    __tablename__ = "elite_universities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    short: Mapped[str] = mapped_column(String(32), default="")
    province: Mapped[str] = mapped_column(String(32), index=True, default="")
    city: Mapped[str] = mapped_column(String(64), default="")
    category: Mapped[str] = mapped_column(String(32), default="")
    supervisor: Mapped[str] = mapped_column(String(128), default="")
    is_985: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    is_211: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    is_dfc: Mapped[bool] = mapped_column(Boolean, default=False)


class AdmissionBaseline(Base):
    """录取门槛基线：每 (年份, 省, 科类, 批次) 一行，官方值覆盖估算值。

    年份进入主键约束后，多年数据可并存（2024/2025/2026…），
    对外服务只读取「当前生效年份」（settings.data_active_year）。
    """

    __tablename__ = "admission_baselines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    year: Mapped[int] = mapped_column(Integer, default=0, index=True)  # 所属数据版本年份
    source_year: Mapped[int] = mapped_column(
        Integer, default=0
    )  # 数值实际出处年份（官方线常滞后一年）
    province: Mapped[str] = mapped_column(String(32), index=True)
    subject: Mapped[str] = mapped_column(String(16), index=True)
    tier: Mapped[str] = mapped_column(String(16))
    min_score: Mapped[int] = mapped_column(Integer, default=0)
    min_rank: Mapped[int] = mapped_column(Integer, default=0)
    data_source: Mapped[str] = mapped_column(
        String(32), default="estimated"
    )  # official / estimated
    line: Mapped[str] = mapped_column(String(64), default="")  # 官方线名称
    school: Mapped[str] = mapped_column(String(128), default="")  # 入门院校（学校层级）
    carried: Mapped[bool] = mapped_column(Boolean, default=False)  # 沿用上一年（待官方更新）
    source_url: Mapped[str] = mapped_column(String(512), default="")
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    ingested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )

    __table_args__ = (
        UniqueConstraint(
            "year", "province", "subject", "tier", name="uq_baseline_year_province_subject_tier"
        ),
        Index("ix_baseline_year_province_subject", "year", "province", "subject"),
    )


class DataVersion(Base):
    """数据版本：一个 (数据集, 年份) 一条，支持草稿→校验→发布→归档的完整生命周期。"""

    __tablename__ = "data_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset: Mapped[str] = mapped_column(
        String(32), index=True
    )  # admission / universities / content
    year: Mapped[int] = mapped_column(Integer, index=True)
    status: Mapped[str] = mapped_column(
        String(16), default="draft"
    )  # draft/validated/published/archived
    revision: Mapped[int] = mapped_column(Integer, default=1)  # 每次补丁 +1
    parent_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    row_count: Mapped[int] = mapped_column(Integer, default=0)
    official_rows: Mapped[int] = mapped_column(Integer, default=0)
    carried_rows: Mapped[int] = mapped_column(Integer, default=0)
    coverage: Mapped[str] = mapped_column(Text, default="[]")  # JSON：已覆盖省份
    checksum: Mapped[str] = mapped_column(String(64), default="")  # 内容指纹，用于判断是否有改动
    check_result: Mapped[str] = mapped_column(Text, default="{}")  # JSON：最近一次校验结果
    note: Mapped[str] = mapped_column(Text, default="")
    operator: Mapped[str] = mapped_column(String(64), default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (UniqueConstraint("dataset", "year", name="uq_version_dataset_year"),)


class DataChange(Base):
    """数据变更审计：任何写入/发布/回滚都留痕，支持按条回滚。"""

    __tablename__ = "data_changes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset: Mapped[str] = mapped_column(String(32), index=True)
    year: Mapped[int] = mapped_column(Integer, index=True)
    action: Mapped[str] = mapped_column(
        String(16), index=True
    )  # clone/patch/create/publish/rollback/import
    entity: Mapped[str] = mapped_column(String(128), default="")  # 基线主键描述："河南/物理类/一本"
    field: Mapped[str] = mapped_column(String(32), default="")  # min_score/min_rank/data_source/…
    old_value: Mapped[str] = mapped_column(Text, default="")
    new_value: Mapped[str] = mapped_column(Text, default="")
    reason: Mapped[str] = mapped_column(Text, default="")
    operator: Mapped[str] = mapped_column(String(64), default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)


class Major(Base):
    """专业图谱（观点 + 偏见校正 + 核验入口）。"""

    __tablename__ = "majors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    cat: Mapped[str] = mapped_column(String(32), index=True, default="")
    view: Mapped[str] = mapped_column(String(16), default="recommend")  # recommend/caution/avoid
    reason: Mapped[str] = mapped_column(Text, default="")
    bias: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[str] = mapped_column(Text, default="[]")  # JSON 数组
    verify: Mapped[str] = mapped_column(Text, default="")
    # G3b 专业口径：教育部官方代码映射（来自 major_catalog.json，读库优先）
    code: Mapped[str] = mapped_column(String(16), default="", index=True)  # 主代码
    codes: Mapped[str] = mapped_column(Text, default="[]")  # 全部官方代码 JSON
    mapping_type: Mapped[str] = mapped_column(
        String(16), default="unmapped"
    )  # standard/category/...
    needs_verification: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    # 内容治理字段（原 content.json::MAJORS 的差异化资产，落库后可逐条核验/复核）
    source_year: Mapped[int] = mapped_column(Integer, default=0)
    source_note: Mapped[str] = mapped_column(Text, default="")
    view_source: Mapped[str] = mapped_column(String(255), default="")
    evidence_grade: Mapped[str] = mapped_column(String(8), default="")
    source_url: Mapped[str] = mapped_column(String(255), default="")
    reviewed_at: Mapped[str] = mapped_column(String(32), default="")
    expires_at: Mapped[str] = mapped_column(String(32), default="")
    # B4：来源档位（专业目录来自教育部官方 → official；扩量观点条目 → estimated）
    data_source: Mapped[str] = mapped_column(String(32), default="")
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    ingested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )


class EmploymentPath(Base):
    """专业→职业族→岗位映射（S2 派生数据，按 major 关联 majors 表，不复制主数据）。"""

    __tablename__ = "employment_paths"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    major: Mapped[str] = mapped_column(String(64), index=True)
    family: Mapped[str] = mapped_column(String(64), index=True)
    jobs: Mapped[str] = mapped_column(Text, default="[]")  # JSON 数组
    evidence: Mapped[str] = mapped_column(String(255), default="")
    source_year: Mapped[int] = mapped_column(Integer, default=0)
    data_source: Mapped[str] = mapped_column(String(32), default="estimated")
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    ingested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )
    __table_args__ = (UniqueConstraint("major", "family", name="uq_employment_path"),)


class EmploymentReport(Base):
    """高校官方《就业质量报告》逐条转录（P5，事实层）。

    与 EmploymentPath（通用职业分类推导，派生层）并存，服务层合并输出时本表优先。
    每条带 source_url（高校官网报告页）+ source_org，data_source=official。
    唯一键 (university, major, family) —— 同一专业可有多所高校的官方报告佐证。
    """

    __tablename__ = "employment_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    university: Mapped[str] = mapped_column(String(128), index=True)
    major: Mapped[str] = mapped_column(String(64), index=True)
    family: Mapped[str] = mapped_column(String(64), index=True)
    jobs: Mapped[str] = mapped_column(Text, default="[]")  # JSON 数组
    evidence: Mapped[str] = mapped_column(Text, default="")  # 报告原文摘录（不截断）
    metric: Mapped[str] = mapped_column(String(32), default="")  # 行业流向/职业流向/全校去向分布
    report_title: Mapped[str] = mapped_column(String(255), default="")
    source_url: Mapped[str] = mapped_column(String(512), default="")
    source_org: Mapped[str] = mapped_column(String(128), default="")
    report_year: Mapped[int] = mapped_column(Integer, default=0)
    sha256: Mapped[str] = mapped_column(String(64), default="")  # U6：官网原件留档校验和
    archive_path: Mapped[str] = mapped_column(String(512), default="")  # U6：留档相对路径
    data_source: Mapped[str] = mapped_column(String(32), default="official")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )
    __table_args__ = (
        UniqueConstraint("university", "major", "family", name="uq_employment_report"),
    )


class CivilServiceStat(Base):
    """公考统计：按 考试×年份×scope×key 的招录概览（官方职位表聚合，S3）。"""

    __tablename__ = "civil_service_stats"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    exam: Mapped[str] = mapped_column(String(16), index=True)  # 国考 / 省考
    year: Mapped[int] = mapped_column(Integer, index=True)
    scope: Mapped[str] = mapped_column(String(16), default="major")  # summary / major / position
    key: Mapped[str] = mapped_column(String(64), index=True)  # 专业大类/"ALL"/职位标识
    positions: Mapped[int] = mapped_column(Integer, default=0)
    recruits: Mapped[int] = mapped_column(Integer, default=0)
    applicants: Mapped[int] = mapped_column(Integer, default=0)
    ratio: Mapped[int] = mapped_column(Integer, default=0)  # 报录比（倍）
    ease: Mapped[str] = mapped_column(String(16), default="")
    # 标签宽度必须装得下实际取值（"third_party_transcribed" 23 字符）。
    # SQLite 不校验 VARCHAR 长度，PG/MySQL 校验：写窄了只有切库时才炸，
    # 而那时是整批播种回滚 + 空库（见 tests/test_dialect_portability.py）。
    data_source: Mapped[str] = mapped_column(String(32), default="official")
    source_year: Mapped[int] = mapped_column(Integer, default=0)
    source_url: Mapped[str] = mapped_column(String(512), default="")
    note: Mapped[str] = mapped_column(Text, default="")
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    ingested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )
    __table_args__ = (UniqueConstraint("exam", "year", "scope", "key", name="uq_cs_stat"),)


class Resource(Base):
    """开源资源中心条目。"""

    __tablename__ = "resources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    cat: Mapped[str] = mapped_column(String(16), index=True, default="")
    lic: Mapped[str] = mapped_column(String(32), default="")
    meta: Mapped[str] = mapped_column(String(64), default="")
    desc: Mapped[str] = mapped_column(Text, default="")
    links: Mapped[str] = mapped_column(Text, default="[]")  # JSON 数组
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )


class QueryEvent(Base):
    """匿名查询事件（仅记录省份/科类/位次区间，用于看板统计，不含身份信息）。"""

    __tablename__ = "query_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(16), index=True)  # verify / search
    province: Mapped[str] = mapped_column(String(32), index=True, default="")
    subject: Mapped[str] = mapped_column(String(16), default="")
    user_rank: Mapped[int] = mapped_column(Integer, default=0)
    major_name: Mapped[str] = mapped_column(String(64), default="")
    alignment: Mapped[str] = mapped_column(String(16), default="")
    best_tier: Mapped[str] = mapped_column(String(16), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)


class SyncJob(Base):
    """数据同步任务记录（管理端可见）。"""

    __tablename__ = "sync_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(32), index=True)
    status: Mapped[str] = mapped_column(String(16), default="running")  # running/success/failed
    total: Mapped[int] = mapped_column(Integer, default=0)
    inserted: Mapped[int] = mapped_column(Integer, default=0)
    updated: Mapped[int] = mapped_column(Integer, default=0)
    skipped: Mapped[int] = mapped_column(Integer, default=0)
    message: Mapped[str] = mapped_column(Text, default="")
    operator: Mapped[str] = mapped_column(String(64), default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AdminUser(Base):
    """管理端账号（PBKDF2 加盐哈希 + 登录失败锁定 + 密码变更时间）。"""

    __tablename__ = "admin_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    salt: Mapped[str] = mapped_column(String(64))
    role: Mapped[str] = mapped_column(String(16), default="admin")
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)  # G11-B2：停用即时失效
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0)  # 连续失败次数
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    password_changed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LoginAttempt(Base):
    """登录审计：成功/失败都留痕，用于限流判定与安全回溯（不含密码）。"""

    __tablename__ = "login_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), index=True, default="")
    ip: Mapped[str] = mapped_column(String(64), index=True, default="")
    success: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    reason: Mapped[str] = mapped_column(
        String(32), default=""
    )  # bad_credentials/locked/ok/password_changed
    user_agent: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)


class Setting(Base):
    """键值配置（数据签名、鉴权密钥、内容元信息等）。"""

    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )


def artifact_dedupe_key(attachment_url: str, file_name: str) -> str:
    """源文件存证的幂等键：``sha256(附件直链 + 文件名)`` 的十六进制。

    为什么不直接拿 ``(attachment_url, file_name)`` 做唯一键：utf8mb4 下
    512+255 字符 ≈ 3068 字节，加上 year/province/category 就是 3332 字节，
    超过 InnoDB 的 3072 字节上限，MySQL 建表直接 1071（SQLite 与 PG 都不报，
    所以只会在「切到 MySQL」那一刻整批失败）。换成定长哈希列后，键长与业务
    字段宽度解耦，语义仍然是「同一附件 + 同一文件名 = 同一行」。
    """

    raw = f"{attachment_url or ''}\x1f{file_name or ''}".encode()
    return hashlib.sha256(raw).hexdigest()


class SourceArtifact(Base):
    """源文件存证 + 人工处理队列（数据权威性兑现期·缺口兜底）。

    背景：一分一段/投档表在部分省份只以**图片型 PDF / PNG / JPG 扫描件**发布，
    按既定纪律不 OCR、不臆造。过去只是 ``KNOWN_GAPS`` 写一句话就跳过——源文件
    抓到也丢弃，人工既拿不到文件、也找不到考试院入口。本表把「缺口」变成可执行的
    待办：登记可点击的考试院链接、把能抓到的原始文件落盘存档、供人工下载处理并
    回写状态。

    纪律：
    - 本表只存**元数据 + 相对路径**；文件本体落盘到 ``data/source_archive/``，
      与 ``official/archive`` 同策略（二进制不入库，避免 SQLite 膨胀）；
    - 官方原文件绝不因「存证」而被当成已解析数据——它不进 rank_segments /
      school_lines，不提升可信度等级；
    - 每行都带可点开的 ``source_url`` 或 ``attachment_url``，人工可直接打开操作。
    """

    __tablename__ = "source_artifacts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    year: Mapped[int] = mapped_column(Integer, index=True)
    province: Mapped[str] = mapped_column(String(32), index=True)
    category: Mapped[str] = mapped_column(String(32), default="rank_table", index=True)
    # 可点击链接：公告页/原表页 + 附件直链（至少有一个，人工才能进去操作）
    source_url: Mapped[str] = mapped_column(String(512), default="")
    attachment_url: Mapped[str] = mapped_column(String(512), default="")
    # 落盘文件（抓到才有；只有链接时为空）
    file_name: Mapped[str] = mapped_column(String(255), default="")
    # 幂等键：sha256(attachment_url + file_name)，由 before_insert/before_update 自动维护。
    # 唯一键用它而不是那两个宽列，避免 MySQL 的 3072 字节键长上限（见 artifact_dedupe_key）。
    dedupe_key: Mapped[str] = mapped_column(String(64), default="")
    rel_path: Mapped[str] = mapped_column(String(512), default="")
    file_type: Mapped[str] = mapped_column(String(16), default="")
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    sha256: Mapped[str] = mapped_column(String(64), default="")
    # 处理状态：pending_manual 待人工 / in_review 处理中 / resolved 已完成 / discarded 已弃用
    status: Mapped[str] = mapped_column(String(16), default="pending_manual", index=True)
    reason: Mapped[str] = mapped_column(String(32), default="image_only_no_ocr")
    reason_detail: Mapped[str] = mapped_column(Text, default="")
    note: Mapped[str] = mapped_column(Text, default="")
    operator: Mapped[str] = mapped_column(String(64), default="system")
    fetched_at: Mapped[str] = mapped_column(String(32), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )

    __table_args__ = (
        UniqueConstraint(
            "year", "province", "category", "dedupe_key", name="uq_source_artifact_key"
        ),
        Index("ix_source_artifact_scope", "year", "province", "status"),
    )


@event.listens_for(SourceArtifact, "before_insert")
@event.listens_for(SourceArtifact, "before_update")
def _sync_artifact_dedupe_key(_mapper, _conn, target: SourceArtifact) -> None:
    """写库前重算幂等键：更新路径也会改 file_name / attachment_url，不能只在插入时算。"""
    target.dedupe_key = artifact_dedupe_key(target.attachment_url, target.file_name)


class RankSegment(Base):
    """一分一段表（省考试院官方「成绩分段统计表」转录）。

    口径：``score`` 降序排列；``cum_*`` 为该分数的累计人数（即该省该科类
    此分数对应的最低位次）。``seg_ben``/``cum_ben`` 为本科档（含本科层次加分），
    ``seg_zhuan``/``cum_zhuan`` 为专科档（含专科层次加分）——两档位次可能不同，
    绝不能混用。数据必须带可点开的 ``source_url``（省考试院通知页）。
    """

    __tablename__ = "rank_segments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    year: Mapped[int] = mapped_column(Integer, index=True)
    province: Mapped[str] = mapped_column(String(32), index=True)
    subject: Mapped[str] = mapped_column(String(16), index=True)  # 物理类 / 历史类
    score: Mapped[int] = mapped_column(Integer, index=True)
    seg_ben: Mapped[int] = mapped_column(Integer, default=0)  # 本科档本段人数
    cum_ben: Mapped[int] = mapped_column(Integer, default=0)  # 本科档累计人数
    seg_zhuan: Mapped[int] = mapped_column(Integer, default=0)  # 专科档本段人数
    cum_zhuan: Mapped[int] = mapped_column(Integer, default=0)  # 专科档累计人数
    data_source: Mapped[str] = mapped_column(String(32), default="official")
    source_url: Mapped[str] = mapped_column(String(512), default="")
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    ingested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )

    __table_args__ = (
        UniqueConstraint("year", "province", "subject", "score", name="uq_rank_segment"),
        Index("ix_rank_seg_query", "year", "province", "subject", "score"),
    )


class UniversityIdentity(Base):
    """G1 院校统一身份主数据（unified_universities.json 的完整落库镜像）。

    与 University（教育部名单基础 16 字段）互补：本表承接原"仅存 JSON"的 26 字段，
    含军校/公安/官网核心字段。JSON 仍是权威真源，DB 为可审计副本；服务层读库优先、
    缺库回退 JSON，保证离线可用。code 为主键（教育部标识码 / MIL_* 虚拟码）。
    """

    __tablename__ = "university_identities"

    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(128), index=True)
    short: Mapped[str] = mapped_column(String(64), default="")
    province: Mapped[str] = mapped_column(String(32), index=True, default="")
    city: Mapped[str] = mapped_column(String(64), default="")
    level: Mapped[str] = mapped_column(String(16), default="")
    nature: Mapped[str] = mapped_column(String(32), default="")
    category: Mapped[str] = mapped_column(String(32), default="")
    belong: Mapped[str] = mapped_column(String(128), default="")
    in_national_list: Mapped[bool] = mapped_column(Boolean, default=True)
    in_elite_list: Mapped[bool] = mapped_column(Boolean, default=False)
    is_985: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    is_211: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    is_dfc: Mapped[bool] = mapped_column(Boolean, default=False)
    is_military: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    identity_type: Mapped[str] = mapped_column(String(32), default="", index=True)
    in_general_pool: Mapped[bool] = mapped_column(Boolean, default=True)
    supervisor_category: Mapped[str] = mapped_column(String(32), default="", index=True)
    is_police: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    police_type: Mapped[str] = mapped_column(String(16), default="", index=True)
    aliases: Mapped[str] = mapped_column(Text, default="[]")  # JSON 数组
    links: Mapped[str] = mapped_column(Text, default="[]")  # JSON 数组
    website: Mapped[str] = mapped_column(String(255), default="")
    website_source: Mapped[str] = mapped_column(String(255), default="")
    website_sha256: Mapped[str] = mapped_column(String(64), default="")
    website_verified_at: Mapped[str] = mapped_column(String(32), default="")
    source_url: Mapped[str] = mapped_column(String(512), default="")
    # B1：来源档位与口径年（教育部名单 static_official_moe；军校/公安为官方名录转录）
    data_source: Mapped[str] = mapped_column(String(32), default="")
    source_year: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )


class MilitarySource(Base):
    """军校三源（roster/policy/bulletin）真源实例落库镜像。"""

    __tablename__ = "military_sources"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    role: Mapped[str] = mapped_column(String(16), default="", index=True)
    org: Mapped[str] = mapped_column(String(128), default="")
    url: Mapped[str] = mapped_column(String(512), default="")
    source_tier: Mapped[str] = mapped_column(
        String(32), default=""
    )  # "official_transcribed" 20 字符
    artifact_sha256: Mapped[str] = mapped_column(String(64), default="")
    observed_date: Mapped[str] = mapped_column(String(32), default="")
    status: Mapped[str] = mapped_column(String(16), default="active")
    note: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )


class MilitaryClaim(Base):
    """军校逐校字段级证据（claims + resolution + links）落库镜像。"""

    __tablename__ = "military_claims"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), index=True)
    field: Mapped[str] = mapped_column(String(32), index=True)
    value: Mapped[str] = mapped_column(String(255), default="")
    source_id: Mapped[str] = mapped_column(String(32), default="", index=True)
    tier: Mapped[str] = mapped_column(String(16), default="")
    resolution: Mapped[str] = mapped_column(Text, default="")  # 裁决说明
    links: Mapped[str] = mapped_column(Text, default="[]")  # JSON 数组
    evidence_complete: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )
    __table_args__ = (UniqueConstraint("code", "field", name="uq_military_claim"),)


class MilitaryScore(Base):
    """军校录取分（生长军官学员）逐条落库，来源 URL 必填（无源不入库）。"""

    __tablename__ = "military_scores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), index=True)
    name: Mapped[str] = mapped_column(String(128), default="")
    province: Mapped[str] = mapped_column(String(32), index=True)
    year: Mapped[int] = mapped_column(Integer, index=True)
    candidate_type: Mapped[str] = mapped_column(String(32), default="生长军官学员")
    subject_combo: Mapped[str] = mapped_column(String(64), default="")
    max_score: Mapped[int] = mapped_column(Integer, default=0)
    avg_score: Mapped[int] = mapped_column(Integer, default=0)
    min_score: Mapped[int] = mapped_column(Integer, default=0)
    control_line: Mapped[int] = mapped_column(Integer, default=0)
    source_url: Mapped[str] = mapped_column(String(512), default="")
    artifact_sha256: Mapped[str] = mapped_column(String(64), default="")
    note: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )
    __table_args__ = (
        UniqueConstraint("code", "province", "year", "subject_combo", name="uq_military_score"),
    )


class FoundationKv(Base):
    """地基口径真源的通用 KV 落库（考试院/特殊招生/批次/志愿数/省控线/官网采集）。

    这些口径结构各异但体量小，按 (category, key) 存 JSON payload，
    避免为每类建一张表；JSON 真源仍可回退，DB 提供可审计副本。
    """

    __tablename__ = "foundation_kv"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    category: Mapped[str] = mapped_column(String(32), index=True)
    key: Mapped[str] = mapped_column(String(64), index=True)
    payload: Mapped[str] = mapped_column(Text, default="{}")  # JSON
    source: Mapped[str] = mapped_column(String(128), default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )
    __table_args__ = (UniqueConstraint("category", "key", name="uq_foundation_kv"),)


class AuthoritativeDoc(Base):
    """功能数据权威源文档（运行时唯一数据源）。

    design：地基口径 JSON 的完整文档（含 meta）在 seed 时一次性灌入本表；
    服务层 _load() 只读本表，不再读取 backend/data/*.json。JSON 文件降级为
    **构建期种子**（仅 seed 灌库时读取一次），从而保证 DB 是功能数据唯一权威源。

    namespace 与服务一一对应：major_catalog / unified_universities / military_registry /
    military_scores / exam_authorities / special_admission / batch_taxonomy /
    volunteer_limits / control_lines / university_websites / province_admission_sources /
    civil_service_official / employment_reports。
    """

    __tablename__ = "authoritative_docs"

    namespace: Mapped[str] = mapped_column(String(64), primary_key=True)
    payload: Mapped[str] = mapped_column(Text, default="{}")  # 完整 JSON 文档
    source_file: Mapped[str] = mapped_column(String(128), default="")  # 构建期种子文件名（溯源）
    sha256: Mapped[str] = mapped_column(String(64), default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )


class DraftRelation(Base):
    """B5：采集草稿关系（预览不写库 → 生成草稿 → 详情待核 → 核验转正式）。

    草稿与正式关系物理隔离：正式数据仍在权威源/业务表，草稿在此单独存，
    只有 confirm() 校验血统通过后才写入正式表，避免无来源数据污染权威源。
    """

    __tablename__ = "draft_relations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entity_key: Mapped[str] = mapped_column(String(64), index=True)
    entity_id: Mapped[str] = mapped_column(String(128), default="", index=True)
    relation_type: Mapped[str] = mapped_column(String(32), default="school_line")
    province: Mapped[str] = mapped_column(String(32), default="")
    year: Mapped[int] = mapped_column(Integer, default=0)
    subject: Mapped[str] = mapped_column(String(32), default="")
    score: Mapped[int] = mapped_column(Integer, default=0)
    rank: Mapped[int] = mapped_column(Integer, default=0)
    source_url: Mapped[str] = mapped_column(Text, default="")
    source_sha256: Mapped[str] = mapped_column(String(64), default="")
    source_tier: Mapped[str] = mapped_column(String(32), default="")
    status: Mapped[str] = mapped_column(
        String(16), default="draft", index=True
    )  # draft/confirmed/rejected
    raw_row: Mapped[str] = mapped_column(Text, default="")  # 原始行 JSON，可回溯
    operator: Mapped[str] = mapped_column(String(64), default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_reason: Mapped[str] = mapped_column(Text, default="")


# ---------------------------------------------------------------------------
# 内容行级表（原前端 shared/*.json 全面落库；删除 authoritative blob 后为唯一真源）
# ---------------------------------------------------------------------------


class Question(Base):
    """八连问问卷（content.json::QUESTIONS），行级可编辑、可审计。"""

    __tablename__ = "questions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    label: Mapped[str] = mapped_column(String(255), default="")
    type: Mapped[str] = mapped_column(String(32), default="")
    options: Mapped[str] = mapped_column(Text, default="[]")  # JSON 数组
    hint: Mapped[str] = mapped_column(Text, default="")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)  # 种子原始顺序
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )


class ContentSource(Base):
    """内容来源治理 KV（content.json::CONTENT_SOURCE）。"""

    __tablename__ = "content_sources"

    field: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")


class SchoolGraphNode(Base):
    """院校图谱口径（school_graph.json 的 tiers/leagues/schools/meta）。

    node_key = f"{kind}:{name}"，kind ∈ meta/tier/league/school，payload 存该节点完整 JSON。
    """

    __tablename__ = "school_graph_nodes"

    node_key: Mapped[str] = mapped_column(String(160), primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), index=True)
    name: Mapped[str] = mapped_column(String(128), default="", index=True)
    payload: Mapped[str] = mapped_column(Text, default="{}")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)  # kind 内原始顺序
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )


class GlossaryNode(Base):
    """专业图谱词典节点（domain_glossary.json::nodes）。"""

    __tablename__ = "glossary_nodes"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    term: Mapped[str] = mapped_column(String(128), default="", index=True)
    category: Mapped[str] = mapped_column(String(32), default="", index=True)
    payload: Mapped[str] = mapped_column(Text, default="{}")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)  # 种子原始顺序
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )


class GlossaryEdge(Base):
    """专业图谱词典边（domain_glossary.json::edges）。"""

    __tablename__ = "glossary_edges"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source: Mapped[str] = mapped_column(String(64), index=True)
    target: Mapped[str] = mapped_column(String(64), index=True)
    # 既作短标签（"影响"）也作整句说明（"校线带 official/estimated_real/estimated 标记"）
    relation: Mapped[str] = mapped_column(String(128), default="")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)  # 种子原始顺序
    __table_args__ = (UniqueConstraint("source", "target", "relation", name="uq_glossary_edge"),)


class TodoTask(Base):
    """G11-B5：待办任务化状态（认领/流转/闭环）。

    待办的计算项（缺口/异常）仍由 admin_todos 动态聚合；本表只承载「人对任务」
    的状态：认领人、处理状态、结果、备注、截止时间。todo_key 对应计算项的 id。
    计算项消失后记录保留，供审计追溯。
    """

    __tablename__ = "todo_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    todo_key: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    assignee: Mapped[str] = mapped_column(String(64), default="")
    status: Mapped[str] = mapped_column(
        String(16), default="open", index=True
    )  # open/claimed/done/reopened
    result: Mapped[str] = mapped_column(Text, default="")
    comment: Mapped[str] = mapped_column(Text, default="")
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )


class Approval(Base):
    """G11-B6：高风险操作双人复核（提议 → 第二人确认后执行）。"""

    __tablename__ = "approvals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    action: Mapped[str] = mapped_column(String(32), index=True)  # publish/rollback/restore
    payload: Mapped[str] = mapped_column(Text, default="{}")  # JSON 请求体
    summary: Mapped[str] = mapped_column(Text, default="")  # 变更摘要/diff
    proposed_by: Mapped[str] = mapped_column(String(64), default="")
    confirmed_by: Mapped[str] = mapped_column(String(64), default="")
    status: Mapped[str] = mapped_column(
        String(16), default="pending", index=True
    )  # pending/done/rejected
    result: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class VolunteerLimit(Base):
    """各省志愿数上限（政策事实，B5 从 volunteer_limits.json 落表）。

    数字来自各省招生规定汇总，属**第三方整理**（source_url 非考试院原文），
    因此 data_source 默认 third_party_transcribed，永不标官方；正式填报以本省
    当年招生规定为准。``undergrad``/``junior`` 是本科批/专科批常规志愿数量
    （不含提前批、艺术体育类与征集志愿）。
    """

    __tablename__ = "volunteer_limits"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    year: Mapped[int] = mapped_column(Integer, index=True, default=0)  # 口径年（参考年）
    province: Mapped[str] = mapped_column(String(32), index=True)
    mode: Mapped[str] = mapped_column(String(32), default="")  # 专业+院校 / 院校专业组
    undergrad: Mapped[int] = mapped_column(Integer, default=0)
    junior: Mapped[int] = mapped_column(Integer, default=0)
    data_source: Mapped[str] = mapped_column(String(32), default="third_party_transcribed")
    source_url: Mapped[str] = mapped_column(String(512), default="")
    note: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )

    __table_args__ = (UniqueConstraint("year", "province", name="uq_volunteer_limit"),)
