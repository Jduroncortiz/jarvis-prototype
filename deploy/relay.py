"""Fixed-destination TCP ingress; only this container joins the ingress bridge."""
import asyncio
import os
import ssl


async def relay(reader, writer, host, port, deadline=135):
    upstream = None
    tasks = []
    try:
        peer_reader, upstream = await asyncio.wait_for(asyncio.open_connection(host, port), 2)
        async def pump(source, destination):
            while block := await source.read(65536):
                destination.write(block)
                await destination.drain()
            if destination.can_write_eof():
                destination.write_eof()
                await destination.drain()
            elif destination is writer:
                # TLS has no write_eof. Upstream EOF must close the client side,
                # not retain the other pump until the 135-second relay deadline.
                destination.close()
        tasks = [asyncio.create_task(pump(reader, upstream)), asyncio.create_task(pump(peer_reader, writer))]
        done, pending = await asyncio.wait(tasks, timeout=deadline, return_when=asyncio.FIRST_EXCEPTION)
        for task in done:
            task.result()
    except (OSError, asyncio.TimeoutError):
        pass
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        for stream in (upstream, writer):
            if stream:
                stream.close()
                try:
                    await stream.wait_closed()
                except OSError:
                    pass


def tls_context(certificate, key):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(certificate, key)
    return context


async def main():
    host = os.environ["JARVIS_RELAY_TARGET_HOST"]
    port = int(os.environ["JARVIS_RELAY_TARGET_PORT"])
    if not host or not 1 <= port <= 65535:
        raise ValueError("Destino del relay invalido.")
    servers = [await asyncio.start_server(lambda r, w: relay(r, w, host, port), "0.0.0.0", 8080)]
    certificate = os.getenv("JARVIS_TLS_CERT")
    if certificate:
        context = tls_context(certificate, os.environ["JARVIS_TLS_KEY"])
        servers.append(await asyncio.start_server(lambda r, w: relay(r, w, host, port), "0.0.0.0", 8443,
                                                  ssl=context, ssl_handshake_timeout=5, ssl_shutdown_timeout=3))
    try:
        await asyncio.gather(*(server.serve_forever() for server in servers))
    finally:
        for server in servers:
            server.close()
        await asyncio.gather(*(server.wait_closed() for server in servers))


if __name__ == "__main__":
    asyncio.run(main())
