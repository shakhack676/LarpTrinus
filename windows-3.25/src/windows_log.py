"""Local FFmpeg error log, rotated without changing system settings."""
import os
from pathlib import Path

def log_path():
    return Path(os.environ.get('LOCALAPPDATA',str(Path.home()/'AppData/Local')))/'LarpTrinus'/'ffmpeg.log'

def open_log():
    p=log_path()
    p.parent.mkdir(parents=True,exist_ok=True)
    if p.exists() and p.stat().st_size>1024*1024:
        try: p.replace(p.with_suffix('.previous.log'))
        except OSError: pass
    return p.open('ab',buffering=0)
