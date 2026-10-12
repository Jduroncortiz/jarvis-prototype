"""Fixed-destination TCP ingress; only this container joins the ingress bridge."""
import asyncio
import os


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


async def main():
    host = os.environ["JARVIS_RELAY_TARGET_HOST"]
    port = int(os.environ["JARVIS_RELAY_TARGET_PORT"])
    if not host or not 1 <= port <= 65535:
        raise ValueError("Destino del relay invalido.")
    server = await asyncio.start_server(lambda r, w: relay(r, w, host, port), "0.0.0.0", 8080)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
