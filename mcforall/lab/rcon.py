"""Console commands for the lab server over RCON, with their answers."""
import fcntl
import select
import socket
import struct
import tempfile
from pathlib import Path

_open: dict[tuple, socket.socket] = {}                 # stays open: a test asks thousands of things


def rcon(port: int, password: str, *commands: str, timeout: float = 30) -> list[str]:
    """One caller at a time: Minecraft keeps one answer for all connections, so two at once lose or swap theirs."""
    with open(Path(tempfile.gettempdir()) / f"mcforall-rcon-{port}.lock", "a") as turn:
        fcntl.flock(turn, fcntl.LOCK_EX)               # also between programs; closing the file ends the turn
        return _rcon(port, password, *commands, timeout=timeout)


def _rcon(port: int, password: str, *commands: str, timeout: float) -> list[str]:
    s = _open.pop((port, password), None)
    if s is not None and select.select([s], [], [], 0)[0]:         # nobody asked anything: then it is the end of it
        s.close()
        s = None
    new = s is None
    if new:
        s = socket.create_connection(("127.0.0.1", port), timeout=timeout)
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    s.settimeout(timeout)
    done = False
    try:
        if new:
            _send(s, 1, 3, password)
            if _receive(s)[0] != 1:
                raise ConnectionError("wrong RCON password")
        out = []
        for i, command in enumerate(commands, 2):
            _send(s, i, 2, command)
            out.append(_receive(s)[1])
        done = True
        return out
    finally:
        if done:
            _open[port, password] = s
        else:
            s.close()


def _send(s: socket.socket, id: int, kind: int, text: str) -> None:
    body = struct.pack("<ii", id, kind) + text.encode() + b"\0\0"
    s.sendall(struct.pack("<i", len(body)) + body)


def _exactly(s: socket.socket, n: int) -> bytes:
    data = b""
    while len(data) < n:
        part = s.recv(n - len(data))
        if not part:
            raise ConnectionError("the server closed the connection")
        data += part
    return data


def _receive(s: socket.socket) -> tuple[int, str]:
    body = _exactly(s, struct.unpack("<i", _exactly(s, 4))[0])
    return struct.unpack("<i", body[:4])[0], body[8:-2].decode(errors="replace")
