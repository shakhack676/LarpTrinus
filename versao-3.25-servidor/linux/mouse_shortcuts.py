"""Opt-in, non-exclusive keyboard shortcuts for mouse conversion on Linux."""
import contextlib
import os
from pathlib import Path
import select
import stat
import struct
import threading

from mouse_config import BUTTONS,KEYS,validate

EVENT=struct.Struct('@llHHi')


def open_keyboard(path):
    real=Path(path).resolve()
    if real.parent!=Path('/dev/input') or not real.name.startswith('event') or not real.name[5:].isdigit():
        raise ValueError('Selecione um dispositivo /dev/input/event*')
    fd=os.open(real,os.O_RDONLY|os.O_NONBLOCK|os.O_CLOEXEC)
    st=os.fstat(fd)
    if not stat.S_ISCHR(st.st_mode) or os.major(st.st_rdev)!=13:
        os.close(fd);raise ValueError('Dispositivo de entrada inválido')
    return fd


class MouseShortcuts:
    def __init__(self,settings,on_pause,on_button,opener=open_keyboard):
        self.settings=validate(settings)
        self.on_pause=on_pause;self.on_button=on_button
        self.stop=threading.Event();self.error='';self.held=False;self.down=False
        self.fd=None
        self.lock=threading.RLock()
        try: self.fd=opener(self.settings['keyboard'])
        except (OSError,ValueError) as exc:
            self.error='Atalhos indisponíveis · '+str(exc);return
        self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()

    def event(self,typ,code,value):
        if typ!=1 or value not in (0,1): return
        with self.lock:
            if code==KEYS[self.settings['pause_key']]:
                if self.held!=bool(value):
                    self.held=bool(value);self.on_pause(self.held)
            elif code==KEYS[self.settings['button_key']] and value==1:
                desired=not self.down
                if self.on_button(BUTTONS[self.settings['button']],desired):
                    self.down=desired

    def release_button(self):
        with self.lock:
            if self.down:
                self.on_button(BUTTONS[self.settings['button']],False)
                self.down=False

    def run(self):
        tail=b''
        try:
            while not self.stop.is_set():
                if not select.select([self.fd],[],[],.2)[0]: continue
                try: chunk=os.read(self.fd,EVENT.size*64)
                except BlockingIOError: continue
                if not chunk: raise OSError('Teclado desconectado')
                tail+=chunk
                while len(tail)>=EVENT.size:
                    _,_,typ,code,value=EVENT.unpack_from(tail);tail=tail[EVENT.size:]
                    self.event(typ,code,value)
        except (OSError,ValueError) as exc: self.error='Atalhos interrompidos · '+str(exc)
        finally:
            if self.held: self.on_pause(False);self.held=False
            self.release_button()
            with contextlib.suppress(OSError): os.close(self.fd)
            self.fd=None

    def close(self):
        self.stop.set()
        if hasattr(self,'thread'): self.thread.join(1)
