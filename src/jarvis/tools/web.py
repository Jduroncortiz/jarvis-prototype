"""Bounded public HTTP reader with DNS pinning and no proxy/environment trust."""
from html.parser import HTMLParser
from http.client import HTTPConnection, HTTPException, HTTPResponse
import io
import ipaddress
import json
import os
import re
import socket
import ssl
import subprocess
import sys
import threading
import time
from urllib.parse import parse_qs, quote, urlencode, urljoin, urlsplit


class WebError(ValueError):
    pass


def public_address(address):
    try:
        ip = ipaddress.ip_address(address)
        if ip.version == 6 and (ip.sixtofour is not None or ip.teredo is not None):
            return False
        if ip.version == 6 and ip.ipv4_mapped is not None:
            return public_address(str(ip.ipv4_mapped))
        return ip.is_global and not ip.is_multicast and not ip.is_unspecified and address != "168.63.129.16"
    except ValueError:
        return False


def valid_url(url):
    if not isinstance(url, str) or len(url) > 2048 or any(ord(c) < 33 or ord(c) == 127 for c in url) or "\\" in url:
        raise WebError("invalid_url")
    try:
        parts = urlsplit(url)
        if (parts.scheme not in ("http", "https") or not parts.hostname or parts.username is not None
                or parts.password is not None or parts.port not in (None, 80 if parts.scheme == "http" else 443)
                or "%" in parts.hostname):
            raise ValueError()
        host = parts.hostname.encode("idna").decode("ascii")
        if len(host) > 253:
            raise ValueError()
    except (ValueError, UnicodeError):
        raise WebError("invalid_url") from None
    return parts, host


RESOLVE_CODE = "import socket,json,sys;print(json.dumps(sorted({r[4][0] for r in socket.getaddrinfo(sys.argv[1],None,type=socket.SOCK_STREAM)})))"


