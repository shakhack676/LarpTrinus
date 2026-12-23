"""Native Windows relative pointer backend."""
import ctypes
from ctypes import wintypes

class WindowsInput:
    def __init__(self):
        class Mouse(ctypes.Structure):
            _fields_=[('dx',wintypes.LONG),('dy',wintypes.LONG),('mouseData',wintypes.DWORD),
                      ('dwFlags',wintypes.DWORD),('time',wintypes.DWORD),('dwExtraInfo',ctypes.c_size_t)]
        class Union(ctypes.Union):
            _fields_=[('mi',Mouse)]
        class Input(ctypes.Structure):
            _anonymous_=('u',)
            _fields_=[('type',wintypes.DWORD),('u',Union)]
        self.Mouse,self.Input=Mouse,Input
        self.send=ctypes.WinDLL('user32',use_last_error=True).SendInput
        self.send.argtypes=(wintypes.UINT,ctypes.POINTER(Input),ctypes.c_int)
        self.send.restype=wintypes.UINT

    def move(self,x,y):
        if not (x or y): return
        item=self.Input()
        item.type=0
        item.mi=self.Mouse(x,y,0,1,0,0)
        if self.send(1,ctypes.byref(item),ctypes.sizeof(item)) != 1:
            raise OSError(ctypes.get_last_error(),'SendInput failed')

    def close(self): pass
