"""Hidden Tk UI smoke test; no network, capture or real input."""
import os
from pathlib import Path
import sys
import tempfile
import time
import traceback
import tkinter as tk
from tkinter import messagebox

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import windows_app as app

class FakeServer:
    def __init__(self,*args,**kwargs):
        self.state='Aguardando conexão';self.error='';self.sensor_state='Aguardando sensores'
    def mouse_diagnostics(self): return {'packets':0,'events':0}
    def close(self): pass

class FakeInput:
    def move(self,*args): pass
    def button(self,*args): pass
    def close(self): pass

app.CardboardServer=FakeServer
app.WindowsInput=FakeInput
app.monitors=lambda:[(0,0,1920,1080)]
app.ffmpeg_path=lambda:'ffmpeg'
errors=[]
original_init=tk.Tk.__init__
def hidden(self,*a,**kw):
    original_init(self,*a,**kw);self.withdraw()
tk.Tk.__init__=hidden
def callback_error(self,typ,value,tb): errors.append("".join(traceback.format_exception(typ,value,tb)))
tk.Tk.report_callback_exception=callback_error
def fail(*a,**kw): raise AssertionError(str(a))
messagebox.showerror=fail
def children(w):
    for c in w.winfo_children():
        yield c
        yield from children(c)
original_loop=tk.Tk.mainloop
def smoke_loop(self,*a,**kw):
    def run():
        try:
            def button(text):
                return next(w for w in children(self) if isinstance(w,tk.Button) and w.cget('text')==text)
            for name in ('Vídeo','Rastreamento','Rede','Ajuda','Início'): button(name).invoke()
            button('Iniciar servidor').invoke()
            check=next(w for w in children(self) if isinstance(w,tk.Checkbutton) and w.cget('text')=='Ativar controle do mouse')
            check.invoke();check.invoke()
            button('Parar servidor').invoke()
        except BaseException: errors.append(traceback.format_exc())
        self.after(400,lambda:self.tk.call(self.protocol('WM_DELETE_WINDOW')))
    self.after(100,run)
    return original_loop(self,*a,**kw)
tk.Tk.mainloop=smoke_loop
with tempfile.TemporaryDirectory() as folder:
    os.environ['LOCALAPPDATA']=folder
    sys.argv=['windows_app.py']
    app.main()
if errors:
    print(errors[0]);raise SystemExit(1)
print('Interface oculta, navegação e controles simulados OK')
