#!/usr/bin/env python3
"""Explicit per-user menu installation for the AppImage or source checkout."""
import os
from pathlib import Path
import sys

base=Path(__file__).resolve().parent
appimage=os.environ.get('APPIMAGE')
def quote(value):
    return '"' + value.replace('\\','\\\\').replace('"','\\"').replace('`','\\`').replace('$','\\$').replace('%','%%') + '"'
command=quote(str(Path(appimage).resolve())) if appimage else quote(sys.executable)+' '+quote(str(base/'cardboard_app.py'))
directory=Path(os.environ.get('XDG_DATA_HOME',str(Path.home()/'.local/share')))/'applications'
directory.mkdir(parents=True,exist_ok=True)
entry=directory/'org.larptrinus.desktop'
content=('[Desktop Entry]\nType=Application\nName=Larp Trinus\nComment=Servidor Cardboard\n'
         'Exec='+command+'\nIcon=input-mouse\nTerminal=false\nCategories=Utility;\n')
if entry.exists() and entry.read_text(encoding='utf-8')!=content:
    raise FileExistsError(f'Atalho existente preservado: {entry}')
entry.write_text(content,encoding='utf-8')
entry.chmod(0o644)
print(f'Atalho instalado em {entry}')
