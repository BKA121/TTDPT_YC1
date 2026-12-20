"""Server RTSP tự viết: quản lý phiên và chuyển tiếp gói RTP/RTCP, không giải mã hay nén lại."""

from __future__ import annotations

import json
import logging
import re
import secrets
import socket
import socketserver
import threading
import time
from urllib.parse import unquote, urlsplit

from backend.streaming.protocol import (
    NAME_PATTERN,
    Message,
    build_message,
    parse_client_ports,
    read_message,
)

log = logging.getLogger("rtsp")

METHODS = "OPTIONS, ANNOUNCE, DESCRIBE, SETUP, RECORD, PLAY, GET_PARAMETER, TEARDOWN"
PUBLISHER_IDLE_SEC = 10.0  # người phát ngừng gửi RTP quá lâu thì coi như đã mất
UDP_BUFFER = 4 * 1024 * 1024
TRACK_NAMES = {"32": "video MPEG-1", "14": "audio MPEG-1 Layer II"}


def open_udp_pair() -> tuple[socket.socket, socket.socket]:
    """Mở cặp cổng liền nhau: cổng chẵn cho RTP, cổng lẻ kế tiếp cho RTCP."""
    for _ in range(100):
        rtp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        rtcp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            rtp.bind(("0.0.0.0", 0))
            port = rtp.getsockname()[1]
            if port % 2:
                raise OSError("cổng lẻ")
            rtcp.bind(("0.0.0.0", port + 1))
        except OSError:
            rtp.close()
            rtcp.close()
            continue
        for sock in (rtp, rtcp):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, UDP_BUFFER)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, UDP_BUFFER)
        return rtp, rtcp
    raise OSError("Không tìm được cặp cổng UDP trống.")


class Source:
    """Một nguồn đang được một client phát đẩy lên."""

    def __init__(self, name: str, owner_ip: str, sdp: str) -> None:
        self.name = name
        self.owner_ip = owner_ip
        self.media = [line.split() for line in sdp.splitlines() if line.startswith("m=")]
        self.sdp = sdp
        self.live = False  # chỉ True sau RECORD
        self.started = time.monotonic()
        self.last_packet = time.monotonic()
        self.packets = 0
        self.viewers: set[Session] = set()

    def describe(self) -> str:
        """SDP gửi cho người xem: bỏ địa chỉ/cổng của người phát, đặt control cho từng track."""
        lines = ["v=0", "o=- 0 0 IN IP4 0.0.0.0", f"s={self.name}", "c=IN IP4 0.0.0.0", "t=0 0",
                 "a=control:*"]
        track = -1
        for line in self.sdp.splitlines():
            if line.startswith("m="):
                track += 1
                parts = line.split()
                parts[1] = "0"
                lines.append(" ".join(parts))
                lines.append(f"a=control:streamid={track}")
            elif track >= 0 and line.startswith(("a=rtpmap", "a=fmtp", "b=", "a=framerate")):
                lines.append(line)
        return "\r\n".join(lines) + "\r\n"


class Session:
    """Trạng thái của một kết nối TCP (một người phát hoặc một người xem)."""

    def __init__(self, ip: str) -> None:
        self.id = secrets.token_hex(8)
        self.ip = ip
        self.source: Source | None = None
        self.publisher = False
        self.playing = False
        # track -> (cặp socket của server, cặp cổng của client)
        self.tracks: dict[int, tuple[tuple[socket.socket, socket.socket], tuple[int, int]]] = {}
        self.connection: socket.socket | None = None


class RtspError(Exception):
    def __init__(self, code: int, reason: str) -> None:
        super().__init__(reason)
        self.code, self.reason = code, reason