def resolve_public(host, deadline, cancel=None):
    # Killable, fixed DNS helper: no shell and no model-provided commands.
    remaining = min(2, deadline - time.monotonic())
    if remaining <= 0:
        raise WebError("web_timeout")
    try:
        if cancel is None:
            result = subprocess.run([sys.executable, "-c", RESOLVE_CODE, host],
                                    capture_output=True, timeout=remaining, check=True)
        else:
            limit = time.monotonic() + remaining
            with subprocess.Popen([sys.executable, '-c', RESOLVE_CODE, host], stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
                try:
                    while True:
                        cancel.check()
                        wait = min(.05, limit - time.monotonic())
                        if wait <= 0:
                            raise WebError('dns_failed_or_timeout')
                        try:
                            output, _ = child.communicate(timeout=wait)
                            if child.returncode != 0:
                                raise WebError('dns_failed_or_timeout')
                            result = subprocess.CompletedProcess([], 0, stdout=output)
                            break
                        except subprocess.TimeoutExpired:
                            pass
                finally:
                    if child.poll() is None:
                        child.kill()
                        child.communicate()
        if len(result.stdout) > 65536:
            raise ValueError()
        addresses = json.loads(result.stdout)
        if not isinstance(addresses, list) or not addresses or not all(isinstance(a, str) and public_address(a) for a in addresses):
            raise WebError("blocked_destination")
        return addresses
    except (subprocess.SubprocessError, OSError, ValueError) as error:
        if isinstance(error, WebError):
            raise
        raise WebError("dns_failed_or_timeout") from None


class NetworkDeadline:
    """Own sockets before blocking I/O; abort without locking buffered readers."""
    INACTIVITY_SECONDS = 3

    def __init__(self, deadline):
        self.deadline = deadline
        self.lock = threading.Lock()
        self.sockets = []
        self.expired = threading.Event()
        self.closed = False
        self.timer = None
        self.stopping = threading.Event()

    def _wait_deadline(self):
        # Compute inside the scheduled worker, never a stale relative delay.
        if not self.stopping.wait(max(0, self.deadline - time.monotonic())):
            self._expire()

    def _close_sockets(self, interrupting=False):
        for sock in self.sockets:
            try:
                # Bypass SSLSocket.shutdown: it mutates the live SSL object.
                socket.socket.shutdown(sock, socket.SHUT_RDWR)
            except OSError:
                pass
            if interrupting and isinstance(sock, ssl.SSLSocket):
                continue  # Its I/O owner closes the wrapper after shutdown wakes it.
            try:
                sock.close()
            except OSError:
                pass

    def _check_locked(self):
        remaining = self.deadline - time.monotonic()
        if self.expired.is_set() or remaining <= 0:
            self.expired.set()
            self._close_sockets(interrupting=True)
            raise WebError("web_timeout")
        if self.closed:
            raise WebError("web_timeout")
        return remaining

    def remaining(self):
        with self.lock:
            return min(self.INACTIVITY_SECONDS, self._check_locked())

    def track(self, sock):
        with self.lock:
            self.sockets.append(sock)
            self._check_locked()

    def wrap_tls(self, context, sock, host):
        # wrap_socket transfers the descriptor. Publish its new owner atomically;
        # the handshake must happen OUTSIDE this lock so the timer can abort it.
        with self.lock:
            self._check_locked()
            wrapped = context.wrap_socket(sock, server_hostname=host, do_handshake_on_connect=False)
            self.sockets.append(wrapped)
            self._check_locked()
            return wrapped

    def _expire(self):
        with self.lock:
            if not self.closed:
                self.expired.set()
                self._close_sockets(interrupting=True)

    def start(self):
        with self.lock:
            remaining = self._check_locked()
        # The watchdog uses the full budget, not the capped socket inactivity wait.
        self.timer = threading.Timer(0, self._wait_deadline)
        self.timer.name = "jarvis-web-deadline"
        self.timer.daemon = True
        try:
            self.timer.start()
        except RuntimeError as error:
            raise WebError("deadline_worker_unavailable") from error
        return self

    def close(self):
        self.stopping.set()
        if self.timer is not None:
            self.timer.cancel()
            if self.timer.ident is not None:
                self.timer.join()  # Never let a callback outlive its connection or the slot.
        with self.lock:
            self.closed = True
            self._close_sockets()


class DeadlineReader(io.RawIOBase):
    """Bound each raw receive, including buffered header/chunk-line parsing."""
    def __init__(self, source, sock, guard):
        self.source, self.sock, self.guard = source, sock, guard

    def readable(self):
        return True

    def readinto(self, buffer):
        wait = self.guard.remaining()
        self.sock.settimeout(wait)
        try:
            count = self.source.readinto(buffer)
        except TimeoutError as error:
            # A deadline-capped socket wait can expire before the watchdog is
            # scheduled or the OS clock reports expiry. This is not idle3 s.
            if wait < self.guard.INACTIVITY_SECONDS:
                self.guard._expire()
                raise WebError('web_timeout') from error
            raise
        self.guard.remaining()
        return count

    def close(self):
        try:
            self.source.close()
        finally:
            super().close()


class DeadlineSocket:
    def __init__(self, sock, guard):
        self.sock, self.guard = sock, guard

    def makefile(self, mode):
        return io.BufferedReader(DeadlineReader(self.sock.makefile(mode, buffering=0), self.sock, self.guard))


class PinnedConnection(HTTPConnection):
    def __init__(self, host, address, port, timeout, tls):
        super().__init__(host, port, timeout=timeout)
        self.address, self.tls = address, tls
        self.deadline_guard = None
        self.response_class = lambda sock, **kwargs: HTTPResponse(DeadlineSocket(sock, self.deadline_guard), **kwargs)

    def connect(self):
        guard = self.deadline_guard
        if guard is None:
            raise WebError("missing_deadline")
        family = socket.AF_INET6 if ipaddress.ip_address(self.address).version == 6 else socket.AF_INET
        self.sock = socket.socket(family, socket.SOCK_STREAM)
        guard.track(self.sock)  # Must be visible to abort even while connect blocks.
        self.sock.settimeout(guard.remaining())
        self.sock.connect((self.address, self.port))  # Literal verified IP, no second DNS lookup.
        guard.remaining()
        peer = self.sock.getpeername()[0]
        if not public_address(peer) or ipaddress.ip_address(peer) != ipaddress.ip_address(self.address):
            self.sock.close()
            raise WebError("blocked_peer")
        # A raw control descriptor survives HTTPConnection.close on a buffered
        # TLS response. shutdown on this duplicate interrupts the same TCP stream.
        guard.track(self.sock.dup())
        if self.tls:
            context = ssl.create_default_context()  # Keep CA verification and hostname/SNI.
            self.sock = guard.wrap_tls(context, self.sock, self.host)
            self.sock.settimeout(guard.remaining())
            self.sock.do_handshake()
            guard.remaining()


class RequestBudget:
    def __init__(self, requests=6):
        self.remaining, self.lock = requests, threading.Lock()

    def take(self):
        with self.lock:
            if self.remaining <= 0:
                raise WebError('query_budget_exceeded')
            self.remaining -= 1


class Fetcher:
    def __init__(self, deadline=None, requests=6, cancel=None, budget=None):
        self.deadline = deadline if deadline is not None else time.monotonic() + 20
        self.remaining = requests
        self.cancel = cancel
        self.budget = budget

    def fetch(self, url, allowed_media=("text/html", "text/plain", "application/xhtml+xml")):
        for hop in range(3):
            if self.cancel:
                self.cancel.check()
            parts, host = valid_url(url)
            addresses = resolve_public(host, self.deadline, self.cancel) if self.cancel else resolve_public(host, self.deadline)
            if self.remaining <= 0 or time.monotonic() >= self.deadline:
                raise WebError("query_budget_exceeded")
            self.remaining -= 1
            if self.budget:
                self.budget.take()
            connection = PinnedConnection(host, addresses[0], 443 if parts.scheme == "https" else 80,
                                          min(3, self.deadline - time.monotonic()), parts.scheme == "https")
            response = None
            guard = NetworkDeadline(self.deadline)
            try:
                if self.cancel:
                    self.cancel.add(guard)
                guard.start()
                connection.deadline_guard = guard
                path = quote(parts.path or "/", safe="/%:@!$&'()*+,;=-._~")
                if parts.query:
                    path += "?" + parts.query
                connection.request("GET", path, headers={"User-Agent": "JarvisPrototype/0.1 (https://github.com/Jduroncortiz/jarvis-prototype)", "Accept-Encoding": "identity",
                                                          "Accept": "text/html,text/plain,application/xhtml+xml"})
                response = connection.getresponse()
                guard.remaining()
                if response.status in (301, 302, 303, 307, 308):
                    destination = response.getheader("Location")
                    if not destination or hop == 2:
                        raise WebError("redirect_limit")
                    url = urljoin(url, destination)
                    continue
                if response.status != 200:
                    raise WebError(f"http_{response.status}")
                media = response.getheader("Content-Type", "").split(";", 1)[0].strip().lower()
                if media not in allowed_media:
                    raise WebError("unsupported_content")
                if response.getheader("Content-Encoding", "identity").lower() != "identity":
                    raise WebError("compressed_content_rejected")
                lengths = response.headers.get_all("Content-Length", [])
                if len(lengths) > 1 or (lengths and (not lengths[0].isdigit() or len(lengths[0]) > 8 or int(lengths[0]) > 512 * 1024)):
                    raise WebError("body_too_large_or_invalid")
                data = bytearray()
                while True:
                    guard.remaining()
                    # read1 does not wait to fill an entire block on a slow peer.
                    chunk = response.read1(8192)
                    guard.remaining()
                    if not chunk:
                        break
                    data.extend(chunk)
                    if len(data) > 512 * 1024:
                        raise WebError("body_too_large")
                if lengths and len(data) != int(lengths[0]):
                    raise WebError("incomplete_body")
                charset = response.headers.get_content_charset() or "utf-8"
                try:
                    text = data.decode(charset, errors="replace")
                except LookupError:
                    raise WebError("invalid_charset") from None
                guard.remaining()
                if self.cancel:
                    self.cancel.check()
                return {"url": url, "media": media, "text": text}
            except (OSError, HTTPException) as error:
                guard.remaining()  # Deadline expiry is distinct from an inactivity/network error.
                raise WebError("network_failed_or_timeout") from error
            finally:
                try:
                    guard.close()
                    if self.cancel:
                        self.cancel.remove(guard)
                finally:
                    try:
                        if response is not None:
                            response.close()
                    finally:
                        connection.close()
        raise WebError("redirect_limit")


class PageText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hidden = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "iframe", "svg"):
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style", "iframe", "svg") and self.hidden:
            self.hidden -= 1

    def handle_data(self, text):
        if not self.hidden:
            self.parts.append(text)

    def text(self):
        return " ".join(" ".join(self.parts).split())[:2400]


