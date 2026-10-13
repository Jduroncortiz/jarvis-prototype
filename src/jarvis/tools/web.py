"""Bounded public HTTP reader with DNS pinning and no proxy/environment trust."""
from html.parser import HTMLParser
from http.client import HTTPConnection, HTTPException
import ipaddress
import json
import os
import re
import socket
import ssl
import subprocess
import sys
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


def resolve_public(host, deadline):
    # Killable, fixed DNS helper: no shell and no model-provided commands.
    remaining = min(2, deadline - time.monotonic())
    if remaining <= 0:
        raise WebError("web_timeout")
    try:
        result = subprocess.run([sys.executable, "-c", RESOLVE_CODE, host],
                                capture_output=True, timeout=remaining, check=True)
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


class PinnedConnection(HTTPConnection):
    def __init__(self, host, address, port, timeout, tls):
        super().__init__(host, port, timeout=timeout)
        self.address, self.tls = address, tls

    def connect(self):
        self.sock = socket.create_connection((self.address, self.port), timeout=self.timeout)
        peer = self.sock.getpeername()[0]
        if not public_address(peer) or ipaddress.ip_address(peer) != ipaddress.ip_address(self.address):
            self.sock.close()
            raise WebError("blocked_peer")
        if self.tls:
            try:
                self.sock = ssl.create_default_context().wrap_socket(self.sock, server_hostname=self.host)
            except Exception:
                self.sock.close()
                raise


class Fetcher:
    def __init__(self, deadline=None, requests=6):
        self.deadline = deadline if deadline is not None else time.monotonic() + 20
        self.remaining = requests

    def fetch(self, url, allowed_media=("text/html", "text/plain", "application/xhtml+xml")):
        for hop in range(3):
            parts, host = valid_url(url)
            addresses = resolve_public(host, self.deadline)  # EVERY redirect and fetch.
            if self.remaining <= 0 or time.monotonic() >= self.deadline:
                raise WebError("query_budget_exceeded")
            self.remaining -= 1
            connection = PinnedConnection(host, addresses[0], 443 if parts.scheme == "https" else 80,
                                          min(3, self.deadline - time.monotonic()), parts.scheme == "https")
            try:
                path = quote(parts.path or "/", safe="/%:@!$&'()*+,;=-._~")
                if parts.query:
                    path += "?" + parts.query
                connection.request("GET", path, headers={"User-Agent": "JarvisPrototype/0.1 (https://github.com/Jduroncortiz/jarvis-prototype)", "Accept-Encoding": "identity",
                                                          "Accept": "text/html,text/plain,application/xhtml+xml"})
                active_socket = connection.sock
                response = connection.getresponse()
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
                    remaining = self.deadline - time.monotonic()
                    if remaining <= 0:
                        raise WebError("web_timeout")
                    if active_socket:
                        active_socket.settimeout(min(3, remaining))
                    # read1 does not wait to fill an entire block on a slow peer.
                    chunk = response.read1(8192)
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
                return {"url": url, "media": media, "text": text}
            except (OSError, HTTPException) as error:
                raise WebError("network_failed_or_timeout") from error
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


def wiki_lookup(query, seconds):
    fetcher = Fetcher(time.monotonic() + seconds)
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
            found.append({"url": link, "title": title, "status": "found"})
            if len(found) > 2:
                continue
            try:
                extracts = wiki_json(fetcher, {"prop": "extracts", "exintro": 1, "explaintext": 1, "pageids": page})
                data = extracts["query"]["pages"][str(page)]
                text = data["extract"]
                if data.get("title") != title or not isinstance(text, str) or not text.strip():
                    raise ValueError()
                read.append({"url": link, "title": title, "status": "read", "text": text[:2400],
                             "method": "mediawiki_intro_extract"})
            except (WebError, KeyError, ValueError, TypeError):
                failures.append("page_extract_failed")
        return {"found": found, "read": read, "errors": failures,
                "error": None if read else "Busqueda enciclopedica sin fuentes legibles."}
    except (KeyError, TypeError, ValueError) as error:
        raise WebError(str(error) if isinstance(error, WebError) else "invalid_search_response") from None


def lookup(query, url=None, seconds=20):
    if not isinstance(query, str) or len(query) > 240 or not query.strip():
        raise WebError("invalid_query")
    if type(seconds) not in (int, float) or not 1 <= seconds <= 20:
        raise WebError("invalid_timeout")
    backend = os.getenv("JARVIS_SEARCH_BACKEND", "wikipedia")
    if url is None and backend == "wikipedia":
        return wiki_lookup(query, seconds)
    if backend not in ("wikipedia", "duckduckgo-html"):
        raise WebError("unknown_search_backend")
    fetcher = Fetcher(time.monotonic() + seconds)
    found, read, failures = [], [], []
    if url is None:
        response = fetcher.fetch("https://html.duckduckgo.com/html/?" + urlencode({"q": query}))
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
