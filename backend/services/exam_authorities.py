"""考试院权威源注册中心（地基 G0）。

解决的问题
----------
过去 31 省适配器的 SITE 有 11 个指向第三方转载站（gaokao.eol.cn / gk100.com），
官方源只散落在注释里。上一轮「缺口行直挂考试院链接」因此名不副实——点开是第三方。

本模块提供**唯一真源**：``data/exam_authorities.json``（依据教育部 2025-12 官方发布的
31 省考试机构网址清单）。任何「考试院官网 / official 来源链接」都必须经此处解析：

- ``home(province)``：考试院官网域名（官方入口）；
- ``official_url(province)``：同上，语义别名；
- ``is_official(url)``：判断 URL 是否官方考试院域名（白名单 + 后缀双重校验）；
- ``source_for(province)``：（官方入口, 临时镜像, 是否官方）三元组，供 source_archive 决策；
- ``resolving(province)``：若适配器给的是第三方链接，换成官方入口并标注。

纪律
----
- 第三方镜像（eol.cn / gk100.com）**永不**被 is_official() 认作官方。
- 只读、无联网、无副作用；解析失败安全返回空，不抛异常打断调用方。
"""

from __future__ import annotations

import os
from urllib.parse import urlparse

_DATA = os.path.join(os.path.dirname(__file__), "..", "data", "exam_authorities.json")
_CACHE: dict | None = None


def _load() -> dict:
    global _CACHE
    if _CACHE is None:
        from services import authoritative as AUTH

        _doc = AUTH.doc("exam_authorities")
        if isinstance(_doc, dict) and _doc:
            _CACHE = _doc
        else:
            return {"meta": {}, "provinces": {}, "mirror_provinces": {}}
    return _CACHE


def invalidate_cache() -> None:
    global _CACHE
    _CACHE = None


def provinces() -> list[str]:
    return sorted(_load().get("provinces", {}).keys())


def authority(province: str) -> str:
    entry = _load().get("provinces", {}).get(province, {})
    return entry.get("authority", "") if isinstance(entry, dict) else ""


def home(province: str) -> str:
    """考试院官方入口 URL；未登记返回空串。"""
    entry = _load().get("provinces", {}).get(province, {})
    return (entry.get("home") or "") if isinstance(entry, dict) else ""


def official_url(province: str) -> str:
    return home(province)


def meta() -> dict:
    return _load().get("meta", {})


def _host(url: str) -> str:
    try:
        return (urlparse(url).hostname or "").lower()
    except Exception:
        return ""


def is_official(url: str) -> bool:
    """URL 是否指向官方考试院域名。

    双重判定：命中教育部清单里的官方 host（精确），或以官方后缀结尾且非第三方镜像站。
    明确排除 eol.cn / gk100.com 等第三方——它们即便用 https 也永不官方。
    """
    host = _host(url or "")
    if not host:
        return False
    m = _load().get("meta", {})
    known = set(m.get("known_official_hosts") or [])
    # 第三方镜像站是明确的反例，先剔除
    if any(bad in host for bad in ("eol.cn", "gk100.com", "chsi.com.cn")):
        return False
    if any(host == k or host.endswith("." + k) for k in known):
        return True
    # 后缀兜底：仅对 gov.cn / edu.cn 等机构域名放宽，com.cn/net.cn 需精确命中
    m.get("official_domain_suffixes") or []
    strict = (".gov.cn", ".edu.cn")
    return bool(host.endswith(strict))


def source_for(province: str) -> dict:
    """返回该省的官方入口 / 临时镜像 / 是否官方。

    ``official`` 恒为教育部公布的官网；``mirror`` 是历史第三方源，仅供兜底且标注非官方。
    """
    official = home(province)
    mirror = ""
    mp = _load().get("mirror_provinces", {}).get(province, {})
    if isinstance(mp, dict):
        mirror = mp.get("third_party_mirror") or ""
        if mp.get("official"):
            official = mp["official"]
    return {
        "province": province,
        "authority": authority(province),
        "official": official,
        "official_is_official": is_official(official),
        "mirror": mirror,
        "mirror_is_official": is_official(mirror),
    }


def resolving(province: str, url: str = "") -> dict:
    """把适配器给的链接解析成「官方优先」的可展示链接。

    - 若 url 本身已是官方 → 原样返回，is_official=True；
    - 否则用注册表官方入口替换作为 source_url，原第三方链接降级为 mirror；
    - 无官方登记时保留原 url 并标注 is_official=False。
    """
    info = source_for(province)
    if url and is_official(url):
        return {
            "source_url": url,
            "mirror_url": "",
            "is_official": True,
            "replaced": False,
            "province": province,
        }
    official = info["official"]
    if official and is_official(official):
        return {
            "source_url": official,
            "mirror_url": url or info["mirror"],
            "is_official": True,
            "replaced": bool(url) and url != official,
            "province": province,
        }
    return {
        "source_url": url or info["mirror"],
        "mirror_url": "",
        "is_official": False,
        "replaced": False,
        "province": province,
    }


def coverage() -> dict:
    """G0 覆盖概况：31 省全部登记、官方域名合法、第三方镜像标注。"""
    provs = provinces()
    official_ok = sum(1 for p in provs if is_official(home(p)))
    mirrors = [
        p
        for p, v in _load().get("mirror_provinces", {}).items()
        if isinstance(v, dict) and v.get("third_party_mirror")
    ]
    return {
        "ok": True,
        "total": len(provs),
        "official_ok": official_ok,
        "mirror_count": len(mirrors),
        "mirror_provinces": sorted(mirrors),
        "source": meta().get("source", ""),
        "source_url": meta().get("source_url", ""),
    }
