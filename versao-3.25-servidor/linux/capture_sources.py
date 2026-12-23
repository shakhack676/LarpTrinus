"""X11 source geometry, queried only when the user requests it."""
import re
import subprocess
import os

LABELS={'steamvr':'SteamVR · display estendido','x11':'X11 · área manual',
        'x11-window':'X11 · janela','x11-desktop':'X11 · área de trabalho','x11-monitor':'X11 · monitor',
        'wayland':'Portal Wayland · monitor','wayland-window':'Portal Wayland · janela',
        'test':'Padrão de teste'}
def code(label):
    return next((k for k,v in LABELS.items() if v==label),label)

def available(source,env=None):
    env=os.environ if env is None else env
    if source.startswith('x11') or source=='steamvr':
        return bool(env.get('DISPLAY'))
    if source.startswith('wayland'):
        return bool(env.get('WAYLAND_DISPLAY') or env.get('XDG_SESSION_TYPE')=='wayland')
    return source=='test'

def monitors(text):
    result=[]
    for line in text.splitlines():
        m=re.match(r'\s*\d+:\s+[+*]*(\S+)\s+(\d+)/\d+x(\d+)/\d+([+-]\d+)([+-]\d+)',line)
        if m:
            name,w,h,x,y=m.groups()
            result.append((name,int(w),int(h),int(x),int(y)))
    return result

def desktop(text):
    m=re.search(r'current\s+(\d+)\s+x\s+(\d+)',text)
    if not m: raise ValueError('Área de trabalho X11 indisponível')
    return int(m[1]),int(m[2]),0,0

def query_monitors():
    return monitors(subprocess.run(['xrandr','--listmonitors'],capture_output=True,text=True,
                                   timeout=3,check=True).stdout)

def query_desktop():
    return desktop(subprocess.run(['xrandr','--current'],capture_output=True,text=True,
                                  timeout=3,check=True).stdout)

def geometry(w,h,x,y):
    if not (10<=w<=9999 and 10<=h<=9999 and x>=0 and y>=0):
        raise ValueError('Geometria X11 não suportada')
    return f'{w}x{h}',(x,y)

def window_size(window_id):
    if not isinstance(window_id,int) or not 0<window_id<=0xffffffff:
        raise ValueError('Janela X11 inválida')
    info=subprocess.run(['xwininfo','-id',hex(window_id)],capture_output=True,text=True,
                        timeout=3,check=True,env=dict(os.environ,LC_ALL='C')).stdout
    w=re.search(r'^\s*Width:\s*(\d+)',info,re.M)
    h=re.search(r'^\s*Height:\s*(\d+)',info,re.M)
    if not w or not h: raise ValueError('Dimensões da janela indisponíveis')
    width,height=int(w[1]),int(h[1])
    if not (10<=width<=9999 and 10<=height<=9999):
        raise ValueError('Dimensões da janela não suportadas')
    return f'{width}x{height}'

def query_windows():
    env=dict(os.environ,LC_ALL='C')
    root=subprocess.run(['xprop','-root','_NET_CLIENT_LIST'],capture_output=True,text=True,
                        timeout=3,check=True,env=env).stdout
    ids=dict.fromkeys(int(s,16) for s in re.findall(r'0x[0-9a-fA-F]+',root))
    result={}
    for wid in list(ids)[:200]:
        try:
            prop=subprocess.run(['xprop','-id',hex(wid),'-notype','_NET_WM_NAME','WM_NAME'],
                                capture_output=True,text=True,timeout=1,check=True,env=env).stdout
            m=re.search(r'^_NET_WM_NAME[^=]*=\s*"([^"]+)"',prop,re.M) or re.search(r'^WM_NAME[^=]*=\s*"([^"]+)"',prop,re.M)
            if m: result[f'{m[1][:60]} · {hex(wid)}']=wid
        except (OSError,subprocess.SubprocessError): continue
    return result
