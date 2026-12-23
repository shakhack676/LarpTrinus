"""X11 compositor detection and local appearance preferences."""
import ctypes
import ctypes.util
import json
import os
import tempfile
from pathlib import Path

def compositing_available():
    if not os.environ.get('DISPLAY'): return False
    try:
        lib=ctypes.CDLL(ctypes.util.find_library('X11') or 'libX11.so.6')
        ptr=ctypes.c_void_p
        lib.XOpenDisplay.argtypes=[ctypes.c_char_p]; lib.XOpenDisplay.restype=ptr
        lib.XDefaultScreen.argtypes=[ptr]; lib.XDefaultScreen.restype=ctypes.c_int
        lib.XInternAtom.argtypes=[ptr,ctypes.c_char_p,ctypes.c_int]; lib.XInternAtom.restype=ctypes.c_ulong
        lib.XGetSelectionOwner.argtypes=[ptr,ctypes.c_ulong]; lib.XGetSelectionOwner.restype=ctypes.c_ulong
        lib.XCloseDisplay.argtypes=[ptr]
        display=lib.XOpenDisplay(None)
        if not display: return False
        try:
            screen=lib.XDefaultScreen(display)
            atom=lib.XInternAtom(display,f'_NET_WM_CM_S{screen}'.encode(),0)
            return bool(lib.XGetSelectionOwner(display,atom))
        finally: lib.XCloseDisplay(display)
    except (OSError,AttributeError): return False

def path():
    return Path(os.environ.get('XDG_CONFIG_HOME',str(Path.home()/'.config')))/'larp-trinus/appearance.json'

def load():
    try:
        value=float(json.loads(path().read_text())['opacity'])
        return max(.90,min(1.,value))
    except (OSError,ValueError,TypeError,KeyError): return .96

def settings():
    try:
        data=json.loads(path().read_text(encoding='utf-8'))
        return data if isinstance(data,dict) else {}
    except (OSError,ValueError,TypeError): return {}

def reduced_motion():
    return settings().get('reduce_motion',False) is True

def write_settings(data):
    p=path()
    p.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=p.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f: json.dump(data,f)
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def save(value):
    data=settings()
    data['opacity']=max(.90,min(1.,float(value)))
    write_settings(data)

def save_motion(value):
    data=settings()
    data['reduce_motion']=bool(value)
    write_settings(data)
