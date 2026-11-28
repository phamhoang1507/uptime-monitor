"""HTTP probe chỉ dùng stdlib (không cần đóng gói dependency cho Lambda)."""

import ipaddress
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Optional

ALLOWED_SCHEMES = ("http", "https")


@dataclass(frozen=True)
class ProbeResult:
    ok: bool
    status_code: Optional[int]
    latency_ms: Optional[int]
    error: Optional[str]
    checked_at: int  # epoch seconds


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        return None  # không follow redirect: 3xx được coi là UP


_OPENER = urllib.request.build_opener(_NoRedirect)


class UnsafeTargetError(Exception):
    pass


def assert_public_host(host: str, port: int) -> None:
    """Chặn SSRF: mọi IP mà host resolve ra phải là địa chỉ public.

    Chặn loopback, private, link-local (169.254.169.254 = EC2 metadata), reserved.
    Giới hạn đã biết: urllib resolve DNS lần thứ hai khi connect nên vẫn còn khe
    DNS-rebinding; Lambda chạy ngoài VPC và IAM role đã least-privilege nên rủi ro thấp.
    """
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    for info in infos:
        ip = ipaddress.ip_address(str(info[4][0]).split("%")[0])
        if ip.version == 6 and ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        if not ip.is_global:
            raise UnsafeTargetError(f"{host} resolves to non-public address {ip}")


def run_check(url: str, timeout_seconds: int, *, allow_private: bool = False) -> ProbeResult:
    """UP = status 200-399. Latency đo tới khi nhận xong response headers."""
    checked_at = int(time.time())
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ALLOWED_SCHEMES or not parsed.hostname:
        return ProbeResult(False, None, None, "blocked_target", checked_at)

    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    request = urllib.request.Request(url, headers={"User-Agent": "uptime-monitor/0.1"}, method="GET")
    started = time.perf_counter()
    try:
        if not allow_private:
            assert_public_host(parsed.hostname, port)
        with _OPENER.open(request, timeout=timeout_seconds) as resp:
            latency_ms = int((time.perf_counter() - started) * 1000)
            status = resp.status
    except UnsafeTargetError:
        return ProbeResult(False, None, None, "blocked_target", checked_at)
    except urllib.error.HTTPError as exc:  # 3xx (không follow) và 4xx/5xx
        latency_ms = int((time.perf_counter() - started) * 1000)
        status = exc.code
        exc.close()
    except socket.gaierror:
        return ProbeResult(False, None, None, "dns_error", checked_at)
    except (socket.timeout, TimeoutError):
        return ProbeResult(False, None, None, "timeout", checked_at)
    except urllib.error.URLError as exc:
        reason = exc.reason
        if isinstance(reason, (socket.timeout, TimeoutError)):
            return ProbeResult(False, None, None, "timeout", checked_at)
        if isinstance(reason, socket.gaierror):
            return ProbeResult(False, None, None, "dns_error", checked_at)
        return ProbeResult(False, None, None, type(reason).__name__, checked_at)
    except (OSError, ValueError) as exc:
        return ProbeResult(False, None, None, type(exc).__name__, checked_at)

    ok = 200 <= status < 400
    return ProbeResult(ok, status, latency_ms, None if ok else f"http_{status}", checked_at)
