"""Shared URL validation for user-submitted link fields (event url_externo,
business website, etc.) — rejects javascript:/data: schemes that would
execute when rendered as <a href> or img src on the public site."""
import ipaddress
import re
from urllib.parse import urlparse


_BAD_URL_CHARS = re.compile(r"[\x00-\x20\"'<>\\`]")


def require_safe_url(value: str | None) -> str | None:
    """http(s) only, with a host, and none of the characters that could break
    out of an HTML attribute / JS string if some client interpolates it."""
    if not value:
        return None
    value = value.strip()
    if not value:
        return None
    parsed = urlparse(value)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        raise ValueError("URL debe empezar con http:// o https://")
    if _BAD_URL_CHARS.search(value):
        raise ValueError("URL contiene caracteres no permitidos")
    if _host_privado(parsed.hostname):
        raise ValueError("URL no puede apuntar a un host local o privado")
    return value


def _host_privado(host: str | None) -> bool:
    """localhost, *.local/.internal y IPs privadas/loopback/link-local (SSRF/CSRF GET interno)."""
    h = (host or "").lower().rstrip(".")
    if not h or h == "localhost" or h.endswith((".localhost", ".local", ".internal", ".lan")):
        return True
    try:
        ip = ipaddress.ip_address(h)
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_unspecified


_TEXT_FORBIDDEN = re.compile(r"[<>\x00-\x08\x0b\x0c\x0e-\x1f]")


def require_plain_text(max_len: int, required: bool = False):
    """Field validator factory for free-text fields rendered on public pages:
    strips, caps the length and rejects markup characters (< >) and control
    characters. Defense in depth: the frontend must still escape on output."""
    def _check(value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if _TEXT_FORBIDDEN.search(value):
            raise ValueError("Texto contiene caracteres no permitidos (< > o de control)")
        if len(value) > max_len:
            raise ValueError(f"Máximo {max_len} caracteres")
        if required and not value:
            raise ValueError("Campo obligatorio")
        return value or None
    return _check
