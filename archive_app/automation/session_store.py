"""Authenticated browser state is encrypted, outside the business database."""
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from cryptography.fernet import Fernet, InvalidToken


def private_write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with NamedTemporaryFile(dir=path.parent, prefix='.session-', delete=False) as stream:
        staged = Path(stream.name)
        try:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
            if os.name != 'nt':
                staged.chmod(0o600)
            staged.replace(path)
        finally:
            staged.unlink(missing_ok=True)


class SessionStore:
    def __init__(self, directory):
        self.folder = directory / '平台加密会话'
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        if os.name != 'nt':
            self.folder.chmod(0o700)
        self.key_file = self.folder / '.key'

    def cipher(self):
        if not self.key_file.exists():
            key = Fernet.generate_key()
            try:
                fd = os.open(self.key_file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            except FileExistsError:
                pass
            else:
                with os.fdopen(fd, 'wb') as stream:
                    stream.write(key)
                    stream.flush()
                    os.fsync(stream.fileno())
        return Fernet(self.key_file.read_bytes())

    def save(self, platform, state):
        payload = json.dumps(state, ensure_ascii=False).encode()
        private_write(self.folder / (platform + '.bin'), self.cipher().encrypt(payload))

    def load(self, platform):
        path = self.folder / (platform + '.bin')
        if not path.is_file():
            return None
        try:
            return json.loads(self.cipher().decrypt(path.read_bytes()))
        except (InvalidToken, ValueError):
            raise ValueError('本地加密会话不可读取，请重新登录。') from None

    def forget(self, platform):
        (self.folder / (platform + '.bin')).unlink(missing_ok=True)
