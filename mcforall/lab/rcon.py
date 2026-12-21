"""Console commands for the lab server over RCON, with their answers."""
import fcntl
import socket
import struct
import tempfile
from pathlib import Path


def rcon(port: int, password: str, *commands: str, timeout: float = 30) -> list[str]:
    """One caller at a time: Minecraft keeps one answer for all connections, so two at once lose or swap theirs."""
    with open(Path(tempfile.gettempdir()) / f"mcforall-rcon-{port}.lock", "a") as turn:
        fcntl.flock(turn, fcntl.LOCK_EX)               # also between programs; closing the file ends the turn
        return _rcon(port, password, *commands, timeout=timeout)


def _rcon(port: int, password: str, *commands: str, timeout: float) -> list[str]:
    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as s:
        def send(id, kind, text):
            body = struct.pack("<ii", id, kind) + text.encode() + b"\0\0"
            s.sendall(struct.pack("<i", len(body)) + body)

        def exactly(n):
            data = b""
            while len(data) < n:
                part = s.recv(n - len(data))
                if not part:
                    raise ConnectionError("the server closed the connection")
                data += part
            return data

        def receive():
            body = exactly(struct.unpack("<i", exactly(4))[0])
            return struct.unpack("<i", body[:4])[0], body[8:-2].decode(errors="replace")

        send(1, 3, password)
        if receive()[0] != 1:
            raise ConnectionError("wrong RCON password")
        out = []
        for i, command in enumerate(commands, 2):
            send(i, 2, command)
            out.append(receive()[1])
        return out
