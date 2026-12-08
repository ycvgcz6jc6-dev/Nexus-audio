import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from netaudio_service import NetAudioService


def test_private_daemon_announces_port_and_stops_with_nexus(tmp_path):
    daemon = tmp_path / 'daemon'
    daemon.write_text(
        f'#!{sys.executable}\n'
        'import sys\n'
        'assert sys.argv[1:3] == ["--private", "--port"] and sys.argv[3] == "0"\n'
        'print("127.0.0.1:49152", flush=True)\n'
        'sys.stdin.read()\n'
    )
    daemon.chmod(0o755)
    service = NetAudioService(tmp_path / 'state', executable=daemon)
    try:
        service.start()
        deadline = time.monotonic() + 5
        while not service.port and time.monotonic() < deadline:
            time.sleep(.02)
        assert service.port == 49152
        assert 'event_journal_path' in (tmp_path / 'state/config.toml').read_text()
    finally:
        service.stop()
    assert service.port == 0


def test_missing_daemon_leaves_nexus_available(tmp_path):
    service = NetAudioService(tmp_path, executable=tmp_path / 'missing')
    try:
        service.start()
        assert service.port == 0
    finally:
        service.stop()
