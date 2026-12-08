"""Manage the private NetAudio daemon independently of the audio sources."""
import logging
import os
from pathlib import Path
import select
import subprocess
import threading

EXECUTABLE = Path('/opt/netaudio/netaudio/bin/netaudio-daemon')
LOG = logging.getLogger('nexus.netaudio')
CONFIG = """[daemon]
event_journal_path = "events.sqlite"
level_history_path = "levels.sqlite"
shure_memory_path = "shure-devices.json"
"""


class NetAudioService:
    def __init__(self, directory, executable=EXECUTABLE):
        self.directory = directory
        self.executable = executable
        self.port = 0
        self.stopping = threading.Event()
        self.thread = threading.Thread(target=self._run, name='netaudio', daemon=True)

    def start(self):
        self.thread.start()

    def stop(self):
        self.stopping.set()
        self.thread.join(timeout=9)

    def _run(self):
        while not self.stopping.is_set():
            process = None
            try:
                self.directory.mkdir(parents=True, exist_ok=True)
                config = self.directory / 'config.toml'
                config.write_text(CONFIG, encoding='utf-8')
                process = subprocess.Popen(
                    [str(self.executable), '--private', '--port', '0', '--config', str(config)],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    env={**os.environ, 'RUST_LOG': 'warn'},
                )
                startup_deadline = 30
                for _ in range(startup_deadline):
                    if self.stopping.is_set():
                        return
                    if select.select([process.stdout], [], [], 1)[0]:
                        address = os.read(process.stdout.fileno(), 128).decode('ascii').strip()
                        host, _, port = address.partition(':')
                        if host != '127.0.0.1' or not port.isdecimal() or not 1 <= int(port) <= 65535:
                            raise ValueError('invalid private listener announcement')
                        self.port = int(port)
                        break
                else:
                    raise TimeoutError('private listener startup timed out')
                LOG.info('NetAudio discovery available on the local interface')
                while not self.stopping.wait(1):
                    if process.poll() is not None:
                        LOG.warning('NetAudio exited with status %s', process.returncode)
                        break
            except (OSError, ValueError) as error:
                LOG.warning('NetAudio unavailable: %s', error)
            finally:
                self.port = 0
                if process is not None:
                    self._close(process)
            self.stopping.wait(10)

    @staticmethod
    def _close(process):
        # The private daemon shuts down when its owner closes stdin.
        process.stdin.close()
        process.stdout.close()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
