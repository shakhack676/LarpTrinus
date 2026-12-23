"""Local GPU discovery and actual FFmpeg encoder probes."""
import os
from pathlib import Path
import subprocess
import sys

ENCODERS=('h264_nvenc','h264_amf','h264_qsv','libx264')

def system_gpus():
    if sys.platform == 'win32':
        try:
            p=subprocess.run(['powershell','-NoProfile','-NonInteractive','-Command',
                '(Get-CimInstance Win32_VideoController).Name'],capture_output=True,text=True,timeout=15)
            return p.stdout.strip().splitlines() or ['GPU não identificada']
        except (OSError,subprocess.TimeoutExpired): return ['GPU não identificada']
    names={'0x10de':'NVIDIA','0x1002':'AMD','0x8086':'Intel'}
    result=[]
    for p in Path('/sys/class/drm').glob('card[0-9]*/device/vendor'):
        try:
            vendor=p.read_text().strip()
            result.append(p.parents[1].name+' · '+names.get(vendor,vendor))
        except OSError: pass
    return result or ['GPU não identificada']

def probe():
    result={}
    for encoder in ENCODERS:
        try:
            p=subprocess.run(['ffmpeg','-nostdin','-hide_banner','-loglevel','error',
                '-f','lavfi','-i','color=size=640x360:rate=15','-frames:v','1',
                '-pix_fmt','yuv420p','-c:v',encoder,'-f','null','-'],
                capture_output=True,timeout=12)
            result[encoder]=(p.returncode==0, p.stderr.decode(errors='replace')[-350:])
        except (OSError,subprocess.TimeoutExpired) as e: result[encoder]=(False,str(e))
    return result

def choose(results, requested='auto'):
    if requested in ENCODERS and results.get(requested,(False,''))[0]: return requested
    for encoder in ENCODERS:
        if results.get(encoder,(False,''))[0]: return encoder
    raise RuntimeError('Nenhum encoder H.264 disponível. Instale FFmpeg com libx264.')

def encoder_args(encoder,mbps,fps):
    rate=f'{mbps}M'
    args=['-c:v',encoder,'-pix_fmt','yuv420p','-b:v',rate,'-maxrate',rate,
          '-bufsize',f'{max(1,mbps//2)}M','-g',str(fps),'-bf','0']
    if encoder=='h264_nvenc': args+=['-preset','p1','-tune','ll']
    elif encoder=='libx264': args+=['-preset','ultrafast','-tune','zerolatency','-x264-params','repeat-headers=1']
    elif encoder=='h264_qsv': args+=['-preset','veryfast']
    return args+['-bsf:v','h264_metadata=aud=insert','-f','h264','pipe:1']

class Adaptive:
    """Conservative controller based on observed blocking socket writes and encoder frame cadence."""
    def __init__(self, width=960, fps=30, mbps=6):
        self.maximum=(width,fps,mbps)
        self.level=0
        self.bad=self.good=0
        self.last=None
        self.send_ewma=0.
        self.frame_ewma=0.
    def values(self):
        w,f,b=self.maximum
        factor=(1.,.8,.65,.5)[self.level]
        return max(320,int(w*factor)//32*32),max(5,int(f*factor)),max(1,round(b*factor))
    def observe(self, send_seconds, interval):
        self.send_ewma=.8*self.send_ewma+.2*send_seconds
        self.frame_ewma=.8*self.frame_ewma+.2*interval
        target=1/self.values()[1]
        bad=self.send_ewma > target*.65 or self.frame_ewma > target*1.8
        if bad: self.bad+=1; self.good=0
        else: self.good+=1; self.bad=0
        old=self.level
        if self.bad>=12 and self.level<3: self.level+=1; self.bad=0
        if self.good>=150 and self.level>0: self.level-=1; self.good=0
        return self.level!=old
