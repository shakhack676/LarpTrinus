"""User-initiated OpenVR registration and extended-display configuration."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

def config_path():
    return Path(os.environ.get('XDG_CONFIG_HOME', str(Path.home()/'.config'))) / 'larp-trinus/openvr.conf'

def validate_bounds(values):
    x,y,w,h,ipd=values
    if not (0<=x<=32768 and 0<=y<=32768 and 640<=w<=8192 and w%2==0 and 360<=h<=4320 and .05<=ipd<=.08):
        raise ValueError('Área ou IPD inválido')
    return x,y,w,h,ipd

def save_bounds(values):
    values=validate_bounds(values)
    p=config_path()
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(' '.join(map(str,values)),encoding='utf-8')
    return values

def load_bounds():
    try:
        x,y,w,h,ipd=config_path().read_text().split()
        return validate_bounds((int(x),int(y),int(w),int(h),float(ipd)))
    except (OSError,ValueError): return 0,0,1920,1080,.064

def register(tool, remove=False):
    dest=Path(os.environ.get('XDG_DATA_HOME',str(Path.home()/'.local/share')))/'larp-trinus/openvr-v3'
    if remove:
        subprocess.run([tool,'removedriver',str(dest)],check=True,timeout=30)
        return
    src=Path(__file__).parent/'openvr-driver'
    if not dest.exists():
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copytree(src,dest)
    elif not (dest/'driver.vrdrivermanifest').exists():
        raise FileExistsError('Destino existente preservado: '+str(dest))
    else:
        # Registration is explicit. Replace only our managed driver files atomically.
        import json, tempfile
        if json.loads((dest/'driver.vrdrivermanifest').read_text()).get('name') != 'larptrinus':
            raise FileExistsError('Driver desconhecido preservado: '+str(dest))
        for rel in ('bin/linux64/driver_larptrinus.so', 'resources/input/larp_hand_profile.json'):
            target=dest/rel
            target.parent.mkdir(parents=True,exist_ok=True)
            fd,tmp=tempfile.mkstemp(dir=target.parent)
            os.close(fd)
            try:
                shutil.copy2(src/rel,tmp)
                os.replace(tmp,target)
            finally:
                if os.path.exists(tmp): os.unlink(tmp)
    subprocess.run([tool,'adddriver',str(dest)],check=True,timeout=30)
