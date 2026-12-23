"""Horizontal, monochrome desktop interface. No services start until requested."""
import json
from pathlib import Path
import queue
import runpy
import subprocess
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

import appearance
import visuals
from scroll_layout import focus_fraction, nav_columns
from motion import Animator, SpringAnimator, blend, visible_pages
import controllers
import capture_sources as sources
from session_link import SessionLink
import headsets
from gpu import system_gpus
from openvr_setup import load_bounds, register, save_bounds
from profiles import validate

BG='#101010'
CARD='#1b1b1b'
FIELD='#141414'
LINE='#363636'
WHITE='#ffffff'
MUTED='#c5c5c5'
SOFT='#e4e4e4'
HOVER='#303030'

def run_ui(receiver, pose, hmd, ar_motion, device, key, args, local_addresses, discovery=None):
    root=tk.Tk()
    root.title('Larp Trinus')
    root.configure(bg=BG)
    root.minsize(980,680)
    width,height=1180,720
    x=max(0,(root.winfo_screenwidth()-width)//2)
    y=max(0,(root.winfo_screenheight()-height)//2)
    root.geometry(f'{width}x{height}+{x}+{y}')
    fonts=set(tkfont.families(root))
    family=next((f for f in ('Inter','Noto Sans','DejaVu Sans') if f in fonts),'TkDefaultFont')
    def font(size=11,bold=False):
        return (family,size,'bold' if bold else 'normal')
    root.option_add('*Font',font())
    root.option_add('*TCombobox*Listbox.background',FIELD)
    root.option_add('*TCombobox*Listbox.foreground',WHITE)
    root.option_add('*TCombobox*Listbox.selectBackground',WHITE)
    root.option_add('*TCombobox*Listbox.selectForeground',BG)
    style=ttk.Style(root)
    style.theme_use('clam')
    style.configure('Larp.TCombobox',fieldbackground=FIELD,background=HOVER,
                    foreground=WHITE,arrowcolor=WHITE,bordercolor=LINE,
                    lightcolor=LINE,darkcolor=LINE,padding=7)
    style.map('Larp.TCombobox',fieldbackground=[('readonly',FIELD)],
              foreground=[('readonly',WHITE)],selectbackground=[('readonly',FIELD)],
              selectforeground=[('readonly',WHITE)],background=[('active',HOVER)])
    def label(parent,text='',size=11,bold=False,color=WHITE,bg=None,**kw):
        return tk.Label(parent,text=text,font=font(size,bold),fg=color,
                        bg=bg or parent.cget('bg'),anchor='w',**kw)
    reduced=tk.BooleanVar(root,appearance.reduced_motion())
    hover_animators=[]
    hover_resets=[]
    def hover(widget,prop,base,highlight):
        animator=Animator(root)
        hover_animators.append(animator)
        def reset():
            animator.cancel()
            widget.configure(**{prop:base()})
        hover_resets.append(reset)
        def animate(target):
            if str(widget.cget('state'))=='disabled': return
            start=widget.cget(prop)
            animator.start(0 if reduced.get() else 100,
                lambda t:widget.configure(**{prop:blend(start,target,t)}))
        widget.bind('<Enter>',lambda e:animate(highlight),add='+')
        widget.bind('<Leave>',lambda e:animate(base()),add='+')
        widget.bind('<Destroy>',lambda e:animator.cancel() if e.widget==widget else None,add='+')
        return animator
    def button(parent,text,command,primary=False):
        normal=WHITE if primary else CARD
        fg=BG if primary else WHITE
        b=tk.Button(parent,text=text,command=command,font=font(11,True),
                    bg=normal,fg=fg,activebackground=SOFT if primary else HOVER,
                    activeforeground=BG if primary else WHITE,relief='flat',bd=0,
                    highlightthickness=1,highlightbackground=WHITE if primary else LINE,
                    highlightcolor=WHITE,padx=14,pady=8,cursor='hand2')
        hover(b,'bg',lambda:normal,SOFT if primary else HOVER)
        return b
    def field(parent,variable,width=18,readonly=False):
        return tk.Entry(parent,textvariable=variable,width=width,font=font(),
            bg=FIELD,fg=WHITE,insertbackground=WHITE,readonlybackground=FIELD,
            selectbackground=WHITE,selectforeground=BG,relief='flat',bd=0,
            highlightthickness=1,highlightbackground=LINE,highlightcolor=WHITE,
            state='readonly' if readonly else 'normal')
    def combo(parent,var,values):
        return ttk.Combobox(parent,textvariable=var,values=values,state='readonly',
                            style='Larp.TCombobox',width=18)
    def check(parent,text,var,command=None):
        return tk.Checkbutton(parent,text=text,variable=var,command=command,
            bg=CARD,fg=WHITE,activebackground=CARD,activeforeground=WHITE,
            selectcolor=FIELD,font=font(),anchor='w',highlightthickness=0)
    def slider(parent,var,lo,hi,step,command=None):
        return tk.Scale(parent,variable=var,from_=lo,to=hi,resolution=step,
            orient='horizontal',bg=CARD,fg=WHITE,troughcolor=FIELD,
            activebackground=WHITE,highlightthickness=0,bd=0,sliderrelief='flat',
            font=font(10),command=command,showvalue=True)
    def caption(parent,text):
        label(parent,text,10,color=MUTED,wraplength=285,justify='left').pack(anchor='w',pady=(2,8))
    def control_label(parent,text):
        label(parent,text,10,True,color=SOFT).pack(anchor='w',pady=(9,3))
    def card(parent,title,description=''):
        outer=tk.Frame(parent,bg=BG)
        surface=tk.Canvas(outer,bg=BG,highlightthickness=0,bd=0)
        surface.place(x=0,y=0,relwidth=1,relheight=1)
        def draw(event):
            surface.delete('all')
            visuals.rounded(surface,(1,1,event.width-1,event.height-1),15,
                            fill=CARD,outline=LINE,width=1)
        surface.bind('<Configure>',draw)
        inner=tk.Frame(outer,bg=CARD,padx=8,pady=5)
        inner.pack(fill='both',expand=True,padx=14,pady=14)
        label(inner,title,15,True).pack(anchor='w')
        if description: caption(inner,description)
        tk.Frame(inner,bg=LINE,height=1).pack(fill='x',pady=(5,8))
        return outer,inner

    compositor=appearance.compositing_available()
    opacity=tk.DoubleVar(root,round(appearance.load()*100) if compositor else 100)
    opacity_note=tk.StringVar(root,'Compositor ativo' if compositor else 'Compositor indisponível · fundo opaco')
    def apply_opacity(value=None):
        if not compositor: return
        try: root.attributes('-alpha',max(.90,min(1.,opacity.get()/100)))
        except tk.TclError: opacity_note.set('Transparência indisponível · fundo opaco')
    apply_opacity()
    def persist_opacity(_event=None):
        try: appearance.save(opacity.get()/100)
        except OSError as exc: messagebox.showerror('Aparência',str(exc),parent=root)

    shell=tk.Frame(root,bg=BG,padx=26,pady=20)
    shell.pack(fill='both',expand=True)
    header=tk.Frame(shell,bg=BG); header.pack(fill='x')
    brand=tk.Frame(header,bg=BG); brand.pack(side='left')
    brand_mark=tk.Canvas(brand,width=44,height=44,bg=BG,highlightthickness=0,bd=0)
    brand_mark.pack(side='left',padx=(0,12))
    visuals.mark(brand_mark)
    brand_text=tk.Frame(brand,bg=BG); brand_text.pack(side='left')
    label(brand_text,'Larp Trinus',22,True).pack(anchor='w')
    label(brand_text,'CENTRAL DE REALIDADE VIRTUAL',9,True,color=MUTED).pack(anchor='w')
    indicator=tk.StringVar(root,'Aguardando telefone')
    badge=tk.Frame(header,bg=CARD,highlightthickness=1,highlightbackground=LINE,padx=13,pady=7)
    badge.pack(side='right',anchor='n',pady=5)
    label(badge,'●  ',11,True).pack(side='left')
    tk.Label(badge,textvariable=indicator,bg=CARD,fg=WHITE,font=font(10,True)).pack(side='left')
    if args.dry_run:
        tk.Label(shell,text='Modo simulado · --dry-run não move o mouse real.',
                 bg=WHITE,fg=BG,font=font(11,True),anchor='w',padx=10,pady=5).pack(fill='x',pady=(8,0))
    tk.Frame(shell,bg=LINE,height=1).pack(fill='x',pady=(17,0))
    nav=tk.Frame(shell,bg=BG); nav.pack(fill='x',pady=(0,12))
    content=tk.Frame(shell,bg='#202020'); content.pack(fill='both',expand=True)
    footer=tk.Frame(shell,bg=BG); footer.pack(fill='x',pady=(12,0))
    tk.Frame(footer,bg=LINE,height=1).pack(fill='x',pady=(0,8))
    label(footer,'LARP TRINUS  /  LINUX',9,True,color=MUTED).pack(side='left')
    label(footer,'v3.25  ·  Rede local',9,color=MUTED).pack(side='right')

    pages={}
    tabs={}
    page_views={}
    pinned={}
    style.layout('Larp.Vertical.TScrollbar',[
        ('Vertical.Scrollbar.trough',{'sticky':'ns','children':[
            ('Vertical.Scrollbar.thumb',{'expand':'1','sticky':'nswe'})]})])
    style.configure('Larp.Vertical.TScrollbar',background='#454545',troughcolor=BG,
                    bordercolor=BG,lightcolor=BG,darkcolor=BG,width=7,relief='flat')
    style.map('Larp.Vertical.TScrollbar',background=[('active','#606060')])
    def page(name,title,description):
        frame=tk.Frame(content,bg=BG)
        pages[name]=frame
        label(frame,title,20,True).pack(anchor='w')
        label(frame,description,11,color=MUTED).pack(anchor='w',pady=(2,10))
        if name in ('Vídeo','Rastreamento'):
            pinned[name]=tk.Frame(frame,bg=BG)
            pinned[name].pack(fill='x',pady=(0,8))
        body=tk.Frame(frame,bg=BG); body.pack(fill='both',expand=True)
        canvas=tk.Canvas(body,bg=BG,highlightthickness=0,bd=0)
        bar=ttk.Scrollbar(body,orient='vertical',command=canvas.yview,style='Larp.Vertical.TScrollbar')
        canvas.configure(yscrollcommand=bar.set)
        bar.pack(side='right',fill='y')
        canvas.pack(side='left',fill='both',expand=True)
        grid=tk.Frame(canvas,bg=BG)
        window=canvas.create_window(0,0,anchor='nw',window=grid)
        pending=[False]; dimensions=[None]
        def sync():
            pending[0]=False
            width=max(1,canvas.winfo_width())
            height=max(canvas.winfo_height(),grid.winfo_reqheight())
            if dimensions[0]!=(width,height):
                dimensions[0]=(width,height)
                canvas.itemconfigure(window,width=width,height=height)
                canvas.configure(scrollregion=(0,0,width,height))
        def schedule(_event=None):
            if not pending[0]:
                pending[0]=True
                canvas.after_idle(sync)
        canvas.bind('<Configure>',schedule)
        grid.bind('<Configure>',schedule)
        page_views[name]=(canvas,grid)
        return grid
    def cards(grid,definitions,row=0):
        result=[]
        for n,(title,desc) in enumerate(definitions):
            outer,inner=card(grid,title,desc)
            outer.grid(row=row,column=n,sticky='nsew',padx=(0 if n==0 else 10,0))
            grid.grid_columnconfigure(n,weight=1,uniform='cards')
            result.append(inner)
        grid.grid_rowconfigure(row,weight=1)
        return result
    page_anim=SpringAnimator(root)
    current=[None]
    locations={}
    tab_anim={}
    badge_anim=Animator(root)
    def page_stride():
        return max(1,content.winfo_width())+45
    def paint(position):
        width=max(1,content.winfo_width())
        visible={names[i]:x for i,x in visible_pages(position,len(names),width).items()}
        for name in set(locations)-set(visible):
            pages[name].place_forget()
            del locations[name]
        for name,x in visible.items():
            if name not in locations:
                pages[name].place(x=x,y=0,width=width,relheight=1)
            elif locations[name]!=(x,width):
                pages[name].place_configure(x=x,width=width)
            locations[name]=(x,width)
    def settle():
        if current[0] is None: return
        index=names.index(current[0])
        page_anim.snap(index)
        paint(index)
    def show(name):
        if current[0]==name: return
        previous=current[0]
        current[0]=name
        for n,(b,line) in tabs.items():
            if n in tab_anim: tab_anim[n].cancel()
            b.configure(fg=WHITE if n==name else MUTED,font=font(10,n==name),
                        bg=HOVER if n==name else BG)
            line.configure(bg=WHITE if n==name else BG)
        index=names.index(name)
        if previous is None or reduced.get() or not root.winfo_ismapped() or content.winfo_width()<50:
            settle()
            return
        page_anim.move(index,page_stride,paint,lambda:None,limit=len(names)-1)
    def resized(_event):
        if current[0] is not None: paint(page_anim.motion.position)
    content.bind('<Configure>',resized)
    names=('Visão geral','Rede','Vídeo','Rastreamento','Controles','Headset','Jogos','SteamVR','Preferências','Ajuda')
    nav_cells=[]
    for name in names:
        cell=tk.Frame(nav,bg=BG); nav_cells.append(cell)
        b=tk.Button(cell,text=name,font=font(10),bg=BG,fg=MUTED,activebackground=HOVER,
            activeforeground=WHITE,relief='flat',bd=0,padx=5,pady=10,
            highlightthickness=0,cursor='hand2',command=lambda n=name: show(n))
        b.pack(fill='x')
        line=tk.Frame(cell,bg=BG,height=2); line.pack(fill='x')
        tabs[name]=(b,line)
        tab_anim[name]=hover(b,'fg',lambda n=name:WHITE if current[0]==n else MUTED,WHITE)

    def arrange_nav(width):
        columns=nav_columns(width,len(names))
        for i,cell in enumerate(nav_cells):
            cell.grid(row=i//columns,column=i%columns,sticky='ew',padx=(0,5))
        for col in range(len(names)): nav.grid_columnconfigure(col,weight=0)
        for col in range(columns): nav.grid_columnconfigure(col,weight=1)
    arrange_nav(1180)
    nav_column_count=[len(names)]
    def resize_nav(event):
        if event.widget!=root: return
        columns=nav_columns(event.width,len(names))
        if columns!=nav_column_count[0]:
            nav_column_count[0]=columns; arrange_nav(event.width)
    root.bind('<Configure>',resize_nav,add='+')
    def scroll_page(event):
        if current[0] not in page_views or isinstance(event.widget,(tk.Scale,ttk.Combobox)): return
        canvas,grid=page_views[current[0]]
        if not str(event.widget).startswith(str(canvas)): return
        delta=(-1 if event.num==4 else 1) if getattr(event,'num',None) in (4,5) else (-1 if event.delta>0 else 1)
        canvas.yview_scroll(delta*3,'units')
    def reveal_focus(event):
        if current[0] not in page_views: return
        canvas,grid=page_views[current[0]]
        widget=event.widget
        if not str(widget).startswith(str(grid)+'.'): return
        total=grid.winfo_height()
        if total<=0: return
        top=widget.winfo_rooty()-grid.winfo_rooty()
        bottom=top+widget.winfo_height()
        fraction=focus_fraction(top,bottom,canvas.winfo_height(),total,canvas.yview()[0])
        canvas.yview_moveto(fraction)
    for sequence in ('<MouseWheel>','<Button-4>','<Button-5>'):
        root.bind(sequence,scroll_page,add='+')
    root.bind('<FocusIn>',reveal_focus,add='+')

    # Overview
    grid=page('Visão geral','Visão geral','Sua central de conexão e transmissão VR.')
    hero=tk.Frame(grid,bg=BG,height=205)
    hero.grid(row=0,column=0,columnspan=3,sticky='ew',pady=(0,12))
    hero.grid_propagate(False)
    art=tk.Canvas(hero,bg=BG,highlightthickness=0,bd=0)
    art.place(x=0,y=0,relwidth=1,relheight=1)
    art.bind('<Configure>',lambda e:visuals.hero_art(art,e.width,e.height))
    hero_text=tk.Frame(hero,bg='#191919')
    hero_text.place(x=26,y=17)
    label(hero_text,'SESSÃO LOCAL',9,True,color=MUTED,bg='#191919').pack(anchor='w')
    label(hero_text,'Conecte seu visor',24,True,bg='#191919').pack(anchor='w',pady=(3,0))
    label(hero_text,'Inicie o servidor para conectar o celular pela rede Wi-Fi.',11,
          color=MUTED,bg='#191919').pack(anchor='w',pady=(2,9))
    pair_button=button(hero_text,'Iniciar servidor',lambda:toggle_server(),True)
    pair_button.pack(anchor='w')
    connection,network,session=cards(grid,[
        ('Cliente Cardboard','Conexão com o Trinus Cardboard na mesma rede.'),
        ('Rede','Portas e endereço da sessão.'),
        ('Sessão','Estado do rastreamento e do vídeo.')],row=1)
    from cardboard import CardboardServer
    import cardboard_config
    import cardboard_video
    import mouse_config
    mouse_settings=[mouse_config.load()]
    mask_settings=[cardboard_video.load_mask()]
    cardboard_settings=[cardboard_config.load()]
    lens_correct=tk.BooleanVar(root,True)
    fake_roll=tk.BooleanVar(root,False)
    legacy=[None]
    server_running=[False]
    pairing_state=tk.StringVar(root,'Servidor parado')
    stream=[None]
    def stop_server():
        server_running[0]=False
        if legacy[0]:
            legacy[0].close(); legacy[0]=None
        set_tracking(False)
        session_link.video_stopped(set_tracking)
        video_button.configure(text='Iniciar servidor')
        joint_button.configure(text='Iniciar servidor + mouse')
        video_state.set('Servidor parado')
        pair_button.configure(text='Iniciar servidor')
        pairing_state.set('Servidor parado')
    def toggle_server():
        if server_running[0]:
            stop_server(); return False
        try:
            legacy[0]=CardboardServer(video_options(),input_target=(receiver,device),**cardboard_settings[0])
            legacy[0].smoothing=0.
            server_running[0]=True
            pair_button.configure(text='Parar servidor')
            video_button.configure(text='Parar servidor')
            pairing_state.set('Aguardando conexão Cardboard')
            if mouse_settings[0]['auto_start']: set_tracking(True)
            return True
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as exc:
            if legacy[0]: legacy[0].close(); legacy[0]=None
            pairing_state.set('Falha ao iniciar servidor')
            messagebox.showerror('Servidor',str(exc),parent=root)
            return False
    tk.Label(connection,textvariable=pairing_state,bg=CARD,fg=MUTED,wraplength=280,
             justify='left').pack(anchor='w',pady=(0,10))
    caption(connection,'Abra o Trinus Cardboard no celular e conecte pela rede local.')
    network_visible=[False]
    network_value=tk.StringVar(root,'IPv4 local  ·  ••••••')
    label(network,'Endereço de rede',11,True).pack(anchor='w')
    tk.Label(network,textvariable=network_value,bg=CARD,fg=WHITE,font=font(11),
             anchor='w',wraplength=280,justify='left').pack(fill='x',pady=(5,4))
    def toggle_network():
        network_visible[0]=not network_visible[0]
        network_value.set('IPv4 local  ·  '+(local_addresses() if network_visible[0] else '••••••'))
        network_reveal.configure(text='Ocultar IPv4' if network_visible[0] else '👁 Mostrar IPv4')
    network_reveal=button(network,'👁 Mostrar IPv4',toggle_network)
    network_reveal.pack(anchor='w',pady=(0,8))
    port_labels={}
    for name in ('Descoberta','Orientação','Vídeo'):
        row=tk.Frame(network,bg=CARD); row.pack(fill='x',pady=3)
        label(row,name,color=MUTED).pack(side='left')
        port_labels[name]=label(row,'',10,True)
        port_labels[name].pack(side='right')
    def refresh_port_labels(*_):
        c=cardboard_settings[0]
        values=(f"UDP {c['discovery_port']}",'TCP '+str(c['sensor_port']),
                'TCP '+str(c['video_port']))
        for name,value in zip(port_labels,values): port_labels[name].configure(text=value)
    def configure_cardboard():
        if server_running[0]: return
        dialog=tk.Toplevel(root); dialog.title('Rede Cardboard'); dialog.transient(root)
        dialog.configure(bg=CARD); dialog.grab_set()
        fields={}
        for key,title in (('phone','IPv4 do celular (opcional)'),('discovery_port','Descoberta UDP'),
                          ('video_port','Vídeo TCP'),('sensor_port','Sensores TCP')):
            label(dialog,title).pack(anchor='w',padx=14,pady=(8,2))
            var=tk.StringVar(dialog,str(cardboard_settings[0][key])); fields[key]=var
            entry=field(dialog,var)
            if key=='phone': entry.configure(show='•')
            entry.pack(fill='x',padx=14,ipady=5)
        def save_cardboard():
            try:
                value={k:(v.get().strip() if k=='phone' else int(v.get())) for k,v in fields.items()}
                cardboard_settings[0]=cardboard_config.save(value)
            except (ValueError,OSError) as exc:
                messagebox.showerror('Rede Cardboard',str(exc),parent=dialog); return
            refresh_port_labels(); dialog.destroy()
        button(dialog,'Salvar',save_cardboard,True).pack(anchor='e',padx=14,pady=14)
    button(network,'Configurar Cardboard',configure_cardboard).pack(anchor='w',pady=6)
    refresh_port_labels()
    caption(network,'Cardboard legado não autentica o transporte. Use apenas uma rede local confiável.')
    state=tk.StringVar(root,'Aguardando telefone')
    tk.Label(session,textvariable=state,bg=CARD,fg=WHITE,font=font(11,True),anchor='w').pack(fill='x')
    button(session,'Configurar vídeo',lambda:show('Vídeo'),True).pack(anchor='w',pady=(12,5))
    button(session,'Configurar rastreamento',lambda:show('Rastreamento')).pack(anchor='w')

    # Network
    grid=page('Rede','Rede','Conexão local com o cliente Trinus Cardboard.')
    ports_card,discovery_card,network_help=cards(grid,[
        ('Portas','Configure o endereço e as portas do cliente.'),
        ('Descoberta','O celular anuncia sua presença na rede local.'),
        ('Rede local','Use uma rede de confiança.')])
    for k,title in (('discovery_port','Descoberta UDP'),('video_port','Vídeo TCP'),('sensor_port','Sensores TCP')):
        control_label(ports_card,title)
        label(ports_card,str(cardboard_settings[0][k]),11,True).pack(anchor='w')
    button(ports_card,'Configurar Cardboard',configure_cardboard,True).pack(anchor='w',pady=8)
    caption(discovery_card,'Inicie o servidor na Visão geral e abra o Trinus Cardboard no celular.')
    caption(discovery_card,'Se a descoberta falhar, informe o IPv4 do celular em Configurar Cardboard.')
    caption(network_help,'O transporte legado não é autenticado nem cifrado. Restrinja o acesso à LAN.')
    caption(network_help,'Redes com isolamento entre clientes podem bloquear a descoberta.')
    # Native controllers
    grid=page('Controles','Controles','O sistema mantém a entrada nativa dos controles.')
    detection,mapping_card,behavior=cards(grid,[
        ('Dispositivos','Detecção local de controles USB e Bluetooth.'),
        ('Atalhos Larp','Ativos apenas enquanto esta janela tem foco.'),
        ('Entrada nativa','Nenhum botão é convertido em mouse.')])
    devices_var=tk.StringVar(root,'')
    device_combo=combo(detection,devices_var,())
    device_combo.pack(fill='x',pady=8)
    controller_state=tk.StringVar(root,'Nenhum controle detectado')
    tk.Label(detection,textvariable=controller_state,bg=CARD,fg=MUTED,font=font(10),
             wraplength=270,justify='left').pack(anchor='w',pady=5)
    found_devices={}
    saved_maps=controllers.load()
    reader=controllers.FocusReader()
    shortcut_enabled=tk.BooleanVar(root,False)
    recenter_button=tk.StringVar(root,'L1'); toggle_button=tk.StringVar(root,'R1')
    choices=('Desativado',*controllers.BUTTONS)
    control_label(mapping_card,'Recentralizar')
    combo(mapping_card,recenter_button,choices).pack(fill='x')
    control_label(mapping_card,'Pausar / retomar')
    combo(mapping_card,toggle_button,choices).pack(fill='x')
    def selected_device():
        return found_devices.get(devices_var.get())
    def load_mapping(_event=None):
        dev=selected_device()
        m=saved_maps.get(dev['id'],controllers.DEFAULT) if dev else controllers.DEFAULT
        recenter_button.set(m['recenter']);toggle_button.set(m['toggle'])
        reader.close()
    device_combo.bind('<<ComboboxSelected>>',load_mapping)
    def save_mapping():
        dev=selected_device()
        if not dev: return
        try:
            controllers.save(dev['id'],dict(recenter=recenter_button.get(),toggle=toggle_button.get()))
            saved_maps[dev['id']]=controllers.load()[dev['id']]
            reader.close()
        except (OSError,ValueError) as exc: messagebox.showerror('Controles',str(exc),parent=root)
    button(mapping_card,'Salvar atalhos',save_mapping,True).pack(anchor='w',pady=8)
    check(behavior,'Ativar atalhos nesta janela',shortcut_enabled,
          lambda: reader.close() if not shortcut_enabled.get() else None).pack(anchor='w',pady=6)
    caption(behavior,'Leitura opcional e sem exclusividade. Requer acesso de leitura ao dispositivo selecionado.')
    caption(behavior,'Jogos em primeiro plano recebem seus controles normalmente. Nenhum controle virtual é criado.')
    def scan_devices():
        nonlocal found_devices
        old=devices_var.get()
        found_devices={f"{d['name']} · {Path(d['path']).name}":d for d in controllers.scan()}
        device_combo.configure(values=tuple(found_devices))
        if old not in found_devices:
            devices_var.set(next(iter(found_devices),''))
            load_mapping()
    scan_devices()
    last_scan=[time.monotonic()]

    # Conversion presets
    import conversion_profiles
    grid=page('Jogos','Perfis de jogos','Salve formatos de conversão para cada jogo.')
    game,settings,limits_game=cards(grid,[
        ('Perfis','Escolha um perfil local.'),
        ('Conversão','Aplique o formato à seção Vídeo.'),
        ('Compatibilidade','A conversão opera sobre a imagem capturada.')])
    game_profiles=conversion_profiles.load()
    game_choice=tk.StringVar(root,'')
    game_combo=combo(game,game_choice,tuple(game_profiles))
    game_combo.pack(fill='x',pady=6)
    def apply_game():
        if server_running[0]: return
        if game_choice.get() in game_profiles:
            from cardboard_pipeline import cardboard_layout
            layout.set(cardboard_layout(game_profiles[game_choice.get()])); show('Vídeo')
    button(game,'Aplicar perfil',apply_game,True).pack(anchor='w',pady=5)
    control_label(settings,'Nome do jogo')
    game_name=tk.StringVar(root,'')
    field(settings,game_name).pack(fill='x',ipady=5)
    control_label(settings,'Formato de saída')
    game_layout=tk.StringVar(root,'fake')
    combo(settings,game_layout,conversion_profiles.LAYOUTS).pack(fill='x')
    def save_game():
        try:
            name,fmt=conversion_profiles.validate(game_name.get(),game_layout.get())
            updated=dict(game_profiles); updated[name]=fmt
            conversion_profiles.save(updated); game_profiles.clear(); game_profiles.update(updated)
            game_combo.configure(values=tuple(game_profiles)); game_choice.set(name)
        except (OSError,ValueError) as exc: messagebox.showerror('Perfil',str(exc),parent=root)
    def delete_game():
        name=game_choice.get()
        if name in game_profiles and messagebox.askyesno('Perfil','Excluir este perfil?',parent=root):
            try:
                updated=dict(game_profiles); del updated[name]; conversion_profiles.save(updated)
                game_profiles.clear(); game_profiles.update(updated)
                game_combo.configure(values=tuple(game_profiles)); game_choice.set('')
            except OSError as exc: messagebox.showerror('Perfil',str(exc),parent=root)
    button(settings,'Salvar perfil',save_game,True).pack(anchor='w',pady=5)
    button(game,'Excluir perfil',delete_game).pack(anchor='w',pady=5)
    caption(limits_game,'Fake 3D desloca a imagem para cada olho. Jogos com estéreo nativo podem usar a fonte SteamVR.')
    caption(limits_game,'Perfis não injetam shaders nem modificam arquivos do jogo.')

    # Headset
    grid=page('Headset','Headset','Perfis locais de distância interpupilar e ajuste de saída.')
    selection,editor,explanation=cards(grid,[
        ('Perfil ativo','Selecione um perfil e aplique.'),
        ('Perfil personalizado','Defina a distância em milímetros.'),
        ('Compatibilidade','O ajuste depende do modo de saída.')])
    available,active=headsets.load()
    selected=tk.StringVar(root,active)
    profile_combo=combo(selection,selected,tuple(available))
    profile_combo.pack(fill='x',pady=8)
    profile_state=tk.StringVar(root,f'Ativo · {active} · {available[active]:g} mm')
    tk.Label(selection,textvariable=profile_state,bg=CARD,fg=WHITE,font=font(11)).pack(anchor='w')
    def apply_headset(name,value):
        try:
            name,value=headsets.validate(name,value)
            bounds=load_bounds()
            save_bounds((*bounds[:4],value/1000))
            profiles,active=headsets.save(name,value)
            profile_combo.configure(values=tuple(profiles))
            selected.set(active)
            profile_state.set(f'Ativo · {active} · {value:g} mm')
        except (OSError,ValueError) as exc: messagebox.showerror('Headset',str(exc),parent=root)
    def select_headset():
        profiles,_=headsets.load()
        if selected.get() in profiles: apply_headset(selected.get(),profiles[selected.get()])
    button(selection,'Aplicar perfil',select_headset,True).pack(anchor='w',pady=8)
    control_label(editor,'Nome')
    custom_name=tk.StringVar(root,'Meu headset')
    field(editor,custom_name).pack(fill='x',ipady=5)
    control_label(editor,'IPD · mm')
    custom_ipd=tk.DoubleVar(root,64)
    slider(editor,custom_ipd,50,80,.5).pack(fill='x')
    def save_headset():
        try:
            name,value=headsets.validate(custom_name.get(),custom_ipd.get())
            profiles,_=headsets.load()
            if name in profiles and not messagebox.askyesno('Headset','Substituir este perfil salvo?',parent=root): return
            apply_headset(name,value)
        except ValueError as exc: messagebox.showerror('Headset',str(exc),parent=root)
    button(editor,'Salvar e aplicar',save_headset,True).pack(anchor='w',pady=8)
    caption(explanation,'O IPD é aplicado ao driver OpenVR. No Trinus Cardboard, ajuste as lentes no próprio celular.')
    caption(explanation,'Valores nominais. Lentes e distância física exigem calibração no headset.')
    check(explanation,'Solicitar correção de lentes',lens_correct).pack(anchor='w',pady=5)
    check(explanation,'Solicitar rolagem simulada',fake_roll).pack(anchor='w',pady=5)
    caption(explanation,'As opções são enviadas ao cliente ao iniciar. O efeito depende da versão do Trinus.')

    # Shared, always-visible mouse tracking controls.
    tracking_buttons=[]
    tracking_notice=tk.StringVar(root,'Simulado · mouse real desligado' if args.dry_run else 'Mouse desligado')
    sensitivity=tk.DoubleVar(root,receiver.motion.sensitivity)
    auto_mouse=tk.BooleanVar(root,mouse_settings[0]['recenter_on_pause'])
    smoothing=tk.DoubleVar(root,mouse_settings[0]['smoothing'])
    receiver.motion.sensitivity=mouse_settings[0]['scale']
    sensitivity.set(receiver.motion.sensitivity)
    receiver.motion.invert_y=mouse_settings[0]['invert_y']
    receiver.motion.invert_x=mouse_settings[0]['invert_x']
    receiver.motion.smoothing=smoothing.get()/100
    receiver.motion.source=mouse_settings[0]['source']
    receiver.motion.auto_adjust=mouse_settings[0]['recenter_on_pause']
    def recenter():
        receiver.motion.reset()
        if legacy[0]: legacy[0].filter.reset()
        if hmd: hmd.reset()
    def save_mouse_settings():
        try: mouse_settings[0]=mouse_config.save(mouse_settings[0])
        except (OSError,ValueError) as exc: messagebox.showerror('Mouse',str(exc),parent=root)
    def set_auto_mouse():
        receiver.motion.auto_adjust=auto_mouse.get()
        mouse_settings[0]['recenter_on_pause']=auto_mouse.get()
        receiver.motion.reset()
        save_mouse_settings()
    def set_sensitivity(value):
        receiver.motion.sensitivity=float(value)
        mouse_settings[0]['scale']=float(value)
    def mouse_options():
        dialog=tk.Toplevel(root);dialog.title('Opções do mouse');dialog.transient(root)
        dialog.configure(bg=CARD);dialog.grab_set()
        cfg=mouse_settings[0]
        inverted=tk.BooleanVar(dialog,cfg['invert_y'])
        inverted_x=tk.BooleanVar(dialog,cfg['invert_x'])
        axis_source=tk.StringVar(dialog,cfg['source'])
        auto_start=tk.BooleanVar(dialog,cfg['auto_start'])
        shortcuts=tk.BooleanVar(dialog,cfg['shortcuts'])
        keyboard=tk.StringVar(dialog,cfg['keyboard'])
        pause_key=tk.StringVar(dialog,cfg['pause_key'])
        button_key=tk.StringVar(dialog,cfg['button_key'])
        which=tk.StringVar(dialog,cfg['button'])
        check(dialog,'Converter rotação em mouse ao iniciar servidor',auto_start).pack(anchor='w',padx=14,pady=6)
        label(dialog,'Fonte dos eixos').pack(anchor='w',padx=14)
        combo(dialog,axis_source,('headview','euler','quaternion')).pack(fill='x',padx=14)
        caption(dialog,'Euler usa os dois primeiros ângulos do Cardboard. Quaternion mantém a conversão anterior como alternativa.')
        check(dialog,'Inverter eixo X',inverted_x).pack(anchor='w',padx=14,pady=6)
        check(dialog,'Inverter eixo Y',inverted).pack(anchor='w',padx=14,pady=6)
        check(dialog,'Atalhos globais no teclado selecionado',shortcuts).pack(anchor='w',padx=14)
        caption(dialog,'Leitura não exclusiva do dispositivo escolhido. Exige permissão de leitura.')
        field(dialog,keyboard,42).pack(fill='x',padx=14,pady=5)
        def browse():
            path=filedialog.askopenfilename(parent=dialog,initialdir='/dev/input/by-id')
            if path: keyboard.set(path)
        button(dialog,'Selecionar teclado',browse).pack(anchor='w',padx=14)
        for title,var,values in (('Pausar rotação enquanto pressionada',pause_key,tuple(mouse_config.KEYS)),
                                 ('Alternar botão ao pressionar',button_key,tuple(mouse_config.KEYS)),
                                 ('Botão do mouse',which,tuple(mouse_config.BUTTONS))):
            label(dialog,title).pack(anchor='w',padx=14,pady=(6,1))
            combo(dialog,var,values).pack(fill='x',padx=14)
        caption(dialog,'A pausa não inclui a janela ampliada do Cursor View do Trinus. Reinicie o servidor para aplicar os atalhos.')
        def save():
            try:
                cfg=dict(mouse_settings[0],invert_y=inverted.get(),invert_x=inverted_x.get(),source=axis_source.get(),
                         auto_start=auto_start.get(),shortcuts=shortcuts.get(),
                         keyboard=keyboard.get(),pause_key=pause_key.get(),button_key=button_key.get(),button=which.get())
                mouse_settings[0]=mouse_config.save(cfg)
                receiver.motion.invert_y=inverted.get();receiver.motion.invert_x=inverted_x.get()
                receiver.motion.source=axis_source.get();receiver.motion.reset()
                dialog.destroy()
            except (ValueError,OSError) as exc: messagebox.showerror('Mouse',str(exc),parent=dialog)
        button(dialog,'Salvar',save,True).pack(anchor='e',padx=14,pady=10)
    def calibrate_scale():
        dialog=tk.Toplevel(root);dialog.title('Calibrar escala de rotação');dialog.transient(root)
        dialog.configure(bg=CARD);dialog.grab_set()
        caption(dialog,'Informe quanto virou a cabeça e quanto a câmera do jogo girou no mesmo movimento.')
        head=tk.StringVar(dialog,'90'); game=tk.StringVar(dialog,'')
        for title,var in (('Ângulo da cabeça · graus',head),('Ângulo no jogo · graus',game)):
            label(dialog,title).pack(anchor='w',padx=14,pady=(8,2))
            field(dialog,var).pack(fill='x',padx=14)
        def apply():
            try:
                a,b=float(head.get()),float(game.get())
                if not (0<a<=360 and 0<b<=360): raise ValueError('Use ângulos entre 0 e 360 graus')
                value=receiver.motion.sensitivity*a/b
                if not 50<=value<=3000: raise ValueError('Escala calculada fora do intervalo')
                sensitivity.set(value);set_sensitivity(value);receiver.motion.reset();save_mouse_settings();dialog.destroy()
            except ValueError as exc: messagebox.showerror('Calibração',str(exc),parent=dialog)
        button(dialog,'Aplicar escala',apply,True).pack(anchor='e',padx=14,pady=10)
    def set_tracking(enabled):
        enabled=bool(enabled)
        if enabled==receiver.enabled: return True
        if enabled:
            try:
                if hasattr(device,'enable'): device.enable()
            except OSError as exc:
                tracking_notice.set('uinput indisponível · consulte o guia')
                print('Falha ao abrir uinput:',exc,flush=True)
                return False
        else:
            if legacy[0] and legacy[0].keys: legacy[0].keys.release_button()
            if hasattr(device,'disable'): device.disable()
        receiver.enabled=enabled
        receiver.motion.reset()
        if hmd: hmd.reset()
        tracking_notice.set(('Simulado · sem mouse real' if args.dry_run else 'Mouse ativo')
                            if enabled else ('Simulado · mouse real desligado' if args.dry_run else 'Mouse desligado'))
        for b in tracking_buttons:
            b.configure(text='Parar mouse' if enabled else 'Iniciar mouse')
        return True
    def toggle_tracking():
        return set_tracking(not receiver.enabled)
    def tracking_bar(parent):
        bar=tk.Frame(parent,bg=CARD,highlightthickness=1,highlightbackground=LINE,padx=10,pady=8)
        bar.pack(fill='x')
        top=tk.Frame(bar,bg=CARD); top.pack(fill='x')
        title=tk.Frame(top,bg=CARD); title.pack(side='left',padx=(0,12))
        label(title,'Giroscópio → mouse',12,True).pack(anchor='w')
        tk.Label(title,textvariable=tracking_notice,bg=CARD,fg=MUTED,font=font(9),
                 wraplength=230,justify='left',anchor='w').pack(anchor='w')
        b=button(top,'Parar mouse' if receiver.enabled else 'Iniciar mouse',
                 toggle_tracking,True)
        b.pack(side='left',padx=4); tracking_buttons.append(b)
        button(top,'Recentralizar',recenter).pack(side='left',padx=4)
        controls=tk.Frame(top,bg=CARD); controls.pack(side='left',fill='x',expand=True,padx=(12,0))
        label(controls,'Escala de rotação · unidades/rad',10,True,color=SOFT).pack(anchor='w')
        scale=slider(controls,sensitivity,50,3000,10,set_sensitivity)
        scale.configure(length=180); scale.pack(fill='x')
        scale.bind('<ButtonRelease-1>',lambda _e:save_mouse_settings(),add='+')
        scale.bind('<KeyRelease>',lambda _e:save_mouse_settings(),add='+')
        check(controls,'Recalibrar após pausa',auto_mouse,set_auto_mouse).pack(anchor='w')
        actions=tk.Frame(controls,bg=CARD); actions.pack(anchor='w',pady=3)
        button(actions,'Opções do mouse',mouse_options).pack(side='left',padx=(0,4))
        button(actions,'Calibrar escala',calibrate_scale).pack(side='left')
        return bar

    # Video
    grid=page('Vídeo','Vídeo','Configure a captura e a entrega de imagens ao Android.')
    video_bar=tracking_bar(pinned['Vídeo'])
    joint_button=button(video_bar,'Iniciar servidor + mouse',lambda:toggle_joint(),True)
    joint_button.pack(anchor='w',pady=(6,0))
    capture,encoding,delivery=cards(grid,[
        ('Captura','Selecione a origem e o formato da imagem.'),
        ('Codificação','Qualidade e desempenho do fluxo.'),
        ('Transmissão','Inicie a conexão de vídeo quando estiver pronto.')])
    source_labels={k:v+(' · indisponível' if not sources.available(k) else '') for k,v in sources.LABELS.items()}
    source=tk.StringVar(root,source_labels['wayland' if sources.available('wayland') else 'x11']); size=tk.StringVar(root,'1280x720')
    monitor_var=tk.StringVar(root,'')
    monitor_cache={}; desktop_cache=[None]; source_results=queue.Queue(); query_busy=[False]
    window_var=tk.StringVar(root,''); window_cache={}; window_results=queue.Queue(); window_busy=[False]
    def refresh_windows():
        if window_busy[0]: return
        window_busy[0]=True
        def query():
            try: window_results.put((sources.query_windows(),None))
            except (OSError,subprocess.SubprocessError) as exc: window_results.put(({},str(exc)))
        threading.Thread(target=query,daemon=True).start()
    def source_code(): return next((k for k,v in source_labels.items() if v==source.get()),'x11')
    def set_source(code):
        source.set(source_labels.get(code,source_labels['x11']))
    source_note=tk.StringVar(root,'')
    def refresh_sources():
        if query_busy[0]: return
        query_busy[0]=True
        source_note.set('Consultando monitores X11')
        def query():
            try: source_results.put((sources.query_monitors(),sources.query_desktop(),None))
            except (OSError,ValueError,subprocess.SubprocessError) as exc:
                source_results.put(([],None,str(exc)))
        threading.Thread(target=query,daemon=True).start()
    def source_changed(_event=None):
        code=source_code()
        if not sources.available(code):
            source_note.set('Fonte indisponível nesta sessão.')
        elif code=='x11-window':
            source_note.set('Selecione uma janela X11 e atualize a lista.')
            refresh_windows()
        elif code in ('x11-desktop','x11-monitor'):
            source_note.set('Atualize os monitores X11 para selecionar a área.')
            refresh_sources()
        elif code.startswith('wayland'):
            source_note.set('O portal solicitará a seleção ao conectar. O suporte depende do compositor.')
        elif code=='steamvr':
            source_note.set('Requer display estendido e SteamVR configurado.')
        else: source_note.set('X11 usa a área informada.' if code=='x11' else 'Fonte sintética.')
    layout=tk.StringVar(root,'flat')
    control_label(capture,'Fonte')
    source_combo=combo(capture,source,tuple(source_labels.values()))
    source_combo.configure(width=29); source_combo.pack(fill='x')
    source_combo.bind('<<ComboboxSelected>>',source_changed)
    tk.Label(capture,textvariable=source_note,bg=CARD,fg=MUTED,font=font(10),
             wraplength=285,justify='left').pack(anchor='w',pady=4)
    control_label(capture,'Janela X11')
    window_combo=combo(capture,window_var,())
    window_combo.pack(fill='x')
    button(capture,'Atualizar janelas X11',refresh_windows).pack(anchor='w',pady=4)
    control_label(capture,'Monitor X11')
    monitor_combo=combo(capture,monitor_var,())
    monitor_combo.pack(fill='x')
    button(capture,'Atualizar monitores X11',refresh_sources).pack(anchor='w',pady=4)
    control_label(capture,'Área manual X11')
    field(capture,size).pack(fill='x',ipady=5)
    source_note.set('X11 usa a área informada.')
    control_label(capture,'Formato de saída')
    combo(capture,layout,('flat','fake')).pack(fill='x')
    caption(capture,'flat: uma imagem inteira para o Trinus duplicar nos olhos. fake: estéreo experimental; pode duplicar novamente no Cardboard.')
    caption(capture,'O cursor do sistema é excluído da captura. Cursores desenhados pelo jogo permanecem.')
    caption(capture,'SteamVR usa a área X11 configurada e preserva o estéreo da fonte.')
    def configure_mask():
        if server_running[0]: return
        dialog=tk.Toplevel(root); dialog.title('Máscara de interface'); dialog.transient(root)
        dialog.configure(bg=CARD); dialog.grab_set()
        current=mask_settings[0]
        enabled=tk.BooleanVar(dialog,current.get('enabled',False))
        check(dialog,'Ativar máscara',enabled).pack(anchor='w',padx=14,pady=8)
        path=tk.StringVar(dialog,current.get('path',''))
        field(dialog,path).pack(fill='x',padx=14)
        def browse():
            result=filedialog.askopenfilename(parent=dialog,filetypes=[('Imagens','*.png *.jpg *.jpeg')])
            if result: path.set(result)
        button(dialog,'Escolher máscara',browse).pack(anchor='w',padx=14,pady=5)
        rect=current.get('rect',[0,70,30,30]); dest=current.get('dest',[0,70])
        fields=[]
        for title,value in zip(('Origem X %','Origem Y %','Largura %','Altura %','Destino X %','Destino Y %'),[*rect,*dest]):
            label(dialog,title).pack(anchor='w',padx=14)
            var=tk.StringVar(dialog,str(value)); fields.append(var)
            field(dialog,var).pack(fill='x',padx=14)
        def save():
            try:
                values=[int(v.get()) for v in fields]
                mask_settings[0]=cardboard_video.save_mask(dict(enabled=enabled.get(),path=path.get(),
                                              rect=values[:4],dest=values[4:]))
            except (ValueError,OSError) as exc:
                messagebox.showerror('Máscara',str(exc),parent=dialog); return
            dialog.destroy()
        button(dialog,'Salvar',save,True).pack(anchor='e',padx=14,pady=12)
    button(capture,'Máscara de interface',configure_mask).pack(anchor='w',pady=5)
    caption(capture,'Máscara opcional para reposicionar elementos da interface no vídeo.')
    fps=tk.IntVar(root,60); quality=tk.IntVar(root,8)
    encoder=tk.StringVar(root,'mjpeg'); out_width=tk.StringVar(root,'960')
    bitrate=tk.IntVar(root,6); adaptive=tk.BooleanVar(root,False)
    caption(encoding,'Cardboard usa MJPEG. A qualidade JPEG controla o tamanho dos quadros.')
    control_label(encoding,'Largura de saída')
    combo(encoding,out_width,('640','960','1280','1920')).pack(fill='x')
    control_label(encoding,'FPS')
    slider(encoding,fps,5,60,1).pack(fill='x')
    control_label(encoding,'Qualidade JPEG · menor é melhor')
    slider(encoding,quality,2,20,1).pack(fill='x')
    from video_presets import get_preset
    def apply_video_preset(name):
        preset=get_preset(name)
        out_width.set(str(preset.width)); fps.set(preset.fps); quality.set(preset.quality)
    def low_latency():
        apply_video_preset('Baixa latência')
    def game_mode():
        apply_video_preset('Game')
    button(encoding,'Perfil baixa latência',low_latency,True).pack(anchor='w',pady=5)
    button(encoding,'Aplicar modo Game',game_mode,True).pack(anchor='w',pady=5)
    caption(encoding,'Game usa 960 px, 60 FPS, JPEG 7. Reinicie o servidor para aplicar ao vídeo ativo.')
    caption(encoding,'O perfil baixa latência usa 60 FPS. Se houver travamentos, reduza para 30. Reinicie o servidor para aplicar vídeo.')
    caption(encoding,'Perfil Lite: 640 px, 10 FPS e JPEG 12. MJPEG não tem bitrate fixo.')
    probes=[{}]
    video_state=tk.StringVar(root,'Servidor parado')
    session_link=SessionLink()
    def video_options():
        codec='mjpeg'
        code=source_code()
        if not sources.available(code): raise ValueError('Fonte indisponível nesta sessão')
        if code.startswith('wayland'): codec='mjpeg'
        bounds=load_bounds()
        backend=code; capture_size=size.get(); offset=(0,0); window_id=0
        if code=='x11-window':
            if window_var.get() not in window_cache: raise ValueError('Selecione uma janela X11')
            window_id=window_cache[window_var.get()]
            try: capture_size=sources.window_size(window_id)
            except (OSError,subprocess.SubprocessError) as exc: raise ValueError('Janela fechada ou indisponível') from exc
        if code=='steamvr':
            capture_size=f'{bounds[2]}x{bounds[3]}'; offset=bounds[:2]
        elif code=='x11-desktop':
            if not desktop_cache[0]: raise ValueError('Atualize os monitores X11 primeiro')
            capture_size,offset=sources.geometry(*desktop_cache[0]); backend='x11'
        elif code=='x11-monitor':
            if monitor_var.get() not in monitor_cache: raise ValueError('Selecione um monitor X11')
            capture_size,offset=sources.geometry(*monitor_cache[monitor_var.get()]); backend='x11'
        return dict(source=backend,size=capture_size,fps=fps.get(),quality=quality.get(),
                    codec=codec,width=int(out_width.get()),mbps=bitrate.get(),
                    layout='flat' if code=='steamvr' else layout.get(),
                    adaptive=False,offset=offset,window_id=window_id,mask=mask_settings[0],
                    lens=lens_correct.get(),fake_roll=fake_roll.get(),mouse=mouse_settings[0].copy())
    def toggle_video():
        return toggle_server()
    tk.Label(delivery,textvariable=video_state,bg=CARD,fg=WHITE,font=font(11,True),
             wraplength=275,justify='left',anchor='w').pack(fill='x',pady=8)
    video_button=button(delivery,'Iniciar servidor',toggle_video,True)
    video_button.pack(anchor='w',pady=5)
    metrics_state=tk.StringVar(root,'Sem amostras locais')
    tk.Label(delivery,textvariable=metrics_state,bg=CARD,fg=MUTED,font=font(10),
             wraplength=275,justify='left').pack(anchor='w',pady=4)

    def toggle_joint():
        if session_link.linked:
            stop_server()
        elif session_link.activate(lambda:server_running[0],toggle_server,set_tracking,stop_server):
            joint_button.configure(text='Parar servidor + mouse')
    caption(delivery,'As alterações de codificação entram ao reiniciar o vídeo.')
    button(delivery,'Perfil Lite',lambda:lite()).pack(anchor='w',pady=6)

    # Tracking
    grid=page('Rastreamento','Rastreamento','Controle o mouse relativo e a pose do Android.')
    tracking_bar(pinned['Rastreamento'])
    sensors,position=cards(grid,[
        ('Sensores Android','O telefone envia a orientação para o Linux.'),
        ('Calibração','Referência neutra da orientação.')])
    caption(sensors,'O servidor recebe a orientação do Trinus Cardboard. Use Iniciar mouse para convertê-la em movimento.')
    caption(sensors,'A sensibilidade ajusta os eixos. A calibração usa a orientação atual como referência.')
    control_label(sensors,'Suavização dos sensores · %')
    def set_smoothing(value):
        receiver.motion.smoothing=float(value)/100
        mouse_settings[0]['smoothing']=float(value)
    smooth_scale=slider(sensors,smoothing,0,90,5,set_smoothing)
    smooth_scale.pack(fill='x')
    smooth_scale.bind('<ButtonRelease-1>',lambda _e:save_mouse_settings(),add='+')
    smooth_scale.bind('<KeyRelease>',lambda _e:save_mouse_settings(),add='+')
    caption(sensors,'Suavização do mouse. Valores maiores reduzem tremores e acrescentam atraso.')
    tracking_state=tk.StringVar(root,'Aguardando telefone')
    tk.Label(sensors,textvariable=tracking_state,bg=CARD,fg=MUTED,font=font(10)).pack(anchor='w',pady=5)
    mouse_diag=tk.StringVar(root,'Inicie o servidor para diagnosticar os sensores.')
    tk.Label(sensors,textvariable=mouse_diag,bg=CARD,fg=MUTED,font=font(10),
             wraplength=370,justify='left',anchor='w').pack(fill='x',pady=5)
    caption(sensors,'Mova o celular para testar. Se Euler não variar, experimente quaternion em Opções do mouse.')
    caption(position,'O Cardboard legado fornece orientação 3DoF. Posição 6DoF e mãos não são transmitidas por este protocolo.')
    # SteamVR
    grid=page('SteamVR','SteamVR','Integração experimental por display estendido.')
    display,driver,feed=cards(grid,[
        ('Display','Área da saída usada pelo compositor.'),
        ('Driver OpenVR','Registro explícito no SteamVR.'),
        ('Pose','Envie o rastreamento ao driver instalado.')])
    fields=[]
    for name,value in zip(('X','Y','Largura','Altura','IPD em metros'),load_bounds()):
        control_label(display,name)
        var=tk.StringVar(root,str(value))
        field(display,var).pack(fill='x',ipady=4)
        fields.append(var)
    def save_display():
        try:
            save_bounds((int(fields[0].get()),int(fields[1].get()),int(fields[2].get()),
                         int(fields[3].get()),float(fields[4].get())))
            messagebox.showinfo('SteamVR','Área salva. Reinicie o SteamVR após alterar.',parent=root)
        except (OSError,ValueError) as exc: messagebox.showerror('SteamVR',str(exc),parent=root)
    button(display,'Salvar área',save_display,True).pack(anchor='w',pady=9)
    def driver_action(remove):
        tool=filedialog.askopenfilename(parent=root,title='Selecione vrpathreg do SteamVR')
        if not tool: return
        if not messagebox.askyesno('SteamVR','Alterar o registro de drivers deste usuário?',parent=root): return
        try:
            register(tool,remove)
            messagebox.showinfo('SteamVR','Registro atualizado. Reinicie o SteamVR.',parent=root)
        except (OSError,subprocess.SubprocessError) as exc: messagebox.showerror('SteamVR',str(exc),parent=root)
    button(driver,'Registrar driver',lambda:driver_action(False),True).pack(anchor='w',pady=6)
    button(driver,'Remover registro',lambda:driver_action(True)).pack(anchor='w',pady=6)
    caption(driver,'Selecione o utilitário vrpathreg da instalação do SteamVR.')
    feed_enabled=tk.BooleanVar(root,False)
    def toggle_feed():
        if hmd:
            if not feed_enabled.get(): hmd.reset()
            hmd.enabled=feed_enabled.get()
    feed_check=check(feed,'Enviar pose ao driver',feed_enabled,toggle_feed)
    feed_check.pack(anchor='w',pady=6)
    if not hmd: feed_check.configure(state='disabled')
    caption(feed,'Escolha steamvr como fonte de vídeo após configurar a área.')
    caption(feed,'Este transporte envia orientação 3DoF. Mãos e posição 6DoF não são fornecidas pelo Cardboard legado. Reinicie o SteamVR após registrar o driver.')

    # Preferences
    grid=page('Preferências','Preferências','Aparência, hardware e perfis locais.')
    appearance_card,hardware,profiles=cards(grid,[
        ('Aparência','Transparência discreta para a janela.'),
        ('Hardware','Identifique a GPU usada no sistema.'),
        ('Perfis','Salve ou carregue suas configurações.')])
    label(appearance_card,'Opacidade da janela',11,True).pack(anchor='w')
    opacity_slider=slider(appearance_card,opacity,90,100,1,apply_opacity)
    opacity_slider.pack(fill='x')
    opacity_slider.bind('<ButtonRelease-1>',persist_opacity)
    opacity_slider.bind('<KeyRelease>',persist_opacity)
    if not compositor: opacity_slider.configure(state='disabled')
    tk.Label(appearance_card,textvariable=opacity_note,bg=CARD,fg=MUTED,
             font=font(10),wraplength=280,justify='left').pack(anchor='w',pady=5)
    def motion_setting():
        if reduced.get():
            settle()
            badge_anim.cancel()
            badge.configure(highlightbackground=WHITE if last_status[0]=='Telefone ativo' else LINE)
            for reset in hover_resets: reset()
        try: appearance.save_motion(reduced.get())
        except OSError as exc: messagebox.showerror('Aparência',str(exc),parent=root)
    check(appearance_card,'Reduzir movimento',reduced,motion_setting).pack(anchor='w',pady=6)
    caption(appearance_card,'Desativa o deslizamento e as transições de cor.')
    caption(appearance_card,'A opacidade se aplica à janela inteira. O mínimo de 90% preserva a leitura.')
    results=queue.Queue()
    gpu_state=tk.StringVar(root,'GPU ainda não identificada')
    tk.Label(hardware,textvariable=gpu_state,bg=CARD,fg=SOFT,font=font(10),
             wraplength=280,justify='left',anchor='w').pack(fill='x',pady=5)
    def detect():
        detect_button.configure(state='disabled')
        gpu_state.set('Verificando encoders…')
        def work():
            try: results.put((system_gpus(),{'MJPEG por CPU':(True,'')}))
            except Exception as exc: results.put((['Falha: '+str(exc)],{}))
        threading.Thread(target=work,daemon=True).start()
    detect_button=button(hardware,'Detectar GPU',detect,True)
    detect_button.pack(anchor='w',pady=6)
    caption(hardware,'A transmissão Cardboard usa MJPEG. A GPU pode renderizar o jogo normalmente.')
    def lite():
        apply_video_preset('Lite')
        encoder.set('mjpeg'); adaptive.set(False)
        show('Vídeo')
    button(profiles,'Aplicar Lite',lite,True).pack(anchor='w',pady=4)
    def profile(save):
        from profiles import validate
        if not save and server_running[0]:
            messagebox.showerror('Perfil','Pare o vídeo antes de carregar.',parent=root); return
        p=(filedialog.asksaveasfilename(parent=root,defaultextension='.json',filetypes=[('JSON','*.json')])
           if save else filedialog.askopenfilename(parent=root,filetypes=[('JSON','*.json')]))
        if not p: return
        try:
            if save:
                data=validate(dict(sensitivity=receiver.motion.sensitivity,source=source_code(),monitor=monitor_var.get(),
                    size=size.get(),fps=fps.get(),quality=quality.get(),encoder=encoder.get(),
                    width=int(out_width.get()),bitrate=bitrate.get(),layout=layout.get(),adaptive=adaptive.get()))
                Path(p).write_text(json.dumps(data,indent=2),encoding='utf-8')
            else:
                d=validate(json.loads(Path(p).read_text(encoding='utf-8')))
                sensitivity.set(d['sensitivity']); receiver.motion.sensitivity=d['sensitivity']
                set_source(d['source']); monitor_var.set(d.get('monitor','')); source_changed(); size.set(d['size']); fps.set(d['fps']); quality.set(d['quality'])
                encoder.set(d['encoder']); out_width.set(str(d['width'])); bitrate.set(d['bitrate'])
                from cardboard_pipeline import cardboard_layout
                layout.set(cardboard_layout(d['layout'])); adaptive.set(d['adaptive'])
        except (OSError,ValueError) as exc: messagebox.showerror('Perfil',str(exc),parent=root)
    button(profiles,'Salvar perfil',lambda:profile(True)).pack(anchor='w',pady=4)
    button(profiles,'Carregar perfil',lambda:profile(False)).pack(anchor='w',pady=4)
    def shortcut():
        try:
            runpy.run_path(str(Path(__file__).with_name('install-desktop.py')))
            messagebox.showinfo('Larp Trinus','Atalho instalado no menu.',parent=root)
        except (OSError,RuntimeError) as exc: messagebox.showerror('Atalho',str(exc),parent=root)
    button(profiles,'Instalar atalho',shortcut).pack(anchor='w',pady=4)

    import webbrowser
    from help_guide import CARDBOARD_PAGE, CARDBOARD_APK, STEPS, CHECKS
    grid=page('Ajuda','Ajuda','Guia de conexão do PC Linux com o Trinus Cardboard.')
    quick,limits=cards(grid,[('Primeiros passos','Conecte o PC e o celular pela rede local.'),
                             ('Como reconhecer a conexão','Confira o estado no PC e a imagem no celular.')])
    for line in STEPS:
        label(quick,line,11,wraplength=470,justify='left').pack(anchor='w',pady=5,fill='x')
    def open_help_link(url):
        try:
            if not webbrowser.open(url): raise OSError('Nenhum navegador disponível')
        except (OSError,webbrowser.Error) as exc:
            messagebox.showwarning('Link oficial',str(exc)+'\n'+url,parent=root)
    button(quick,'Página oficial do Trinus Cardboard',lambda:open_help_link(CARDBOARD_PAGE)).pack(anchor='w',pady=4)
    button(quick,'Baixar APK oficial',lambda:open_help_link(CARDBOARD_APK)).pack(anchor='w',pady=4)
    for line in CHECKS:
        label(limits,line,11,wraplength=340,justify='left').pack(anchor='w',pady=5,fill='x')

    last_status=[None]
    def connection_indicator(status,active):
        if status==last_status[0]: return
        last_status[0]=status
        badge_anim.cancel()
        if reduced.get():
            badge.configure(highlightbackground=WHITE if active else LINE)
        else:
            start=badge.cget('highlightbackground')
            target=WHITE if active else LINE
            badge_anim.start(220,lambda t:badge.configure(highlightbackground=blend(start,target,t)))
    def tick():
        nonlocal last_scan
        try:
            windows,error=window_results.get_nowait()
            window_busy[0]=False
            window_cache.clear(); window_cache.update(windows)
            window_combo.configure(values=tuple(window_cache))
            if window_var.get() not in window_cache: window_var.set(next(iter(window_cache),''))
            if source_code()=='x11-window':
                source_note.set('Consulta de janelas indisponível.' if error else
                                'Janelas X11 atualizadas.' if windows else 'Nenhuma janela X11 encontrada.')
        except queue.Empty: pass
        try:
            mons,desktop,error=source_results.get_nowait()
            query_busy[0]=False
            if error:
                monitor_cache.clear(); desktop_cache[0]=None
                monitor_combo.configure(values=()); monitor_var.set('')
                source_note.set('Consulta X11 indisponível · '+error)
            else:
                monitor_cache.clear()
                monitor_cache.update({name:(w,h,x,y) for name,w,h,x,y in mons if x>=0 and y>=0})
                desktop_cache[0]=desktop
                monitor_combo.configure(values=tuple(monitor_cache))
                if monitor_var.get() not in monitor_cache: monitor_var.set(next(iter(monitor_cache),''))
                source_note.set('Monitores X11 atualizados.')
        except queue.Empty: pass
        if time.monotonic()-last_scan[0]>2:
            scan_devices(); last_scan[0]=time.monotonic()
        try:
            focused=root.focus_displayof()
            focused=bool(focused and focused.winfo_toplevel()==root)
        except tk.TclError: focused=False
        dev=selected_device()
        for action in reader.poll(dev['path'] if dev else None,focused and shortcut_enabled.get(),
                                  saved_maps.get(dev['id'],controllers.DEFAULT) if dev else controllers.DEFAULT):
            if action=='recenter': recenter()
            elif action=='toggle': toggle_tracking()
        controller_state.set(reader.error or (f"{len(found_devices)} dispositivo(s) · entrada nativa preservada" if found_devices else 'Nenhum controle detectado'))
        active=bool(legacy[0] and legacy[0].state=='Cardboard conectado')
        if legacy[0] and legacy[0].error.startswith('Falha na entrada local'):
            tracking_notice.set(legacy[0].error[:85])
            for b in tracking_buttons: b.configure(text='Iniciar mouse')
        if legacy[0]:
            m=legacy[0].metrics
            metrics_state.set(('Fila local %.1f ms · envio %.1f ms · sensor local %.1f ms' %
                (m.get('frame_queue_ms',0),m.get('send_ms',0),m.get('sensor_local_ms',0)))
                if m else 'Sem amostras locais')
        else: metrics_state.set('Sem amostras locais')
        if legacy[0]:
            status=legacy[0].state
            if legacy[0].error: video_state.set('Cardboard · '+legacy[0].error[:95])
            elif status=='Cardboard conectado': video_state.set('Transmitindo ao Cardboard')
            else: video_state.set('Aguardando cliente Cardboard')
        elif server_running[0]:
            status=pairing_state.get()
        else:
            status='Telefone ativo' if active else 'Servidor parado'
        indicator.set(status); state.set(status)
        detail=legacy[0].sensor_state if legacy[0] else ''
        if legacy[0] and legacy[0].keys:
            if legacy[0].keys.error: detail+=' · '+legacy[0].keys.error
            elif legacy[0].cursor_held: detail+=' · Rotação pausada'
        tracking_state.set(status+(' · '+detail if detail else ''))
        if legacy[0]:
            d=legacy[0].mouse_diagnostics()
            now=time.monotonic()
            def varying(name):
                if not d[name+'_valid']: return 'indisponível'
                return 'variando' if now-d[name+'_changed']<2 else 'sem variação recente'
            mouse_diag.set('Pacotes %d · Euler %s · Quaternion %s · Eventos de mouse %d' %
                           (d['packets'],varying('euler'),varying('quaternion'),d['events']))
        else: mouse_diag.set('Inicie o servidor para diagnosticar os sensores.')
        connection_indicator(status,active)
        try:
            devices,found=results.get_nowait()
            probes[0]=found
            gpu_state.set(' · '.join(devices)+'\n'+(', '.join(k for k,v in found.items() if v[0]) or 'Nenhum encoder disponível'))
            detect_button.configure(state='normal')
        except queue.Empty: pass
        root.after(16,tick)
    def close():
        if server_running[0]: stop_server()
        settle()
        badge_anim.cancel()
        for animator in hover_animators: animator.cancel()
        reader.close()
        if stream[0]: stream[0].close()
        set_tracking(False)
        if hmd and hmd.enabled: hmd.reset()
        root.destroy()
    root.protocol('WM_DELETE_WINDOW',close)
    show('Visão geral')
    tick()
    root.mainloop()
