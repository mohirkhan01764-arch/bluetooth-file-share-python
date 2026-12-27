"""Tests for bt_share using a local socketpair (no Bluetooth hardware)."""
import hashlib
import socket
import tempfile
import threading
import unittest
from pathlib import Path

from bt_share import receive_file, send_file, sha256_of


class TransferTest(unittest.TestCase):
    def _roundtrip(self, payload: bytes, name: str = "sample.bin") -> Path:
        tmp = Path(tempfile.mkdtemp())
        src = tmp / name
        src.write_bytes(payload)
        left, right = socket.socketpair()
        result = {}
        def receiver():
            with right:
                result["path"] = receive_file(right, tmp / "out")
        thread = threading.Thread(target=receiver)
        thread.start()
        with left:
            checksum = send_file(left, src)
        thread.join(timeout=10)
        self.assertFalse(thread.is_alive())
        self.assertEqual(checksum, hashlib.sha256(payload).hexdigest())
        self.assertEqual(result["path"].read_bytes(), payload)
        return result["path"]

    def test_small_file(self):
        self._roundtrip(b"hello bluetooth")

    def test_empty_file(self):
        self._roundtrip(b"", "empty.txt")

    def test_large_file_spans_chunks(self):
        self._roundtrip(bytes(range(256)) * 2000, "large.bin")  # ~512 KB

    def test_sha256_of(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.txt"
            path.write_bytes(b"abc")
            self.assertEqual(sha256_of(path), hashlib.sha256(b"abc").hexdigest())


if __name__ == "__main__":
    unittest.main()
