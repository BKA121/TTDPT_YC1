"""Chạy server:  python -m backend.streaming.server [--port 8554]"""

import argparse
import logging
import socket

from backend.streaming.protocol import DEFAULT_PORT
from backend.streaming.server.rtsp import RtspServer


def lan_addresses() -> list[str]:
    try:
        infos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
    except OSError:
        return []
    return sorted({info[4][0] for info in infos if not info[4][0].startswith("127.")})


def main() -> None:
    parser = argparse.ArgumentParser(description="RTSP server MPEG-1")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    server = RtspServer((args.host, args.port))
    logging.info("RTSP server đang chạy ở cổng TCP %s", args.port)
    for address in lan_addresses():
        logging.info("Địa chỉ cho client: %s", address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown_all()


if __name__ == "__main__":
    main()
