"""Native Tk/Win32 interface for the experimental Windows Cardboard server."""
import argparse
import json
import os
from pathlib import Path
import queue
import sys
import threading
import time
from types import SimpleNamespace

from cardboard import CardboardServer
import cardboard_config
from hmd_feed import HmdFeed
from input_gate import InputGate
import mouse_config
from pointer_motion import Motion
from windows_capture import monitors, desktop_rect, ffmpeg_path
from windows_input import WindowsInput

BG='#101010'; CARD='#1b1b1b'; FG='#f4f4f4'; MUTED='#bfbfbf'; LINE='#363636'


def data_folder():
    return Path(os.environ.get('LOCALAPPDATA',str(Path.home()/'AppData/Local')))/'LarpTrinus'


def main():
    parser=argparse.ArgumentParser(description='Larp Trinus para Windows')
    parser.add_argument('--self-test',action='store_true')
    parser.add_argument('--ui-smoke',action='store_true',help=argparse.SUPPRESS)
    args=parser.parse_args()
    if args.self_test:
        import ctypes
        print('INPUT:',ctypes.sizeof(__import__('windows_input').Input),'bytes')
        print('FFmpeg:',ffmpeg_path())
        return
    import tkinter as tk
    from tkinter import ttk, messagebox
    try: displays=monitors()
    except OSError: displays=[]
    root=tk.Tk()
    root.title('Larp Trinus · Windows')
    root.configure(bg=BG)
    root.geometry('1000x650')
    root.minsize(820,560)
    style=ttk.Style(root);style.theme_use('clam')
    style.configure('TCombobox',fieldbackground=CARD,background=CARD,foreground=FG)
    style.map('TCombobox',fieldbackground=[('readonly',CARD)],foreground=[('readonly',FG)])

    def label(parent,text='',size=11,color=FG,bold=False):
        return tk.Label(parent,text=text,bg=parent.cget('bg'),fg=color,anchor='w',
                        font=('Segoe UI',size,'bold' if bold else 'normal'),justify='left')
    def button(parent,text,command):
        return tk.Button(parent,text=text,command=command,bg='#303030',fg=FG,
                         activebackground='#484848',activeforeground=FG,relief='flat',
                         padx=15,pady=8,cursor='hand2',font=('Segoe UI',10,'bold'))
    def check(parent,text,var):
        return tk.Checkbutton(parent,text=text,variable=var,bg=parent.cget('bg'),fg=FG,
                              activebackground=parent.cget('bg'),activeforeground=FG,
                              selectcolor=BG,anchor='w',font=('Segoe UI',10))
    def combo(parent,var,values):
        return ttk.Combobox(parent,textvariable=var,values=values,state='readonly',width=30)
    def row(parent,title,widget):
        box=tk.Frame(parent,bg=CARD);box.pack(fill='x',pady=5)
        label(box,title,color=MUTED).pack(side='left')
        widget(box).pack(side='right')

    header=tk.Frame(root,bg=BG,padx=24,pady=16);header.pack(fill='x')
    label(header,'LARP  /  TRINUS',20,bold=True).pack(side='left')
    label(header,'Windows · 3.25 W',10,MUTED).pack(side='right')
    nav=tk.Frame(root,bg=BG,padx=20);nav.pack(fill='x')
    body=tk.Frame(root,bg=BG,padx=24,pady=16);body.pack(fill='both',expand=True)
    pages={}
    for name in ('Início','Vídeo','Rastreamento','Rede','Ajuda'):
        pages[name]=tk.Frame(body,bg=CARD,padx=20,pady=16)
    active=[None];tabs={}
    def show(name):
        for frame in pages.values(): frame.pack_forget()
        pages[name].pack(fill='both',expand=True)
        for key,b in tabs.items(): b.configure(bg='#414141' if key==name else CARD)
        active[0]=name
    for name in pages:
        b=button(nav,name,lambda n=name:show(n));b.pack(side='left',padx=(0,5));tabs[name]=b

    settings=mouse_config.load()
    motion=Motion(settings['scale'],settings['recenter_on_pause'])
    motion.invert_x=settings['invert_x'];motion.invert_y=settings['invert_y']
    motion.smoothing=settings['smoothing']/100;motion.source=settings['source']
    gate=InputGate(WindowsInput)
    folder=data_folder();folder.mkdir(parents=True,exist_ok=True)
    hmd=HmdFeed(folder)
    receiver=SimpleNamespace(motion=motion,enabled=False,multiplier=1.,hmd=hmd)
    server=[None];stopping=[False];results=queue.Queue()
    status=tk.StringVar(root,'Servidor parado')
    detail=tk.StringVar(root,'')
    source=tk.StringVar(root,'Desktop inteiro')
    monitor_names=[f'Monitor {i+1} · {w}×{h} ({x}, {y})' for i,(x,y,w,h) in enumerate(displays)]
    monitor=tk.StringVar(root,monitor_names[0] if monitor_names else '')
    title=tk.StringVar(root,'')
    preset=tk.StringVar(root,'Baixa latência')
    presets={'Lite':(640,15,12),'Baixa latência':(960,30,8),'Game':(1280,60,7),'Personalizado':None}
    width=tk.StringVar(root,'960');fps=tk.StringVar(root,'30');quality=tk.StringVar(root,'8')
    def apply_preset(_=None):
        v=presets[preset.get()]
        if v: width.set(str(v[0]));fps.set(str(v[1]));quality.set(str(v[2]))
    net=cardboard_config.load()
    phone=tk.StringVar(root,net['phone'])
    mouse_on=tk.BooleanVar(root,False)
    scale=tk.StringVar(root,str(settings['scale']))
    smooth=tk.DoubleVar(root,settings['smoothing'])
    invx=tk.BooleanVar(root,settings['invert_x']);invy=tk.BooleanVar(root,settings['invert_y'])
    pose_export=tk.BooleanVar(root,False)
    private=tk.BooleanVar(root,True)
    ips=tk.StringVar(root,'Endereços ocultos')
    def local_ips():
        import socket
        try: return ', '.join(sorted({a[4][0] for a in socket.getaddrinfo(socket.gethostname(),None,socket.AF_INET)}))
        except OSError: return 'IPv4 indisponível'
    def reveal():
        private.set(not private.get());ips.set('Endereços ocultos' if private.get() else local_ips())
    def video_options():
        w,f,q=int(width.get()),int(fps.get()),int(quality.get())
        if not 320<=w<=3840 or not 1<=f<=120 or not 2<=q<=31:
            raise ValueError('Confira largura, FPS e qualidade JPEG.')
        s=source.get()
        opts=dict(width=w,fps=f,quality=q,layout='flat')
        if s=='Desktop inteiro':
            opts.update(source='desktop',rect=desktop_rect(displays))
        elif s=='Monitor':
            if monitor.get() not in monitor_names: raise ValueError('Selecione um monitor.')
            opts.update(source='monitor',rect=displays[monitor_names.index(monitor.get())])
        elif s=='Janela':
            if not title.get().strip(): raise ValueError('Informe o título da janela em Vídeo.')
            opts.update(source='window',title=title.get())
        return opts
    def set_mouse():
        try:
            if mouse_on.get():
                if not server[0]: raise ValueError('Inicie o servidor primeiro.')
                gate.enable();receiver.enabled=True;motion.reset()
            else:
                receiver.enabled=False;gate.disable();motion.reset()
        except (OSError,ValueError) as e:
            mouse_on.set(False);messagebox.showerror('Mouse',str(e),parent=root)
    def stop_mouse():
        mouse_on.set(False);set_mouse()
    def start():
        if server[0] or stopping[0]: return
        try:
            ffmpeg_path()
            opts=video_options()
            cfg=cardboard_config.validate(dict(net,phone=phone.get()))
            opts['mouse']={}
            server[0]=CardboardServer(opts,input_target=(receiver,gate),**cfg)
            status.set('Aguardando conexão')
        except (OSError,ValueError) as e: messagebox.showerror('Servidor',str(e),parent=root)
    def stop():
        if not server[0] or stopping[0]: return
        stop_mouse();hmd.reset();hmd.enabled=False;pose_export.set(False)
        current=server[0];stopping[0]=True;status.set('Encerrando')
        def worker():
            try: current.close()
            finally: results.put('stopped')
        threading.Thread(target=worker,daemon=True).start()
    p=pages['Início']
    label(p,'Sessão Cardboard',18,bold=True).pack(anchor='w')
    label(p,'Servidor local para o Trinus Cardboard no celular.',11,MUTED).pack(anchor='w',pady=(4,16))
    tk.Label(p,textvariable=status,bg=CARD,fg=FG,font=('Segoe UI',14,'bold')).pack(anchor='w')
    tk.Label(p,textvariable=detail,bg=CARD,fg=MUTED,font=('Segoe UI',10),wraplength=700).pack(anchor='w',pady=6)
    controls=tk.Frame(p,bg=CARD);controls.pack(anchor='w',pady=10)
    button(controls,'Iniciar servidor',start).pack(side='left',padx=(0,8))
    button(controls,'Parar servidor',stop).pack(side='left')
    label(p,'Escolha a fonte em Vídeo antes de iniciar a sessão.',10,MUTED).pack(anchor='w',pady=12)
    p=pages['Vídeo']
    label(p,'Transmissão monoscópica',17,bold=True).pack(anchor='w')
    row(p,'Perfil',lambda b:combo(b,preset,tuple(presets)))
    # Bind the existing combobox after creation.
    for child in p.winfo_children():
        for widget in child.winfo_children():
            if isinstance(widget,ttk.Combobox): widget.bind('<<ComboboxSelected>>',apply_preset)
    row(p,'Fonte',lambda b:combo(b,source,('Desktop inteiro','Monitor','Janela')))
    row(p,'Monitor',lambda b:combo(b,monitor,monitor_names))
    row(p,'Título da janela',lambda b:tk.Entry(b,textvariable=title,bg=BG,fg=FG,insertbackground=FG))
    for caption,var in (('Largura de saída',width),('FPS',fps),('Qualidade JPEG (2 melhor, 31 pior)',quality)):
        row(p,caption,lambda b,v=var:tk.Entry(b,textvariable=v,width=12,bg=BG,fg=FG,insertbackground=FG))
    label(p,'Alterações de vídeo são aplicadas na próxima sessão. O cursor do sistema é excluído da captura.',10,MUTED).pack(anchor='w',pady=9)
    p=pages['Rastreamento']
    label(p,'Giroscópio e mouse',17,bold=True).pack(anchor='w')
    mouse_check=check(p,'Ativar controle do mouse',mouse_on);mouse_check.configure(command=set_mouse);mouse_check.pack(anchor='w',pady=5)
    button(p,'Recentralizar posição neutra',motion.reset).pack(anchor='w',pady=5)
    row(p,'Escala · unidades/rad',lambda b:tk.Entry(b,textvariable=scale,width=12,bg=BG,fg=FG,insertbackground=FG))
    tk.Scale(p,from_=0,to=90,orient='horizontal',variable=smooth,bg=CARD,fg=FG,
             highlightthickness=0,label='Suavização (%)').pack(fill='x')
    check(p,'Inverter X',invx).pack(anchor='w');check(p,'Inverter Y',invy).pack(anchor='w')
    def save_mouse():
        try:
            cfg=mouse_config.save(dict(settings,scale=float(scale.get()),smoothing=smooth.get(),
                                       invert_x=invx.get(),invert_y=invy.get(),source='headview'))
            settings.update(cfg);motion.sensitivity=cfg['scale'];motion.smoothing=cfg['smoothing']/100
            motion.invert_x=cfg['invert_x'];motion.invert_y=cfg['invert_y'];motion.reset()
        except (ValueError,OSError) as e: messagebox.showerror('Mouse',str(e),parent=root)
    button(p,'Salvar ajustes',save_mouse).pack(anchor='w',pady=5)
    def toggle_pose():
        if hmd.enabled and not pose_export.get(): hmd.reset()
        hmd.enabled=pose_export.get()
    check_pose=check(p,'Exportar pose local experimental (sem driver SteamVR)',pose_export)
    check_pose.configure(command=toggle_pose);check_pose.pack(anchor='w',pady=5)
    label(p,'O cursor pode responder de forma diferente em jogos que usam entrada bruta.',10,MUTED).pack(anchor='w')
    p=pages['Rede']
    label(p,'Rede local',17,bold=True).pack(anchor='w')
    tk.Label(p,textvariable=ips,bg=CARD,fg=FG).pack(anchor='w',pady=8)
    button(p,'Mostrar / ocultar IPv4',reveal).pack(anchor='w')
    row(p,'IPv4 manual do celular (opcional)',lambda b:tk.Entry(b,textvariable=phone,bg=BG,fg=FG,insertbackground=FG))
    label(p,'Descoberta UDP 7777 · vídeo TCP 7777 · sensores TCP 5555',10,MUTED).pack(anchor='w',pady=10)
    label(p,'PC e celular na mesma rede confiável. O firewall pode solicitar permissão.',10,MUTED).pack(anchor='w')
    p=pages['Ajuda']
    label(p,'Primeiros passos',17,bold=True).pack(anchor='w')
    label(p,'1. Conecte PC e celular à mesma rede Wi-Fi ou LAN.\n2. Instale e abra o Trinus Cardboard oficial.\n3. Escolha o vídeo e clique em Iniciar servidor.\n4. No celular, inicie a conexão Wi-Fi no Trinus.\n5. Quando aparecer conectado, abra Rastreamento para ativar o mouse.\n6. Recentralize com o celular na posição confortável.',11).pack(anchor='w',pady=10)
    label(p,'Compatibilidade experimental. SteamVR requer um driver Windows ainda indisponível.',10,MUTED).pack(anchor='w')
    show('Início')
    def tick():
        try:
            while True:
                if results.get_nowait()=='stopped':
                    server[0]=None;stopping[0]=False;status.set('Servidor parado');detail.set('')
        except queue.Empty: pass
        if server[0] and not stopping[0]:
            s=server[0];status.set(s.state)
            if mouse_on.get() and not receiver.enabled:
                mouse_on.set(False);gate.disable();motion.reset()
            d=s.mouse_diagnostics()
            detail.set(f"Pacotes: {d['packets']} · eventos mouse: {d['events']} · {s.error or s.sensor_state}")
        root.after(200,tick)
    def close():
        if server[0]:
            stop()
            root.after(250,finish_close)
        else: gate.close();root.destroy()
    def finish_close():
        if stopping[0]: root.after(250,finish_close)
        else: gate.close();root.destroy()
    root.protocol('WM_DELETE_WINDOW',close)
    if args.ui_smoke:
        def smoke():
            for name in pages: show(name)
            print('Navegação da interface OK',flush=True)
            close()
        root.after(250,smoke)
    tick();root.mainloop()


if __name__=='__main__': main()
