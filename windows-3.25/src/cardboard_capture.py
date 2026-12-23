"""Read complete JPEG frames from an FFmpeg pipe."""
import os

def units(stream,codec='mjpeg'):
    if codec!='mjpeg': raise ValueError('Somente MJPEG')
    buf=bytearray()
    while True:
        chunk=os.read(stream.fileno(),65536)
        if not chunk: return
        buf.extend(chunk)
        while True:
            start=buf.find(b'\xff\xd8')
            if start<0:
                if len(buf)>1: del buf[:-1]
                break
            end=buf.find(b'\xff\xd9',start+2)
            if end<0:
                if start: del buf[:start]
                break
            yield bytes(buf[start:end+2])
            del buf[:end+2]
        if len(buf)>16*1024*1024: raise ValueError('Quadro JPEG excedeu o limite')
