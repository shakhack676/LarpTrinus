"""Create a Linux virtual pointer only after explicit user activation."""
import threading


class InputGate:
    def __init__(self,factory):
        self.factory=factory
        self.backend=None
        self.lock=threading.RLock()
        self.pressed=set()

    def enable(self):
        with self.lock:
            if self.backend is None: self.backend=self.factory()

    def disable(self):
        with self.lock:
            if self.backend is not None:
                backend,self.backend=self.backend,None
                for code in tuple(self.pressed):
                    try: backend.button(code,False)
                    except OSError: pass
                self.pressed.clear()
                backend.close()

    def move(self,x,y):
        with self.lock:
            if self.backend is None: return False
            self.backend.move(x,y)
            return True

    def button(self,code,down):
        with self.lock:
            if self.backend is None: return
            if down and code not in self.pressed:
                self.backend.button(code,True);self.pressed.add(code)
            elif not down and code in self.pressed:
                self.backend.button(code,False);self.pressed.discard(code)

    def close(self): self.disable()
