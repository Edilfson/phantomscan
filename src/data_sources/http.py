"""Paylaşılan async HTTP istemcisi — merkezi throttle + kısa süreli yanıt cache.

Ücretsiz API'lerin rate-limit'lerine takılmamak için:
- saniyelik token-bucket benzeri basit dakika sayacı (max_requests_per_min)
- aynı URL'e kısa TTL içinde tekrar istek atılırsa cache'ten döner
"""
from __future__ import annotations

import asyncio
import time
from typing import Any, Optional

import httpx

from ..core.config import load_settings
from ..core.logging_setup import get_logger

log = get_logger("http")

_settings = load_settings().get("data_sources", {})
_TIMEOUT = _settings.get("request_timeout", 15)
_CACHE_TTL = _settings.get("cache_ttl", 20)
_MAX_PER_MIN = _settings.get("max_requests_per_min", 250)

_client: Optional[httpx.AsyncClient] = None
_cache: dict[str, tuple[float, Any]] = {}
_request_times: list[float] = []
_rate_lock = asyncio.Lock()


def _ssl_context():
    """SSL doğrulama context'i.

    verify_ssl=false ise doğrulama kapatılır (kurumsal TLS interception için).
    Aksi halde önce truststore ile OS sertifika deposunu, olmazsa certifi'yi dener.
    """
    if not _settings.get("verify_ssl", True):
        log.warning("SSL doğrulama KAPALI (verify_ssl=false) — kurumsal proxy modu.")
        return False
    # 1) Açıkça verilmiş şirket CA paketi varsa onu kullan (en güvenli yol)
    ca_bundle = (_settings.get("ca_bundle") or "").strip()
    if ca_bundle:
        import os
        if os.path.exists(ca_bundle):
            import ssl
            log.info("SSL: özel CA paketi kullanılıyor: %s", ca_bundle)
            return ssl.create_default_context(cafile=ca_bundle)
        log.warning("ca_bundle bulunamadı: %s — varsayılana dönülüyor.", ca_bundle)
    import ssl
    try:
        import truststore
        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except Exception:  # noqa: BLE001
        try:
            import certifi
            return ssl.create_default_context(cafile=certifi.where())
        except Exception:  # noqa: BLE001
            return True  # httpx varsayılanı


def _client_get() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(
            timeout=_TIMEOUT,
            headers={"User-Agent": "PhantomScan/0.1 (paper-trading sim)"},
            verify=_ssl_context(),
        )
    return _client


async def _throttle() -> None:
    async with _rate_lock:
        now = time.time()
        # son 60 sn'deki istekleri tut
        while _request_times and now - _request_times[0] > 60:
            _request_times.pop(0)
        if len(_request_times) >= _MAX_PER_MIN:
            wait = 60 - (now - _request_times[0])
            if wait > 0:
                log.debug("throttle: %.1fs bekleniyor", wait)
                await asyncio.sleep(wait)
        _request_times.append(time.time())


async def get_json(url: str, params: Optional[dict] = None,
                   use_cache: bool = True) -> Optional[Any]:
    """GET -> JSON. Hata durumunda None döner (çağıran tarafta kontrol edilir)."""
    cache_key = url + ("?" + "&".join(f"{k}={v}" for k, v in (params or {}).items()))
    if use_cache:
        hit = _cache.get(cache_key)
        if hit and time.time() - hit[0] < _CACHE_TTL:
            return hit[1]

    await _throttle()
    try:
        resp = await _client_get().get(url, params=params)
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:  # noqa: BLE001 — kaynak ne olursa olsun graceful
        log.warning("GET başarısız %s: %s", url, exc)
        return None

    if use_cache:
        _cache[cache_key] = (time.time(), data)
    return data


async def post_json(url: str, payload: dict) -> Optional[Any]:
    await _throttle()
    try:
        resp = await _client_get().post(url, json=payload)
        resp.raise_for_status()
        return resp.json()
    except Exception as exc:  # noqa: BLE001
        log.warning("POST başarısız %s: %s", url, exc)
        return None


async def aclose() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None
