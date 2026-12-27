# bluetooth-file-share-python

Bluetooth file sharing in Python over **RFCOMM**, using only the standard
library (`socket.AF_BLUETOOTH` on Linux). Files are streamed in 64 KB chunks
with a JSON header (`name`, `size`, `sha256`) and verified with SHA-256 on
receipt; the receiver replies `OK`/`FAIL` and deletes corrupt transfers.

## Requirements

- Python 3.10+
- Linux with BlueZ for real Bluetooth (`bluetoothctl`); devices must be paired
  first. No third-party packages - see `requirements.txt`.
- Any OS for the `--tcp` test mode, which runs the identical protocol over TCP.

## Usage

List known/paired devices:

```bash
python bt_share.py discover
```

On the receiving machine:

```bash
python bt_share.py receive --channel 4 --out-dir downloads
```

On the sending machine (use the receiver's Bluetooth MAC address):

```bash
python bt_share.py send photo.jpg --address AA:BB:CC:DD:EE:FF --channel 4
```

Try it without Bluetooth hardware (two terminals):

```bash
python bt_share.py receive --tcp --port 9000
python bt_share.py send photo.jpg --tcp --host 127.0.0.1 --port 9000
```

## Files

| File | Purpose |
| --- | --- |
| `bt_share.py` | Send/receive/discover CLI and transfer protocol |
| `test_bt_share.py` | Unit tests using a local socketpair (no hardware) |
| `.github/workflows/ci.yml` | CI: syntax check + unit tests on push / manual run |

## Tests

```bash
python -m unittest -v
```

## Notes and limitations

- RFCOMM is a serial-style stream: one file per connection, no resume.
- Both peers must agree on the RFCOMM channel (default `4`).
- Pairing/encryption is handled by the OS Bluetooth stack, not this script.
- Received filenames are stripped of directories to prevent path traversal.
