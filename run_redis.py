"""Run the development Redis-compatible server in memory on localhost."""

from __future__ import annotations

from fakeredis import TcpFakeServer


def main() -> None:
    server = TcpFakeServer(("127.0.0.1", 6379))
    print("fakeredis TCP server listening on 127.0.0.1:6379", flush=True)
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        print("Stopping fakeredis TCP server", flush=True)
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