class SearchResults(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.results, self.current = [], None

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "a" and "result__a" in values.get("class", "").split():
            self.current = {"href": values.get("href", ""), "title": ""}

    def handle_data(self, data):
        if self.current:
            self.current["title"] += data

    def handle_endtag(self, tag):
        if tag == "a" and self.current is not None:
            self.results.append(self.current)
            self.current = None


def wiki_json(fetcher, parameters):
    response = fetcher.fetch("https://es.wikipedia.org/w/api.php?" + urlencode({"action": "query", "format": "json", **parameters}),
                             allowed_media=("application/json",))
    try:
        document = json.loads(response["text"])
        if not isinstance(document, dict) or "error" in document:
            raise ValueError()
        return document
    except (ValueError, RecursionError):
        raise WebError("invalid_search_response") from None


def wiki_lookup(query, seconds, cancel=None, fetcher=None):
    fetcher = fetcher or Fetcher(time.monotonic() + seconds, cancel=cancel)
    try:
        result = wiki_json(fetcher, {"list": "search", "srsearch": query, "srlimit": 3})
        entries = result["query"]["search"]
        if not isinstance(entries, list):
            raise ValueError()
        found, read, failures = [], [], []
        for entry in entries[:3]:
            title, page = entry["title"], entry["pageid"]
            if not isinstance(title, str) or len(title) > 256 or type(page) is not int or page < 1:
                raise ValueError()
            link = "https://es.wikipedia.org/wiki/" + quote(title.replace(" ", "_"), safe="")
            from datetime import datetime, timezone
            fetched = datetime.now(timezone.utc).isoformat()
            found.append({"url": link, "title": title, "status": "found", 'date': None, 'fetched_at': fetched})
            if len(found) > 2:
                continue
            try:
                extracts = wiki_json(fetcher, {"prop": "extracts", "exintro": 1, "explaintext": 1, "pageids": page})
                data = extracts["query"]["pages"][str(page)]
                text = data["extract"]
                if data.get("title") != title or not isinstance(text, str) or not text.strip():
                    raise ValueError()
                read.append({"url": link, "title": title, "status": "read", "text": text[:2400],
                             "method": "mediawiki_intro_extract", 'date': None, 'fetched_at': datetime.now(timezone.utc).isoformat(),
                             'truncated': len(text) > 2400})
            except (WebError, KeyError, ValueError, TypeError):
                failures.append("page_extract_failed")
        return {"found": found, "read": read, "errors": failures,
                "error": None if read else "Búsqueda enciclopédica sin fuentes legibles."}
    except (KeyError, TypeError, ValueError) as error:
        raise WebError(str(error) if isinstance(error, WebError) else "invalid_search_response") from None


def lookup(query, url=None, seconds=20, cancel=None, backend=None):
    if not isinstance(query, str) or len(query) > 240 or not query.strip():
        raise WebError("invalid_query")
    if type(seconds) not in (int, float) or not 1 <= seconds <= 20:
        raise WebError("invalid_timeout")
    backend = backend or os.getenv("JARVIS_SEARCH_BACKEND", "wikipedia")
    if backend == 'searxng':
        from jarvis.tools.general import general_lookup
        return general_lookup(query, url, time.monotonic() + seconds, cancel)
    if url is None and backend == "wikipedia":
        return wiki_lookup(query, seconds, cancel)
    if backend not in ("wikipedia", "duckduckgo-html"):
        raise WebError("unknown_search_backend")
    fetcher = Fetcher(time.monotonic() + seconds, cancel=cancel)
    found, read, failures = [], [], []
    if url is None:
        response = fetcher.fetch("https://html.duckduckgo.com/html/?" + urlencode({"q": query, "kp": "-2"}))
        parser = SearchResults()
        parser.feed(response["text"])
        if not parser.results:
            raise WebError("search_unavailable_or_no_results")
        for entry in parser.results[:3]:
            try:
                link = urljoin("https://html.duckduckgo.com/", entry["href"])
                parts = urlsplit(link)
                if parts.hostname in ("duckduckgo.com", "html.duckduckgo.com"):
                    link = parse_qs(parts.query).get("uddg", [""])[0]
                parsed, host = valid_url(link)
                resolve_public(host, fetcher.deadline)
                if not any(item["url"] == link for item in found):
                    found.append({"url": link, "title": entry["title"].strip()[:200], "status": "found"})
            except WebError:
                failures.append("blocked_or_invalid_result")
    else:
        valid_url(url)
        found = [{"url": url, "title": url, "status": "requested"}]
    for source in found[:2]:
        try:
            page = fetcher.fetch(source["url"])
            if page["media"] == "text/plain":
                text = " ".join(page["text"].split())[:2400]
            else:
                parser = PageText()
                parser.feed(page["text"])
                text = parser.text()
            if not text:
                raise WebError("empty_page")
            read.append({"url": page["url"], "title": source["title"], "status": "read", "text": text})
        except WebError as error:
            failures.append(str(error))
    if not found or not read:
        return {"found": [] if url else found, "read": [], "errors": failures or ["no_readable_sources"],
                "error": "No se pudo leer ninguna fuente; no hay conclusiones verificadas de internet."}
    return {"found": found, "read": read, "errors": failures, "error": None}
