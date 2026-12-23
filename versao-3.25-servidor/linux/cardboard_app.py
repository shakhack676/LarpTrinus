"""Linux Cardboard server entry point."""
import argparse
import os
from pathlib import Path
import time
from types import SimpleNamespace

from linux_input import Motion, UInput, local_addresses
from cardboard import CardboardServer
from cardboard_config import load
from hmd_feed import HmdFeed
from input_gate import InputGate
from mouse_config import load as load_mouse


class Dry:
    def move(self,x,y):
        if x or y: print('motion',x,y,flush=True)
    def button(self,code,down): print('button',code,down,flush=True)
    def close(self): pass


def hmd_feed():
    runtime=os.environ.get('XDG_RUNTIME_DIR')
    if not runtime: return None
    try:
        folder=Path(runtime)/'larp-trinus'
        folder.mkdir(mode=0o700,exist_ok=True)
        st=folder.lstat()
        if folder.is_symlink() or st.st_uid!=os.getuid() or st.st_mode & 0o077:
            return None
        return HmdFeed(folder)
    except OSError: return None


def main():
    parser=argparse.ArgumentParser(description='Larp Trinus · servidor Cardboard')
    parser.add_argument('--headless',action='store_true')
    parser.add_argument('--dry-run',action='store_true')
    parser.add_argument('--enable-tracking',action='store_true')
    parser.add_argument('--source',choices=['test','x11','wayland'],default='test')
    args=parser.parse_args()
    device=InputGate(Dry if args.dry_run else UInput)
    hmd=hmd_feed()
    mouse=load_mouse()
    motion=Motion(mouse['scale'],mouse['recenter_on_pause'])
    motion.invert_y=mouse['invert_y']
    motion.invert_x=mouse['invert_x']
    motion.smoothing=mouse['smoothing']/100
    motion.source=mouse['source']
    motion.invert_x=mouse['invert_x']
    motion.smoothing=mouse['smoothing']/100
    motion.source=mouse['source']
    receiver=SimpleNamespace(motion=motion,enabled=False,multiplier=1.,hmd=hmd,seen=0.)
    try:
        if args.headless:
            receiver.enabled=args.enable_tracking
            if receiver.enabled: device.enable()
            opts=dict(source=args.source,size='1280x720',fps=60,quality=8,width=960,layout='flat',mouse=mouse)
            server=CardboardServer(opts,input_target=(receiver,device),**load())
            print('Servidor Cardboard aguardando conexão',flush=True)
            try:
                while True:
                    time.sleep(.01)
            finally: server.close()
        else:
            from ui import run_ui
            run_ui(receiver,None,hmd,None,device,None,SimpleNamespace(dry_run=args.dry_run),local_addresses)
    except KeyboardInterrupt: pass
    finally:
        if hmd and hmd.enabled: hmd.reset()
        device.close()


if __name__=='__main__': main()
