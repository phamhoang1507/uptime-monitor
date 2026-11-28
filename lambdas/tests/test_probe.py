import http.server
import threading
import time

import pytest

from probe import run_check


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        if self.path == "/ok":
            self.send_response(200)
        elif self.path == "/redir":
            self.send_response(302)
            self.send_header("Location", "http://169.254.169.254/latest/meta-data/")
        elif self.path == "/err":
            self.send_response(500)
        elif self.path == "/notfound":
            self.send_response(404)
        elif self.path == "/slow":
            time.sleep(3)
            self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def server():
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:8000/",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/",
        "http://[::1]/",
        "http://[::ffff:127.0.0.1]/",
        "http://localhost/",
        "file:///etc/passwd",
        "ftp://example.com/",
        "gopher://example.com/",
    ],
)
def test_blocked_targets(url):
    result = run_check(url, 3)
    assert not result.ok
    assert result.error == "blocked_target"
    assert result.latency_ms is None


def test_ok_with_latency(server):
    result = run_check(server + "/ok", 5, allow_private=True)
    assert result.ok and result.status_code == 200 and result.error is None
    assert result.latency_ms is not None and result.latency_ms >= 0


def test_redirect_not_followed_counts_as_up(server):
    result = run_check(server + "/redir", 5, allow_private=True)
    assert result.ok and result.status_code == 302


def test_server_error(server):
    result = run_check(server + "/err", 5, allow_private=True)
    assert not result.ok and result.status_code == 500 and result.error == "http_500"


def test_client_error(server):
    result = run_check(server + "/notfound", 5, allow_private=True)
    assert not result.ok and result.error == "http_404"


def test_timeout(server):
    result = run_check(server + "/slow", 1, allow_private=True)
    assert not result.ok and result.error == "timeout"


def test_connection_refused():
    result = run_check("http://127.0.0.1:1/", 2, allow_private=True)
    assert not result.ok and result.error is not None and result.status_code is None


def test_dns_error():
    result = run_check("https://khong-ton-tai.invalid/", 3)
    assert not result.ok and result.error == "dns_error"
