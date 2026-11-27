import asyncio
import ipaddress
import socket
import time
from dataclasses import dataclass

import httpx


@dataclass(frozen=True)
class CheckResult:
    ok: bool
    status_code: int | None
    latency_ms: int | None
    error: str | None
    checked_at: float


class UnsafeTargetError(Exception):
    pass


async def assert_public_host(host: str, port: int) -> None:
    """Chặn SSRF: mọi IP mà host resolve ra phải là public (không loopback,
    private, link-local như 169.254.169.254, reserved...)."""
    loop = asyncio.get_running_loop()
    infos = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    for info in infos:
        ip = ipaddress.ip_address(str(info[4][0]).split("%")[0])
        if not ip.is_global:
            raise UnsafeTargetError(f"{host} resolves to non-public address {ip}")


async def run_check(
    url: str,
    timeout_seconds: int,
    *,
    client: httpx.AsyncClient,
    allow_private: bool = False,
) -> CheckResult:
    """UP = status 200-399 (không follow redirect). Latency đo tới khi nhận response headers."""
    checked_at = time.time()
    parsed = httpx.URL(url)
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    started = time.perf_counter()
    try:
        if not allow_private:
            await assert_public_host(parsed.host, port)
        async with client.stream("GET", url, timeout=timeout_seconds) as resp:
            latency_ms = int((time.perf_counter() - started) * 1000)
            status_code = resp.status_code
        ok = 200 <= status_code < 400
        return CheckResult(ok, status_code, latency_ms, None if ok else f"http_{status_code}", checked_at)
    except UnsafeTargetError:
        return CheckResult(False, None, None, "blocked_target", checked_at)
    except socket.gaierror:
        return CheckResult(False, None, None, "dns_error", checked_at)
    except httpx.TimeoutException:
        return CheckResult(False, None, None, "timeout", checked_at)
    except httpx.HTTPError as exc:
        return CheckResult(False, None, None, type(exc).__name__, checked_at)
