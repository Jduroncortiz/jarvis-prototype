"""Real local TCP/HTTP, with only the pinned transport mapped to loopback."""
from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import socket
import socketserver
import ssl
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from jarvis.tools import web
from jarvis.tools.service import Handler


BUDGET = 0.45
# Windows/Linux scheduling and cleanup allowance, NOT a fresh network timeout.
TOLERANCE = 0.35
DRIP_INTERVAL = 0.02  # Much shorter than socket inactivity timeout.
FIXTURES = Path(__file__).parent / "fixtures"


class SlowHTTP(socketserver.StreamRequestHandler):
    def handle(self):
        self.server.accepted.append(self.request)
        self.request.settimeout(.2)
        try:
            if self.server.stall_connect or self.server.stall_tls:
                while not self.server.stopping.is_set():
                    try:
                        if not self.request.recv(4096):
                            return
                    except TimeoutError:
                        continue
                return
            first = self.rfile.readline(8192)
            path = first.split()[1].decode()
            while self.rfile.readline(8192).strip():
                pass
            if path == "/redirect":
                self.request.sendall(b"HTTP/1.1 302 Found\r\nLocation: /slow-headers\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            elif path == "/slow-headers":
                self.request.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nX-Slow: ")
                self.drip(b"x" * 150 + b"\r\nContent-Length: 2\r\n\r\nok")
            elif path == "/slow-body":
                self.request.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 150\r\nConnection: close\r\n\r\n")
                self.drip(b"x" * 150)
            elif path == "/slow-chunk":
                self.request.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n")
                # read1 itself blocks parsing this line; progress must not reset deadline.
                self.drip(b"0" * 150 + b"1\r\nx\r\n0\r\n\r\n")
            else:
                self.request.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok")
        except (OSError, IndexError):
            pass

    def drip(self, data):
        for byte in data:
            if self.server.stopping.wait(DRIP_INTERVAL):
                return
            self.request.sendall(bytes([byte]))


class ControlledServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = False

    def __init__(self, stall_connect=False, stall_tls=False, tls=False):
        super().__init__(("127.0.0.1", 0), SlowHTTP)
        self.stall_connect, self.stall_tls = stall_connect, stall_tls
        self.stopping = threading.Event()
        self.accepted, self.workers = [], []
        self.tls_context = None
        if tls:
            self.tls_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            self.tls_context.load_cert_chain(FIXTURES / "web-deadline-cert.pem", FIXTURES / "web-deadline-key.pem")

    def get_request(self):
        sock, address = super().get_request()
        if self.tls_context is not None:
            sock.settimeout(1)
            try:
                sock = self.tls_context.wrap_socket(sock, server_side=True)
            except OSError:
                sock.close()
                raise
        return sock, address

    def process_request_thread(self, *args):
        self.workers.append(threading.current_thread())
        super().process_request_thread(*args)


@contextmanager
def transport(stall_connect=False, stall_tls=False, peer="1.1.1.1", tls=False):
    server = ControlledServer(stall_connect, stall_tls, tls)
    worker = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .02})
    worker.start()
    sockets, guards, addresses = [], [], []
    class MappedSocket(socket.socket):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            sockets.append(self)

        def connect(self, address):
            addresses.append(address)
            super().connect(server.server_address)
            if stall_connect:
                self.recv(1)  # Controlled blocking connect phase, interrupted by shutdown.

        def getpeername(self):
            return (peer, 80)  # Transport mapping only; production peer validation still runs.

    socket_api = SimpleNamespace(socket=MappedSocket, AF_INET=socket.AF_INET,
                                 AF_INET6=socket.AF_INET6, SOCK_STREAM=socket.SOCK_STREAM,
                                 SHUT_RDWR=socket.SHUT_RDWR)
    original_guard = web.NetworkDeadline
    def guard(deadline):
        result = original_guard(deadline)
        guards.append(result)
        return result
    try:
        with patch.object(web, "socket", socket_api), \
             patch.object(web, "resolve_public", return_value=["1.1.1.1"]), \
             patch.object(web, "NetworkDeadline", side_effect=guard):
            yield SimpleNamespace(server=server, sockets=sockets, guards=guards, addresses=addresses)
    finally:
        server.stopping.set()
        server.shutdown()
        server.server_close()  # Non-daemon request workers are joined.
        worker.join(1)
        if worker.is_alive() or any(t.is_alive() for t in server.workers):
            raise AssertionError("Controlled server worker abandoned")


