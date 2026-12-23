"""Linux gamepad discovery and optional, non-exclusive Larp-only shortcuts."""
import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile
import time

# Linux input event codes. Names describe physical positions.
BUTTONS={'Sul':0x130,'Leste':0x131,'Norte':0x133,'Oeste':0x134,
         'L1':0x136,'R1':0x137,'L2':0x138,'R2':0x139,
         'Select':0x13a,'Start':0x13b,'L3':0x13d,'R3':0x13e,
         'Joystick 1':0x120,'Joystick 2':0x121,
         'Direcional cima':0x220,'Direcional baixo':0x221,'Direcional esquerda':0x222,'Direcional direita':0x223}
DEFAULT={'recenter':'L1','toggle':'R1'}
EVENT=struct.Struct('@llHHi')
WORD=struct.calcsize('L')*8

def bitset(text):
    return sum(int(word,16) << (i*WORD) for i,word in enumerate(reversed(text.split())))

def scan(sysroot=Path('/sys/class/input'), devroot=Path('/dev/input')):
    devices=[]
    for event in sorted(Path(sysroot).glob('event*')):
        try:
            device=event/'device'
            bits=bitset((device/'capabilities/key').read_text())
            name=(device/'name').read_text().strip()
            joycon=any(s in name.lower() for s in ('joy-con','joycon','joy con'))
            standard=any(bits & (1<<code) for code in (0x130,0x131,0x120,0x121))
            joybuttons=any(bits & (1<<code) for code in (*BUTTONS.values(),))
            if not standard and not (joycon and joybuttons): continue
            ids=[]
            for part in ('bustype','vendor','product','version'):
                try: ids.append((device/'id'/part).read_text().strip())
                except OSError: ids.append('')
            ident=hashlib.sha256(('|'.join(ids+[name])).encode()).hexdigest()[:24]
            devices.append(dict(id=ident,name=name or 'Controle',path=str(Path(devroot)/event.name)))
        except (OSError,ValueError): continue
    return devices

def validate(data):
    if not isinstance(data,dict): raise ValueError('Mapa inválido')
    result={k:data.get(k,v) for k,v in DEFAULT.items()}
    if any(v not in BUTTONS and v!='Desativado' for v in result.values()):
        raise ValueError('Botão inválido')
    if result['recenter']==result['toggle'] and result['recenter']!='Desativado':
        raise ValueError('Use botões diferentes')
    return result

def config():
    return Path(os.environ.get('XDG_CONFIG_HOME',str(Path.home()/'.config')))/'larp-trinus/controllers.json'

def load():
    try:
        raw=json.loads(config().read_text())
        return {str(k):validate(v) for k,v in raw.items()}
    except (OSError,ValueError,TypeError,AttributeError): return {}

def save(ident,mapping):
    data=load(); data[ident]=validate(mapping)
    p=config();p.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=p.parent)
    try:
        with os.fdopen(fd,'w') as f: json.dump(data,f,ensure_ascii=False,indent=2)
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def action(event,mapping):
    _,_,typ,code,value=event
    if typ!=1 or value!=1: return None  # no releases or auto-repeat
    return next((k for k,v in mapping.items() if v in BUTTONS and BUTTONS[v]==code),None)

class FocusReader:
    """Never grabs, writes or injects. Close immediately when focus is lost."""
    def __init__(self):
        self.fd=None; self.path=None; self.error=''; self.tail=b''; self.retry_at=0
    def close(self):
        if self.fd is not None: os.close(self.fd)
        self.fd=None;self.path=None;self.tail=b''
    def poll(self,path,focused,mapping):
        if not focused or not path:
            self.close();self.error='';return []
        if self.path!=path:
            if self.error and time.monotonic()<self.retry_at: return []
            self.close()
            try:
                self.fd=os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_CLOEXEC)
                self.path=path;self.error=''
            except OSError as exc:
                self.error='Leitura local indisponível: '+str(exc)
                self.retry_at=time.monotonic()+2
                return []
        found=[]
        try:
            for _ in range(4):
                try: chunk=os.read(self.fd,EVENT.size*32)
                except BlockingIOError: break
                if not chunk: raise OSError('Controle desconectado')
                self.tail+=chunk
                while len(self.tail)>=EVENT.size:
                    event=EVENT.unpack(self.tail[:EVENT.size]);self.tail=self.tail[EVENT.size:]
                    selected=action(event,mapping)
                    if selected: found.append(selected)
        except OSError as exc:
            self.close();self.error=str(exc);self.retry_at=time.monotonic()+2
        return found
