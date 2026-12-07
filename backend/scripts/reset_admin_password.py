"""重置管理员密码（忘记后台密码时的本地应急工具）。

用法（在 backend/ 目录下执行）：

    python scripts/reset_admin_password.py                          # 交互式输入新密码（不回显，推荐）
    python scripts/reset_admin_password.py --username admin         # 指定账号（默认 admin）
    python scripts/reset_admin_password.py --new-password 'NewPass@2026'  # 直接给新密码
    python scripts/reset_admin_password.py --generate               # 随机生成一个强密码
    python scripts/reset_admin_password.py --list                   # 只列出所有管理员账号

数据库连接
----------
脚本复用服务同一套连接逻辑（先装载管理端落盘的 db_config.json，再读环境变量）。
若配置的是裸连接串（如管理端「高级模式」手填的 mysql://...），脚本会自动探测本机
已安装的驱动并补上驱动名（mysql+pymysql://），避免落到 SQLAlchemy 默认的 MySQLdb
而报「No module named 'MySQLdb'」。未装任何驱动时会给出安装命令提示。

为什么直接改库
--------------
后台密码是 PBKDF2 加盐哈希，单向不可逆；系统也没有「找回密码」邮件/短信流程，
忘记密码只能重置。本脚本和服务用同一套数据库连接逻辑（先装载管理端落盘的
db_config.json，再读环境变量），确保改的就是服务实际在用的那个库。

重置会一次性完成：写入新密码哈希、撤销「必须改初始密码」标记、清除登录失败
计数与锁定、更新密码变更时间（使所有旧令牌立即失效）。

安全提示
--------
- 交互式输入不会回显、也不会留在 shell 历史里，比 --new-password 更安全；
- 脚本只打印新密码一次，请立即保存；
- 请在能访问生产数据库的机器上执行，并确保连的库正确（启动时会打印库地址）。
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import secrets
import string
import sys
from datetime import UTC, datetime

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402

from db import seed as seed_mod  # noqa: E402
from db.database import (  # noqa: E402
    active_url_source,
    database_url,
    reset_engine,
    session_scope,
    set_database_url,
)
from db.models import AdminUser  # noqa: E402

# 服务启动时会先加载管理端落盘配置；这里做同样的事，避免改到错误的库。
from services import db_config as DBC  # noqa: E402


def _safe_url(url: str) -> str:
    """打印连接串时把口令打码，避免密码进入日志。"""
    return re.sub(r"(?<=://)[^:@/]+:[^@/]+@", "***:***@", url)


def _normalize_driver(url: str) -> str:
    """裸 scheme（如 mysql://）补上本机已安装的驱动名。

    管理端「高级模式」手填的连接串会原样保存为 mysql://...，SQLAlchemy 对裸
    mysql:// 默认找 MySQLdb（mysqlclient），而项目推荐的是 pymysql。这里复用
    db_config 的驱动探测，把 scheme 补成 mysql+pymysql:// 之类，并用
    set_database_url 让后续 session_scope 用补全后的连接串。
    """
    scheme = url.split("://", 1)[0].lower()
    if "+" in scheme:  # 已显式指定驱动，尊重用户配置
        return url
    backend = scheme.split("+", 1)[0]
    if backend not in ("mysql", "mariadb", "postgresql", "postgres", "mssql"):
        return url  # sqlite 等无需驱动名
    key = "postgresql" if backend == "postgres" else backend
    drv = DBC.pick_driver(key)
    if not drv or not drv.get("drivername"):
        meta = DBC._dialect_meta(key)
        installs = "；".join(
            d.get("install", "") for d in meta.get("drivers", []) if d.get("install")
        )
        raise SystemExit(
            f"数据库 {backend} 未检测到可用驱动，请先安装其一：{installs or '（见 requirements.txt）'}"
        )
    # make_url 负责保留 user/pass/query（如 ?charset=utf8mb4），只替换 scheme
    u = make_url(url)
    u = u.set(drivername=f"{backend}+{drv['drivername']}")
    patched = u.render_as_string(hide_password=False)
    if patched != url:
        # 以补全后的串覆盖运行时连接（admin-config 场景生效）；保险起见重置可能已建的引擎
        reset_engine()
        set_database_url(patched)
    return patched


def _connect() -> str:
    DBC.bootstrap()
    return _normalize_driver(database_url())


def _random_password(length: int = 20) -> str:
    """生成含大小写/数字/符号的强密码。"""
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*-_=+"
    while True:
        pwd = "".join(secrets.choice(alphabet) for _ in range(length))
        if (
            any(c.islower() for c in pwd)
            and any(c.isupper() for c in pwd)
            and any(c.isdigit() for c in pwd)
            and any(c in "!@#$%^&*-_=+" for c in pwd)
        ):
            return pwd


def list_users() -> list[dict]:
    with session_scope() as s:
        rows = s.scalars(select(AdminUser).order_by(AdminUser.id)).all()
        return [
            {
                "username": u.username,
                "role": u.role,
                "must_change_password": bool(u.must_change_password),
                "password_changed_at": u.password_changed_at.isoformat()
                if u.password_changed_at
                else None,
                "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
                "locked": bool(u.locked_until and u.locked_until > datetime.now(UTC)),
            }
            for u in rows
        ]


def reset_password(username: str, new_password: str) -> dict:
    if len(new_password) < 8:
        raise SystemExit("错误：新密码至少 8 位")
    pwd_hash, salt = seed_mod.hash_password(new_password)
    now = datetime.now(UTC)
    with session_scope() as s:
        user = s.scalar(select(AdminUser).where(AdminUser.username == username))
        if user is None:
            names = [r[0] for r in s.execute(select(AdminUser.username)).all()]
            raise SystemExit(
                f"错误：账号 {username!r} 不存在。现有账号：{names or '（无，请先启动一次服务播种）'}"
            )
        user.password_hash = pwd_hash
        user.salt = salt
        user.must_change_password = False
        user.password_changed_at = now
        user.failed_attempts = 0
        user.locked_until = None
    return {"username": username, "changed_at": now.isoformat()}


def main() -> int:
    parser = argparse.ArgumentParser(description="雪峰 · 重置管理员密码")
    parser.add_argument(
        "--username", default=None, help="管理员账号（默认读取环境变量，缺省 admin）"
    )
    parser.add_argument(
        "--new-password", default=None, help="新密码（≥8 位；省略则交互式隐藏输入）"
    )
    parser.add_argument(
        "--generate", action="store_true", help="随机生成强密码（与 --new-password 互斥）"
    )
    parser.add_argument("--list", action="store_true", help="只列出所有管理员账号后退出")
    args = parser.parse_args()

    try:
        url = _connect()
    except Exception as exc:  # 配置/连接异常时给出可操作的提示
        print(f"连接数据库失败：{type(exc).__name__}: {exc}", file=sys.stderr)
        print(
            "请在 backend/ 目录执行，并检查 XUEFENG_DATABASE_URL / XUEFENG_DB_PATH。",
            file=sys.stderr,
        )
        return 2

    print(f"目标数据库：{_safe_url(url)}（来源：{active_url_source()}）")

    if args.list:
        print(json.dumps({"ok": True, "users": list_users()}, ensure_ascii=False, indent=2))
        return 0

    username = args.username or seed_mod.DEFAULT_ADMIN_USER
    generated = args.generate
    if args.new_password and generated:
        print("错误：--new-password 与 --generate 不能同时使用", file=sys.stderr)
        return 2

    if generated:
        new_password = _random_password()
    elif args.new_password is not None:
        new_password = args.new_password
    else:
        try:
            new_password = getpass.getpass(f"为账号 {username} 设置新密码（≥8 位，不回显）：")
        except (EOFError, KeyboardInterrupt):
            print("\n已取消", file=sys.stderr)
            return 1
        confirm = getpass.getpass("再输入一次确认：")
        if new_password != confirm:
            print("错误：两次输入不一致", file=sys.stderr)
            return 1

    try:
        result = reset_password(username, new_password)
    except SystemExit as exc:
        print(str(exc), file=sys.stderr)
        return 1

    print(
        json.dumps(
            {
                "ok": True,
                "message": "密码已重置，旧令牌已全部失效",
                "username": result["username"],
                **({"new_password": new_password} if generated else {}),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    if generated:
        print("请妥善保存上面的随机密码，登录后可在「系统设置」改成自己好记的密码。")
    else:
        print("现在可以用新密码登录后台了。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