class RtspServer(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, address: tuple[str, int]) -> None:
        super().__init__(address, RtspHandler)
        self.lock = threading.RLock()
        self.sources: dict[str, Source] = {}
        self._stopping = threading.Event()
        threading.Thread(target=self._watch_publishers, daemon=True).start()

    # ---------- Danh sách và vòng đời ----------

    def list_sources(self) -> list[dict]:
        with self.lock:
            return [
                {
                    "name": source.name,
                    "publisher_ip": source.owner_ip,
                    "tracks": [TRACK_NAMES.get(m[-1], f"payload {m[-1]}") for m in source.media],
                    "viewers": len(source.viewers),
                    "uptime_sec": round(time.monotonic() - source.started, 1),
                    "packets": source.packets,
                }
                for source in self.sources.values()
                if source.live
            ]

    def close_session(self, session: Session) -> None:
        with self.lock:
            source = session.source
            session.playing = False
            session.source = None
            if source is not None:
                if session.publisher:
                    if self.sources.get(source.name) is source:
                        del self.sources[source.name]
                    log.info("Nguồn '%s' đã dừng", source.name)
                    for viewer in list(source.viewers):
                        self._disconnect(viewer)
                    source.viewers.clear()
                elif session in source.viewers:
                    source.viewers.discard(session)
                    log.info("%s ngừng xem '%s'", session.ip, source.name)
            tracks, session.tracks = session.tracks, {}
        for sockets, _ in tracks.values():
            for sock in sockets:
                sock.close()

    @staticmethod
    def _disconnect(session: Session) -> None:
        session.playing = False
        if session.connection is not None:
            try:
                session.connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def _watch_publishers(self) -> None:
        while not self._stopping.wait(1.0):
            now = time.monotonic()
            with self.lock:
                stale = [s for s in self.sources.values() if s.live and now - s.last_packet > PUBLISHER_IDLE_SEC]
                for source in stale:
                    log.info("Nguồn '%s' không còn gửi dữ liệu", source.name)
                    del self.sources[source.name]
                    for viewer in list(source.viewers):
                        self._disconnect(viewer)

    def shutdown_all(self) -> None:
        self._stopping.set()
        self.server_close()

    # ---------- Chuyển tiếp ----------

    def relay(self, source: Source, track: int, channel: int, sock: socket.socket) -> None:
        """Nhận gói từ người phát và chép nguyên vẹn cho mọi người đang xem. channel: 0=RTP, 1=RTCP."""
        while sock.fileno() != -1:
            try:
                packet, address = sock.recvfrom(65535)
            except OSError:
                # Windows báo lỗi 10054 nếu gói trước đó tới cổng đã đóng: bỏ qua và nhận tiếp.
                time.sleep(0.01)
                continue
            if address[0] != source.owner_ip:
                continue
            with self.lock:
                source.last_packet = time.monotonic()
                source.packets += 1
                targets = [
                    (viewer.tracks[track][0][channel], (viewer.ip, viewer.tracks[track][1][channel]))
                    for viewer in source.viewers
                    if viewer.playing and track in viewer.tracks
                ]
            for out, target in targets:
                try:
                    out.sendto(packet, target)
                except OSError:
                    pass


