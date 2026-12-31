"""One polite HTTPS client: proxy env vars, CA bundle, spacing, backoff, checked redirects.

Redirects are followed by hand so that every hop's host is known. A download is sent on to
a per-node host (iaNNNNNN.us.archive.org); if the egress proxy refuses that host, the caller
gets `ProxyRefused` with its exact name, and this client never asks for that host again.
"""
import email.utils
import http.client
import os
import re
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from . import config

PROXY_BLOCK_BODY = re.compile(rb"(no rule|network setting|blocked by).{0,60}(host|policy|setting)", re.I)


class HttpError(Exception):
    def __init__(self, url, status, message=""):
        super().__init__(f"HTTP {status} from {url} {message}".strip())
        self.url, self.status = url, status


class ProxyRefused(Exception):
    """The egress proxy, not archive.org, said no. Never retried."""

    def __init__(self, host, detail):
        super().__init__(f"proxy refused host {host}: {detail}")
        self.host, self.detail = host, detail


class UntrustedRedirect(Exception):
    pass


class GaveUp(Exception):
    """Still failing after the last allowed try."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def archive_host(host):
    host = (host or "").lower()
    return host == "archive.org" or host.endswith(".archive.org")


def ssl_context():
    ctx = ssl.create_default_context()
    ca = os.environ.get("SSL_CERT_FILE") or config.DEFAULT_CA
    if os.path.exists(ca):
        ctx.load_verify_locations(cafile=ca)
    return ctx


def retry_after(headers, now=time.time):
    v = headers.get("Retry-After") if headers else None
    if not v:
        return None
    if v.strip().isdigit():
        return float(v)
    try:
        return max(0.0, email.utils.parsedate_to_datetime(v).timestamp() - now())
    except (TypeError, ValueError):
        return None


class Client:
    MAX_WAIT = 600.0

    def __init__(self, settings, opener=None, sleep=time.sleep, clock=time.monotonic,
                 host_ok=archive_host, schemes=("https",)):
        self.s = settings
        self.sleep, self.clock = sleep, clock
        self.host_ok, self.schemes = host_ok, schemes
        self.refused = {}
        self._lock = threading.Lock()
        self._next = 0.0
        # build_opener includes ProxyHandler, which reads HTTPS_PROXY and NO_PROXY.
        self.opener = opener or urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=ssl_context()), _NoRedirect())

    def _turn(self):
        """Wait for this request's slot. Slots are shared by all threads."""
        with self._lock:
            now = self.clock()
            at = max(now, self._next)
            self._next = at + self.s.delay_sec
        if at > now:
            self.sleep(at - now)

    def _hold_all(self, seconds):
        with self._lock:
            self._next = max(self._next, self.clock() + seconds)

    def _check(self, url):
        p = urllib.parse.urlsplit(url)
        if p.scheme == "http" and archive_host(p.hostname) and "http" not in self.schemes:
            url = urllib.parse.urlunsplit(("https",) + tuple(p)[1:])
            p = urllib.parse.urlsplit(url)
        if p.scheme not in self.schemes or not self.host_ok(p.hostname) or p.username:
            raise UntrustedRedirect(f"not an archive.org https address: {url[:300]}")
        if p.hostname in self.refused:
            raise ProxyRefused(p.hostname, self.refused[p.hostname])
        return url, p.hostname

    def _refuse(self, host, detail):
        self.refused[host] = detail
        raise ProxyRefused(host, detail)

    def _once(self, url, headers):
        """One request through its redirects. Returns an open response."""
        for _ in range(6):
            url, host = self._check(url)
            req = urllib.request.Request(url, headers={"User-Agent": self.s_agent(), **headers})
            try:
                return self.opener.open(req, timeout=self.s.timeout_sec)
            except urllib.error.HTTPError as e:
                if e.code in (301, 302, 303, 307, 308) and e.headers.get("Location"):
                    url = urllib.parse.urljoin(url, e.headers["Location"])
                    e.close()
                    continue
                body = e.read(2000) if e.code in (403, 407) else b""
                e.close()
                if e.code == 407 or (e.code == 403 and PROXY_BLOCK_BODY.search(body)):
                    self._refuse(host, f"{e.code} {body[:200].decode('utf-8', 'replace')}".strip())
                raise
            except OSError as e:
                m = re.search(r"Tunnel connection failed: (\d+)([^\r\n>]*)", str(getattr(e, "reason", e)))
                if m and m[1] in ("403", "407"):
                    self._refuse(host, (m[1] + m[2]).strip())
                raise
        raise UntrustedRedirect("too many redirects")

    @staticmethod
    def s_agent():
        return config.USER_AGENT

    def open(self, url, headers=None):
        """Open with spacing and backoff. 429/5xx/network faults retry; 4xx do not."""
        last = None
        for attempt in range(self.s.max_tries):
            self._turn()
            wait = None
            try:
                return self._once(url, headers or {})
            except urllib.error.HTTPError as e:
                if e.code != 429 and e.code < 500:
                    raise HttpError(url, e.code) from None
                last, wait = f"HTTP {e.code}", retry_after(e.headers)
            except (OSError, http.client.HTTPException) as e:
                if isinstance(getattr(e, "reason", e), ssl.SSLCertVerificationError):
                    raise
                last = f"{type(e).__name__}: {e}"
            if attempt + 1 < self.s.max_tries:
                backoff = max(5.0, self.s.delay_sec) * 2 ** attempt
                if wait is not None and wait > self.MAX_WAIT:
                    raise GaveUp(f"{url}: asked to wait {wait:.0f}s; stop and resume later")
                self._hold_all(max(wait or 0.0, min(backoff, self.MAX_WAIT)))
        raise GaveUp(f"{url}: {last} after {self.s.max_tries} tries")

    def get(self, url, limit=64 * 2**20):
        for attempt in range(3):
            try:
                with self.open(url) as r:
                    body = r.read(limit + 1)
                break
            except (http.client.IncompleteRead, ConnectionError, TimeoutError):
                if attempt == 2:
                    raise
        if len(body) > limit:
            raise HttpError(url, 200, "response larger than expected")
        return body
