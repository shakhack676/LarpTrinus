"""Opt-in X11 focus profiles. No input injection or game process access."""
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import threading

ROBLOX_HELP = (
    'Roblox: em experiências de terceiros, aproxime o zoom até a primeira pessoa '
    'se a experiência permitir. Em projetos próprios, configure '
    'StarterPlayer.CameraMode como LockFirstPerson no Studio. '
    'Nenhum comando externo é configurado automaticamente.'
)

def template(name):
    if name=='Roblox':
        return dict(instance='',cls='',command='',enabled=False,help=ROBLOX_HELP)
    raise ValueError('Modelo desconhecido')

def config():
    return Path(os.environ.get('XDG_CONFIG_HOME',str(Path.home()/'.config')))/'larp-trinus/focus-profiles.json'

def validate(instance,cls,command,enabled=False):
    if not all(isinstance(s,str) and s.strip() and len(s)<=128 and '\0' not in s for s in (instance,cls)):
        raise ValueError('Informe instância e classe X11 exatas')
    try: argv=shlex.split(command)
    except (ValueError,TypeError): raise ValueError('Comando inválido')
    if not argv or not os.path.isabs(argv[0]) or any('\0' in arg for arg in argv):
        raise ValueError('Use caminho absoluto do executável e argumentos separados')
    if type(enabled) is not bool: raise ValueError('Estado inválido')
    return dict(instance=instance,cls=cls,command=command,enabled=enabled)

def load():
    try:
        raw=json.loads(config().read_text())
        return [validate(p['instance'],p['cls'],p['command'],p['enabled']) for p in raw]
    except (OSError,ValueError,TypeError,KeyError): return []

def save(profiles):
    profiles=[validate(p['instance'],p['cls'],p['command'],p['enabled']) for p in profiles]
    if len({(p['instance'],p['cls']) for p in profiles})!=len(profiles):
        raise ValueError('Perfil duplicado')
    p=config();p.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=p.parent)
    try:
        with os.fdopen(fd,'w') as f: json.dump(profiles,f,ensure_ascii=False,indent=2)
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def supported():
    return bool(os.environ.get('DISPLAY')) and not (
        os.environ.get('WAYLAND_DISPLAY') or os.environ.get('XDG_SESSION_TYPE','').lower()=='wayland')

def parse_window(root,window):
    m=re.search(r'=\s*(0x[0-9a-fA-F]+)',root)
    if not m or int(m[1],16)==0: return None
    parts=re.findall(r'"(?:\\.|[^"\\])*"',window)
    if len(parts)!=2: return None
    try: return (m[1],*(json.loads(v) for v in parts))
    except ValueError: return None

def active_window():
    def prop(args):
        return subprocess.run(['xprop','-notype',*args],capture_output=True,text=True,
                              timeout=1,check=True).stdout
    root=prop(['-root','_NET_ACTIVE_WINDOW'])
    m=re.search(r'=\s*(0x[0-9a-fA-F]+)',root)
    if not m or int(m[1],16)==0: return None
    return parse_window(root,prop(['-id',m[1],'WM_CLASS']))

class FocusGate:
    def __init__(self): self.previous=None
    def update(self,window,profiles):
        if window==self.previous: return None
        self.previous=window
        if window is None: return None
        return next((p for p in profiles if p['enabled'] and (p['instance'],p['cls'])==window[1:]),None)

class Monitor:
    def __init__(self):
        self.stop=threading.Event()
        self.thread=None
        self.status='Desativado'
    def start(self):
        if self.thread and self.thread.is_alive(): return
        self.stop.clear()
        self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()
    def run(self):
        gate=FocusGate()
        while not self.stop.is_set():
            profiles=load()
            if not any(p['enabled'] for p in profiles):
                self.status='Nenhum perfil ativo';gate.update(None,profiles)
            elif not supported():
                self.status='Disponível somente em sessão X11';gate.update(None,profiles)
            else:
                try:
                    window=active_window()
                    if window!=gate.previous or self.status in ('Desativado','Nenhum perfil ativo','Disponível somente em sessão X11'):
                        self.status='Monitorando foco X11'
                    profile=gate.update(window,profiles)
                    if profile and not self.stop.is_set():
                        # Recheck immediately before running. Never send keys ourselves.
                        if active_window()==window and profile in load() and not self.stop.is_set():
                            subprocess.run(shlex.split(profile['command']),shell=False,stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=5,check=True,
                                env=dict(os.environ,LARP_X11_WINDOW_ID=window[0]))
                            self.status='Comando do perfil executado'
                except (OSError,subprocess.SubprocessError) as exc:
                    self.status='Falha no monitor ou comando: '+str(exc)
            self.stop.wait(.75)
    def close(self):
        self.stop.set()
