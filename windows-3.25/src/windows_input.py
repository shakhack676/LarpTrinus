"""Win32 relative mouse events. No global input settings are modified."""
import ctypes

# Fixed-width Win32 types also allow layout tests on non-Windows hosts.
LONG=ctypes.c_int32
DWORD=ctypes.c_uint32
UINT=ctypes.c_uint32
class MouseInput(ctypes.Structure):
    _fields_=[('dx',LONG),('dy',LONG),('mouseData',DWORD),('dwFlags',DWORD),
              ('time',DWORD),('dwExtraInfo',ctypes.c_size_t)]
class KeyboardInput(ctypes.Structure):
    _fields_=[('wVk',ctypes.c_uint16),('wScan',ctypes.c_uint16),('dwFlags',DWORD),
              ('time',DWORD),('dwExtraInfo',ctypes.c_size_t)]
class HardwareInput(ctypes.Structure):
    _fields_=[('uMsg',DWORD),('wParamL',ctypes.c_uint16),('wParamH',ctypes.c_uint16)]
class InputUnion(ctypes.Union):
    _fields_=[('mi',MouseInput),('ki',KeyboardInput),('hi',HardwareInput)]
class Input(ctypes.Structure):
    _anonymous_=('u',)
    _fields_=[('type',DWORD),('u',InputUnion)]


def mouse_event(x=0,y=0,flags=1):
    item=Input()
    item.type=0
    item.mi=MouseInput(x,y,0,flags,0,0)
    return item


class WindowsInput:
    def __init__(self,send=None):
        if send is None:
            send=ctypes.WinDLL('user32',use_last_error=True).SendInput
            send.argtypes=(UINT,ctypes.POINTER(Input),ctypes.c_int)
            send.restype=UINT
        self.send=send

    def emit(self,item):
        if self.send(1,ctypes.byref(item),ctypes.sizeof(Input))!=1:
            raise OSError('SendInput falhou. A proteção de integridade do Windows pode bloquear a entrada.')

    def move(self,x,y):
        if x or y: self.emit(mouse_event(x,y))

    def button(self,code,down):
        flags={0x110:(2,4),0x111:(8,16),0x112:(32,64)}
        if code not in flags: raise ValueError('Botão inválido')
        self.emit(mouse_event(flags=flags[code][0 if down else 1]))

    def close(self): pass
