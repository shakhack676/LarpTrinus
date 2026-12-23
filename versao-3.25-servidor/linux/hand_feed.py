"""Local, short-lived hand poses for the optional OpenVR controller driver."""
import os
from pathlib import Path
import tempfile
import time

class HandFeed:
    def __init__(self, folder):
        self.folder = Path(folder)

    def update(self, side, x=0., y=0., depth=0., trigger=False, grip=False, valid=True):
        if side not in (0, 1):
            return
        path = self.folder / ('hand-left.txt' if side == 0 else 'hand-right.txt')
        # Camera coordinates are approximate; the driver transforms them from head space.
        values = (time.monotonic_ns(), int(valid), x * depth * .65,
                  y * depth * .45, -depth, int(trigger), int(grip))
        try:
            fd, tmp = tempfile.mkstemp(dir=self.folder)
            try:
                with os.fdopen(fd, 'w') as stream:
                    stream.write(' '.join(map(str, values)))
                os.replace(tmp, path)
            finally:
                if os.path.exists(tmp):
                    os.unlink(tmp)
        except OSError:
            pass

    def packet(self, kind, x, y, depth):
        if kind in (18, 19):
            self.update(kind - 18, valid=False)
        elif 10 <= kind <= 17:
            flags = kind - 10
            self.update(flags & 1, x, y, depth, bool(flags & 2), bool(flags & 4))