class WebDeadlineTest(unittest.TestCase):
    def assert_released(self, fixture):
        for guard in fixture.guards:
            self.assertTrue(guard.closed)
            self.assertFalse(guard.timer.is_alive())
            self.assertTrue(all(sock.fileno() == -1 for sock in guard.sockets))
        self.assertTrue(all(sock.fileno() == -1 for sock in fixture.sockets))
        self.assertFalse(any(t.name == "jarvis-web-deadline" for t in threading.enumerate()))
        # Peers notice EOF/reset on their next drip; wait only within cleanup tolerance.
        for worker in fixture.server.workers:
            worker.join(TOLERANCE)
            self.assertFalse(worker.is_alive())
        self.assertTrue(all(sock.fileno() == -1 for sock in fixture.server.accepted))

    def assert_aborted(self, fixture, path, scheme="http"):
        started = time.monotonic()
        with self.assertRaisesRegex(web.WebError, "^web_timeout$"):
            web.Fetcher(started + BUDGET).fetch(f"{scheme}://example.test{path}")
        elapsed = time.monotonic() - started
        self.assertGreaterEqual(elapsed, BUDGET - .03)
        self.assertLessEqual(elapsed, BUDGET + TOLERANCE)
        self.assertTrue(fixture.guards[-1].expired.is_set())
        self.assert_released(fixture)
        return elapsed

    def test_slow_headers_absolute_deadline_and_recovery(self):
        with transport() as fixture:
            self.assert_aborted(fixture, "/slow-headers")
            self.assertEqual(web.Fetcher().fetch("http://example.test/fast")["text"], "ok")
            self.assertTrue(all(address == ("1.1.1.1", 80) for address in fixture.addresses))
            self.assert_released(fixture)

    def test_slow_body_absolute_deadline_and_recovery(self):
        with transport() as fixture:
            self.assert_aborted(fixture, "/slow-body")
            self.assertEqual(web.Fetcher().fetch("http://example.test/fast")["text"], "ok")
            self.assert_released(fixture)

    def test_slow_chunk_metadata_cannot_hold_read1_past_deadline(self):
        with transport() as fixture:
            self.assert_aborted(fixture, "/slow-chunk")

    def test_buffered_chunk_parser_enforces_deadline_with_delayed_watchdog(self):
        original = web.NetworkDeadline._wait_deadline
        def delayed(guard):
            guard.stopping.wait(.6)
            original(guard)
        with transport() as fixture, patch.object(web.NetworkDeadline, '_wait_deadline', delayed):
            self.assert_aborted(fixture, '/slow-chunk')
            self.assertEqual(web.Fetcher().fetch('http://example.test/fast')['text'], 'ok')
            self.assert_released(fixture)

    def test_watchdog_wait_uses_absolute_time_when_worker_is_scheduled(self):
        guard = web.NetworkDeadline(10)
        with patch.object(web.time, 'monotonic', return_value=9.75), \
             patch.object(guard.stopping, 'wait', return_value=True) as wait:
            guard._wait_deadline()
        wait.assert_called_once_with(.25)

    def test_deadline_capped_socket_timeout_wins_watchdog_race(self):
        guard = web.NetworkDeadline(10)
        source = Mock()
        source.readinto.side_effect = TimeoutError('controlled socket expiry')
        sock = Mock()
        reader = web.DeadlineReader(source, sock, guard)
        try:
            # The socket's deadline-capped wait expires before the watchdog or
            # monotonic clock reports expiry (OS timer precision/scheduling).
            with patch.object(web.time, 'monotonic', return_value=9.75):
                with self.assertRaisesRegex(web.WebError, '^web_timeout$'):
                    reader.readinto(bytearray(8))
            sock.settimeout.assert_called_once_with(.25)
            self.assertTrue(guard.expired.is_set())
        finally:
            reader.close()
            guard.close()

    def test_inactivity_timeout_does_not_expire_total_deadline(self):
        guard = web.NetworkDeadline(10)
        source = Mock()
        source.readinto.side_effect = TimeoutError('controlled inactivity')
        sock = Mock()
        reader = web.DeadlineReader(source, sock, guard)
        try:
            with patch.object(web.time, 'monotonic', return_value=1):
                with self.assertRaisesRegex(TimeoutError, 'controlled inactivity'):
                    reader.readinto(bytearray(8))
            sock.settimeout.assert_called_once_with(3)
            self.assertFalse(guard.expired.is_set())
        finally:
            reader.close()
            guard.close()

    def test_https_slow_headers_and_buffered_body_are_interruptible(self):
        original_context = ssl.create_default_context
        def context():
            return original_context(cafile=FIXTURES / "web-deadline-cert.pem")
        for path in ("/slow-headers", "/slow-body", "/slow-chunk"):
            with self.subTest(path=path), transport(tls=True) as fixture, \
                 patch.object(web.ssl, "create_default_context", side_effect=context):
                self.assert_aborted(fixture, path, "https")
                self.assertEqual(web.Fetcher().fetch("https://example.test/fast")["text"], "ok")
                self.assert_released(fixture)

    def test_https_rejects_untrusted_certificate(self):
        with transport(tls=True) as fixture:
            with self.assertRaisesRegex(web.WebError, "network_failed_or_timeout"):
                web.Fetcher().fetch("https://example.test/fast")
            self.assert_released(fixture)

    def test_https_rejects_wrong_hostname_even_with_trusted_test_ca(self):
        original_context = ssl.create_default_context
        with transport(tls=True) as fixture, patch.object(web.ssl, "create_default_context",
                side_effect=lambda: original_context(cafile=FIXTURES / "web-deadline-cert.pem")):
            with self.assertRaisesRegex(web.WebError, "network_failed_or_timeout"):
                web.Fetcher().fetch("https://wrong.test/fast")
            self.assert_released(fixture)

    def test_failed_watchdog_start_closes_without_launching_network(self):
        timer_type = threading.Timer
        class FailedTimer(timer_type):
            def start(self):
                raise RuntimeError("controlled thread limit")
        with transport() as fixture, patch.object(web.threading, "Timer", FailedTimer):
            with self.assertRaisesRegex(web.WebError, "deadline_worker_unavailable"):
                web.Fetcher().fetch("http://example.test/fast")
            self.assertEqual(fixture.addresses, [])
            self.assert_released(fixture)

    def test_watchdog_full_budget_is_not_three_second_inactivity_limit(self):
        with transport() as fixture:
            started = time.monotonic()
            # Windows can round each 20 ms drip upward; this successful transfer
            # intentionally has a generous total budget, independent of idle3 s.
            page = web.Fetcher(started + 10).fetch("http://example.test/slow-headers")
            self.assertGreater(time.monotonic() - started, 3)
            self.assertEqual(page["text"], "ok")
            self.assertFalse(fixture.guards[0].expired.is_set())
            self.assert_released(fixture)

    def test_redirect_does_not_reset_total_budget(self):
        with transport() as fixture:
            self.assert_aborted(fixture, "/redirect")
            self.assertEqual(len(fixture.guards), 2)

    def test_connect_phase_is_interruptible(self):
        with transport(stall_connect=True) as fixture:
            self.assert_aborted(fixture, "/fast")

    def test_stalled_tls_deadline_preserves_certificate_verification(self):
        original_context = ssl.create_default_context
        contexts = []
        def context():
            result = original_context()
            contexts.append(result)
            return result
        with transport(stall_tls=True) as fixture, patch.object(web.ssl, "create_default_context", side_effect=context):
            self.assert_aborted(fixture, "/fast", "https")
            self.assertTrue(contexts[0].check_hostname)
            self.assertEqual(contexts[0].verify_mode, ssl.CERT_REQUIRED)
            self.assertEqual(fixture.addresses, [("1.1.1.1", 443)])

    def test_peer_validation_not_disabled_by_deadline(self):
        with transport(peer="127.0.0.1") as fixture:
            with self.assertRaisesRegex(web.WebError, "blocked_peer"):
                web.Fetcher().fetch("http://example.test/fast")
            self.assert_released(fixture)

    def test_tools_slot_available_for_second_query_after_client_disconnect(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.daemon_threads = False
        server.key, server.slot = "a" * 48, threading.Lock()
        worker = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .02})
        worker.start()
        try:
            with transport() as fixture:
                client = HTTPConnection(*server.server_address, timeout=3)
                started = time.monotonic()
                client.request("POST", "/query", json.dumps({"query": "prueba", "url": "http://example.test/slow-headers", "seconds": 1}),
                               {"X-Jarvis-Key": server.key})
                # Client goes away, but the tool must still abort and release its slot.
                client.close()
                deadline = started + 1 + TOLERANCE
                while not server.slot.locked() and time.monotonic() < started + .2:
                    time.sleep(.005)
                self.assertTrue(server.slot.locked())
                while server.slot.locked() and time.monotonic() < deadline:
                    time.sleep(.005)
                self.assertFalse(server.slot.locked())
                self.assertLessEqual(time.monotonic() - started, 1 + TOLERANCE)
                client = HTTPConnection(*server.server_address, timeout=3)
                try:
                    client.request("POST", "/query", json.dumps({"query": "prueba", "url": "http://example.test/fast", "seconds": 1}),
                                   {"X-Jarvis-Key": server.key})
                    response = client.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(json.loads(response.read())["read"][0]["text"], "ok")
                finally:
                    client.close()
                self.assert_released(fixture)
        finally:
            server.shutdown()
            server.server_close()
            worker.join(1)
            self.assertFalse(worker.is_alive())
