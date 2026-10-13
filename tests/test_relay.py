import asyncio
import importlib.util
from pathlib import Path
import unittest
import ssl

spec = importlib.util.spec_from_file_location("relay", Path(__file__).parents[1] / "deploy/relay.py")
relay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(relay)


class RelayTest(unittest.IsolatedAsyncioTestCase):
    async def test_tls_relay_trusted_certificate_and_cleanup(self):
        fixtures = Path(__file__).parent / "fixtures"
        context = relay.tls_context(fixtures / "web-deadline-cert.pem", fixtures / "web-deadline-key.pem")
        self.assertEqual(context.minimum_version, ssl.TLSVersion.TLSv1_2)
        workers = set()
        async def upstream(reader, writer):
            await reader.readuntil(b"\r\n\r\n")
            writer.write(b"HTTP/1.0 200 OK\r\nContent-Length: 2\r\n\r\nok")
            await writer.drain()
            writer.close()
            await writer.wait_closed()
        target = await asyncio.start_server(upstream, "127.0.0.1", 0)
        async def proxy_worker(reader, writer):
            task = asyncio.current_task()
            workers.add(task)
            try:
                await relay.relay(reader, writer, "127.0.0.1", target.sockets[0].getsockname()[1])
            finally:
                workers.remove(task)
        proxy = await asyncio.start_server(proxy_worker, "127.0.0.1", 0, ssl=context, ssl_handshake_timeout=1)
        client = ssl.create_default_context(cafile=str(fixtures / "web-deadline-cert.pem"))
        try:
            reader, writer = await asyncio.open_connection("127.0.0.1", proxy.sockets[0].getsockname()[1],
                                                          ssl=client, server_hostname="example.test")
            writer.write(b"GET /health HTTP/1.0\r\nHost: jarvis.home\r\n\r\n")
            await writer.drain()
            self.assertTrue((await asyncio.wait_for(reader.read(), 2)).endswith(b"ok"))
            writer.close()
            await writer.wait_closed()
            for _ in range(100):
                if not workers:
                    break
                await asyncio.sleep(.01)
            self.assertFalse(workers)
        finally:
            proxy.close()
            target.close()
            await proxy.wait_closed()
            await target.wait_closed()

    async def test_half_closed_request_still_receives_response(self):
        async def upstream(reader, writer):
            payload = await reader.read()
            writer.write(payload.upper())
            await writer.drain()
            writer.close()
            await writer.wait_closed()
        target = await asyncio.start_server(upstream, "127.0.0.1", 0)
        proxy = await asyncio.start_server(lambda r, w: relay.relay(r, w, "127.0.0.1", target.sockets[0].getsockname()[1]),
                                          "127.0.0.1", 0)
        try:
            reader, writer = await asyncio.open_connection("127.0.0.1", proxy.sockets[0].getsockname()[1])
            writer.write(b"hola")
            await writer.drain()
            writer.write_eof()
            self.assertEqual(await asyncio.wait_for(reader.read(), 2), b"HOLA")
            writer.close()
            await writer.wait_closed()
        finally:
            proxy.close()
            target.close()
            await proxy.wait_closed()
            await target.wait_closed()

    async def test_relays_to_fixed_operator_target(self):
        received = []
        async def upstream(reader, writer):
            received.append(await reader.readuntil(b"\r\n\r\n"))
            writer.write(b"HTTP/1.0 200 OK\r\nContent-Length: 2\r\n\r\nok")
            await writer.drain()
            writer.close()
            await writer.wait_closed()
        target = await asyncio.start_server(upstream, "127.0.0.1", 0)
        proxy = await asyncio.start_server(lambda r, w: relay.relay(r, w, "127.0.0.1", target.sockets[0].getsockname()[1]),
                                          "127.0.0.1", 0)
        try:
            reader, writer = await asyncio.open_connection("127.0.0.1", proxy.sockets[0].getsockname()[1])
            writer.write(b"GET http://untrusted.invalid/health HTTP/1.0\r\n\r\n")
            await writer.drain()
            response = await asyncio.wait_for(reader.read(), 2)
            self.assertTrue(response.endswith(b"ok"))
            self.assertIn(b"untrusted.invalid", received[0])  # Forwarded, never interpreted as a destination.
            writer.close()
            await writer.wait_closed()
        finally:
            proxy.close()
            target.close()
            await proxy.wait_closed()
            await target.wait_closed()
