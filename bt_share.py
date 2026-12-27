"""Bluetooth file sharing over RFCOMM (with a TCP fallback for testing).

Protocol
--------
1. Sender writes one JSON header line: {"name", "size", "sha256"} + "\n".
2. Sender streams the raw file bytes in chunks.
3. Receiver reads exactly ``size`` bytes, verifies SHA-256, then replies
   ``OK <sha256>`` or ``FAIL <reason>``.

On Linux, Python's stdlib ``socket`` supports AF_BLUETOOTH / RFCOMM, so no
third-party dependency is required. Pair devices first (e.g. bluetoothctl),
then use the peer's MAC address. A ``--tcp`` mode runs the identical protocol
over TCP so the transfer logic can be tested without Bluetooth hardware.

Examples
--------
    python bt_share.py receive --channel 4 --out-dir downloads
    python bt_share.py send photo.jpg --address AA:BB:CC:DD:EE:FF --channel 4
    python bt_share.py receive --tcp --port 9000          # test mode
    python bt_share.py send photo.jpg --tcp --host 127.0.0.1 --port 9000
"""
from __future__ import annotations

import argparse
import hashlib
import json
import socket
import subprocess
import sys
from pathlib import Path

CHUNK = 64 * 1024
DEFAULT_CHANNEL = 4


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def _recv_exactly(sock: socket.socket, count: int) -> bytes:
    data = bytearray()
    while len(data) < count:
        block = sock.recv(min(CHUNK, count - len(data)))
        if not block:
            raise ConnectionError("connection closed early")
        data.extend(block)
    return bytes(data)


def _recv_line(sock: socket.socket, limit: int = 8192) -> bytes:
    data = bytearray()
    while not data.endswith(b"\n"):
        byte = sock.recv(1)
        if not byte:
            raise ConnectionError("connection closed before header")
        data.extend(byte)
        if len(data) > limit:
            raise ValueError("header too large")
    return bytes(data)


def send_file(sock: socket.socket, path: Path) -> str:
    """Send one file over an already-connected socket; return its SHA-256."""
    path = Path(path)
    checksum = sha256_of(path)
    header = {"name": path.name, "size": path.stat().st_size, "sha256": checksum}
    sock.sendall((json.dumps(header) + "\n").encode())
    sent = 0
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(CHUNK), b""):
            sock.sendall(block)
            sent += len(block)
            print(f"\rSent {sent}/{header['size']} bytes", end="", flush=True)
    print()
    reply = _recv_line(sock).decode().strip()
    if not reply.startswith("OK"):
        raise RuntimeError(f"receiver rejected file: {reply}")
    return checksum


def receive_file(sock: socket.socket, out_dir: Path) -> Path:
    """Receive one file over a connected socket; verify and return its path."""
    header = json.loads(_recv_line(sock))
    name = Path(header["name"]).name  # strip any directories (path safety)
    size, expected = int(header["size"]), header["sha256"]
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / name
    digest, remaining = hashlib.sha256(), size
    with dest.open("wb") as handle:
        while remaining:
            block = sock.recv(min(CHUNK, remaining))
            if not block:
                raise ConnectionError("connection closed during transfer")
            handle.write(block)
            digest.update(block)
            remaining -= len(block)
    actual = digest.hexdigest()
    if actual != expected:
        dest.unlink(missing_ok=True)
        sock.sendall(b"FAIL sha256-mismatch\n")
        raise ValueError(f"SHA-256 mismatch: expected {expected}, got {actual}")
    sock.sendall(f"OK {actual}\n".encode())
    return dest


def bluetooth_socket() -> socket.socket:
    if not hasattr(socket, "AF_BLUETOOTH"):
        raise RuntimeError("AF_BLUETOOTH unavailable: use Linux, or --tcp test mode")
    return socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM)


def discover() -> str:
    """List paired/known devices via bluetoothctl when available."""
    try:
        out = subprocess.run(["bluetoothctl", "devices"], capture_output=True,
                             text=True, timeout=15, check=False)
        return out.stdout.strip() or "No devices found. Pair one with bluetoothctl first."
    except FileNotFoundError:
        return "bluetoothctl not found (install bluez on Linux)."


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Bluetooth (RFCOMM) file sharing")
    sub = parser.add_subparsers(dest="cmd", required=True)
    send = sub.add_parser("send", help="send a file")
    send.add_argument("file", type=Path)
    send.add_argument("--address", help="peer Bluetooth MAC, e.g. AA:BB:CC:DD:EE:FF")
    recv = sub.add_parser("receive", help="wait for one incoming file")
    recv.add_argument("--out-dir", type=Path, default=Path("downloads"))
    sub.add_parser("discover", help="list known Bluetooth devices")
    for p in (send, recv):
        p.add_argument("--channel", type=int, default=DEFAULT_CHANNEL)
        p.add_argument("--tcp", action="store_true", help="TCP test mode, no Bluetooth")
        p.add_argument("--host", default="127.0.0.1")
        p.add_argument("--port", type=int, default=9000)
    args = parser.parse_args(argv)
    try:
        if args.cmd == "discover":
            print(discover())
        elif args.cmd == "send":
            sock = socket.socket() if args.tcp else bluetooth_socket()
            with sock:
                sock.connect((args.host, args.port) if args.tcp else (args.address, args.channel))
                print("SHA-256:", send_file(sock, args.file))
        else:
            server = socket.socket() if args.tcp else bluetooth_socket()
            with server:
                server.bind((args.host, args.port) if args.tcp else ("", args.channel))
                server.listen(1)
                print("Waiting for a connection... (Ctrl+C to stop)")
                conn, peer = server.accept()
                with conn:
                    print("Connected:", peer)
                    print("Saved:", receive_file(conn, args.out_dir))
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