class RtspHandler(socketserver.StreamRequestHandler):
    server: RtspServer

    def handle(self) -> None:
        session = Session(self.client_address[0])
        session.connection = self.connection
        try:
            while True:
                request = read_message(self.rfile)
                if request is None:
                    break
                if not self._dispatch(session, request):
                    break
        except (OSError, ValueError):
            pass
        finally:
            self.server.close_session(session)

    def _reply(self, request: Message, code: int, reason: str, headers: dict[str, str] | None = None,
               body: bytes = b"") -> None:
        all_headers = {"CSeq": request.headers.get("cseq", "0"), **(headers or {})}
        self.wfile.write(build_message(f"RTSP/1.0 {code} {reason}", all_headers, body))

    def _dispatch(self, session: Session, request: Message) -> bool:
        """Xử lý một yêu cầu; trả False nếu cần đóng kết nối."""
        parts = request.start_line.split()
        if len(parts) != 3:
            return False
        method, url, _ = parts
        path = unquote(urlsplit(url).path).strip("/")
        log.debug("%s %s %s", session.ip, method, url)
        handler = getattr(self, f"_do_{method.lower()}", None)
        if handler is None:
            self._reply(request, 501, "Not Implemented", {"Public": METHODS})
            return True
        try:
            handler(session, request, url, path)
        except RtspError as error:
            self._reply(request, error.code, error.reason)
        return method != "TEARDOWN"

    def _do_options(self, session: Session, request: Message, url: str, path: str) -> None:
        self._reply(request, 200, "OK", {"Public": METHODS})

    def _do_get_parameter(self, session: Session, request: Message, url: str, path: str) -> None:
        # Quy ước của hệ thống này: GET_PARAMETER trên gốc "/" trả danh sách nguồn đang phát.
        if path:
            self._reply(request, 200, "OK", {"Session": session.id})
            return
        body = json.dumps({"sources": self.server.list_sources()}).encode("utf-8")
        self._reply(request, 200, "OK", {"Content-Type": "application/json"}, body)

    def _do_announce(self, session: Session, request: Message, url: str, path: str) -> None:
        if not re.fullmatch(NAME_PATTERN, path):
            raise RtspError(400, "Bad Request")
        source = Source(path, session.ip, request.body.decode("utf-8", errors="replace"))
        if not source.media:
            raise RtspError(400, "Bad Request")
        with self.server.lock:
            if path in self.server.sources or session.source is not None:
                raise RtspError(403, "Forbidden")
            self.server.sources[path] = source
            session.source, session.publisher = source, True
        log.info("%s đăng ký nguồn '%s' (%d track)", session.ip, path, len(source.media))
        self._reply(request, 200, "OK")

    def _do_describe(self, session: Session, request: Message, url: str, path: str) -> None:
        with self.server.lock:
            source = self.server.sources.get(path)
            if source is None or not source.live:
                raise RtspError(404, "Not Found")
            sdp = source.describe().encode("utf-8")
        headers = {"Content-Type": "application/sdp", "Content-Base": url.rstrip("/") + "/"}
        self._reply(request, 200, "OK", headers, sdp)

    def _do_setup(self, session: Session, request: Message, url: str, path: str) -> None:
        match = re.fullmatch(rf"({NAME_PATTERN})/streamid=(\d)", path)
        if not match:
            raise RtspError(404, "Not Found")
        name, track = match.group(1), int(match.group(2))
        transport = request.headers.get("transport", "")
        client_ports = parse_client_ports(transport)
        if client_ports is None:
            raise RtspError(461, "Unsupported Transport")
        with self.server.lock:
            source = self.server.sources.get(name)
            if source is None or track >= len(source.media) or track in session.tracks:
                raise RtspError(404, "Not Found")
            if session.publisher and session.source is not source:
                raise RtspError(403, "Forbidden")
            if not session.publisher and not source.live:
                raise RtspError(404, "Not Found")
            session.source = source
            sockets = open_udp_pair()
            session.tracks[track] = (sockets, client_ports)
        if session.publisher:
            for channel, sock in enumerate(sockets):
                threading.Thread(
                    target=self.server.relay, args=(source, track, channel, sock), daemon=True
                ).start()
        server_port = sockets[0].getsockname()[1]
        reply = (f"RTP/AVP/UDP;unicast;client_port={client_ports[0]}-{client_ports[1]};"
                 f"server_port={server_port}-{server_port + 1}")
        if session.publisher:
            reply += ";mode=record"
        self._reply(request, 200, "OK", {"Transport": reply, "Session": f"{session.id};timeout=60"})

    def _require_session(self, session: Session, request: Message, publisher: bool) -> Source:
        if request.headers.get("session", "").split(";")[0] != session.id:
            raise RtspError(454, "Session Not Found")
        if session.source is None or session.publisher != publisher or not session.tracks:
            raise RtspError(455, "Method Not Valid in This State")
        return session.source

    def _do_record(self, session: Session, request: Message, url: str, path: str) -> None:
        with self.server.lock:
            source = self._require_session(session, request, publisher=True)
            source.live, source.last_packet = True, time.monotonic()
        log.info("%s bắt đầu phát '%s'", session.ip, source.name)
        self._reply(request, 200, "OK", {"Session": session.id})

    def _do_play(self, session: Session, request: Message, url: str, path: str) -> None:
        with self.server.lock:
            source = self._require_session(session, request, publisher=False)
            if self.server.sources.get(source.name) is not source:
                raise RtspError(404, "Not Found")
        self._reply(request, 200, "OK", {"Session": session.id, "Range": "npt=now-"})
        with self.server.lock:
            session.playing = True
            source.viewers.add(session)
        log.info("%s bắt đầu xem '%s'", session.ip, source.name)

    def _do_teardown(self, session: Session, request: Message, url: str, path: str) -> None:
        self._reply(request, 200, "OK", {"Session": session.id})
