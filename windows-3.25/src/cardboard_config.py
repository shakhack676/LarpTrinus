"""Optional Cardboard LAN settings, independent of system Wi-Fi configuration."""
import ipaddress
import json
import os
from pathlib import Path
import tempfile

DEFAULT = dict(phone='', discovery_port=7777, video_port=7777, sensor_port=5555)

def validate(value):
    if not isinstance(value,dict): raise ValueError('Configuração Cardboard inválida')
    result = {k:value.get(k,v) for k,v in DEFAULT.items()}
    phone = result['phone']
    if not isinstance(phone,str): raise ValueError('IP inválido')
    phone = phone.strip()
    if phone:
        ip = ipaddress.IPv4Address(phone)
        if not (ip.is_private or ip.is_loopback) or ip.is_multicast or ip.is_unspecified:
            raise ValueError('Use o IPv4 privado do celular')
    result['phone'] = phone
    for k in ('discovery_port','video_port','sensor_port'):
        if type(result[k]) is not int or not 1024 <= result[k] <= 65535:
            raise ValueError('Portas devem estar entre 1024 e 65535')
    if result['video_port'] == result['sensor_port']:
        raise ValueError('As portas TCP de vídeo e sensor devem ser diferentes')
    return result

def path():
    return Path(os.environ.get('LOCALAPPDATA',str(Path.home()/'AppData/Local'))) / 'larp-trinus/cardboard.json'

def load():
    try: return validate(json.loads(path().read_text()))
    except (OSError,ValueError,TypeError): return DEFAULT.copy()

def save(value):
    value=validate(value)
    p=path(); p.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=p.parent)
    try:
        with os.fdopen(fd,'w') as f: json.dump(value,f,indent=2)
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
    return value
