#!/usr/bin/python3
"""Wayland ScreenCast portal -> PipeWire -> raw frames -> ffmpeg MJPEG.
Run with the system Python (PyGObject/GStreamer). Portal prompts for consent.
"""
import os
import signal
import subprocess
import sys
import time
import uuid
import gi
gi.require_version('Gst', '1.0')
from gi.repository import Gio, GLib, Gst
from capture_cursor import portal_cursor_options

DEST = 'org.freedesktop.portal.Desktop'
PATH = '/org/freedesktop/portal/desktop'
IFACE = 'org.freedesktop.portal.ScreenCast'


def options(**values):
    return GLib.Variant('a{sv}', {k: GLib.Variant(t, v) for k, (t, v) in values.items()})


def token():
    return 'larp' + uuid.uuid4().hex


def request(bus, method, params):
    loop = GLib.MainLoop()
    result = {}
    expected = [None]
    def response(_conn, _sender, path, _iface, _signal, data, *_):
        if path == expected[0]:
            result['data'] = data.unpack()
            loop.quit()
    sub = bus.signal_subscribe(DEST, 'org.freedesktop.portal.Request', 'Response',
                               None, None, Gio.DBusSignalFlags.NONE, response, None)
    timeout = 0
    try:
        reply = bus.call_sync(DEST, PATH, IFACE, method, params, GLib.VariantType.new('(o)'),
                              Gio.DBusCallFlags.NONE, 30000, None)
        expected[0] = reply.unpack()[0]
        def expired():
            result['timeout'] = True
            loop.quit()
            return False
        timeout = GLib.timeout_add_seconds(120, expired)
        loop.run()
        if 'data' not in result or result['data'][0] != 0:
            raise RuntimeError('Captura cancelada ou sem autorização')
        return result['data'][1]
    finally:
        if timeout and 'timeout' not in result: GLib.source_remove(timeout)
        bus.signal_unsubscribe(sub)


def main():
    fps, quality = map(int, sys.argv[1:3])
    source_type=int(sys.argv[3]) if len(sys.argv)>3 else 1
    width=int(sys.argv[4]) if len(sys.argv)>4 else 640
    raw=len(sys.argv)>5 and sys.argv[5]=='raw'
    if width not in (640, 960, 1280, 1920):
        raise ValueError('Largura inválida')
    height=width*9//16
    if source_type not in (1,2): raise ValueError('Fonte de portal inválida')
    if not 5 <= fps <= 60 or not 2 <= quality <= 20:
        raise ValueError('Configuração inválida')
    Gst.init(None)
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    session = None
    pipeline = None
    encoder = None
    running = True
    def stop(*_):
        nonlocal running
        running = False
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        try:
            available=bus.call_sync(DEST, PATH, 'org.freedesktop.DBus.Properties', 'Get',
                GLib.Variant('(ss)', (IFACE, 'AvailableSourceTypes')), GLib.VariantType.new('(v)'),
                Gio.DBusCallFlags.NONE, 3000, None).unpack()[0]
        except Exception:
            available=1
        if not available & source_type:
            raise RuntimeError('Tipo de fonte indisponível no portal')
        t = token()
        result = request(bus, 'CreateSession', GLib.Variant('(a{sv})', ({
            'handle_token': GLib.Variant('s', t),
            'session_handle_token': GLib.Variant('s', token())},)))
        session = result['session_handle']
        try:
            available=bus.call_sync(DEST, PATH, 'org.freedesktop.DBus.Properties', 'Get',
                GLib.Variant('(ss)', (IFACE, 'AvailableCursorModes')), GLib.VariantType.new('(v)'),
                Gio.DBusCallFlags.NONE, 3000, None).unpack()[0]
        except Exception:
            available=None
        opts={'handle_token': GLib.Variant('s', token()), 'types': GLib.Variant('u', source_type),
              'multiple': GLib.Variant('b', False)}
        opts.update({k:GLib.Variant(t,v) for k,(t,v) in portal_cursor_options(available).items()})
        request(bus, 'SelectSources', GLib.Variant('(oa{sv})', (session, opts)))
        result = request(bus, 'Start', GLib.Variant('(osa{sv})', (session, '', {
            'handle_token': GLib.Variant('s', token())})))
        node, properties = result['streams'][0]
        node = int(node)
        serial = properties.get('pipewire-serial')
        target = f'target-object={int(serial)}' if serial is not None else f'path={node}' 
        reply, fds = bus.call_with_unix_fd_list_sync(
            DEST, PATH, IFACE, 'OpenPipeWireRemote', GLib.Variant('(oa{sv})', (session, {})),
            GLib.VariantType.new('(h)'), Gio.DBusCallFlags.NONE, 30000, None, None)
        fd = fds.get(reply.unpack()[0])
        if raw:
            sink='fdsink name=output fd=1 sync=false'
        else:
            encoder = subprocess.Popen([
                'ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error',
                '-f', 'rawvideo', '-pixel_format', 'rgb24', '-video_size', f'{width}x{height}',
                '-framerate', str(fps), '-i', 'pipe:0', '-an', '-q:v', str(quality),
                '-c:v', 'mjpeg', '-threads', '1', '-flush_packets', '1', '-f', 'image2pipe', 'pipe:1'
            ], stdin=subprocess.PIPE, stdout=sys.stdout.buffer)
            sink=f'fdsink name=output fd={encoder.stdin.fileno()} sync=false'
        # Drop stale PipeWire buffers if conversion cannot keep up.
        pipeline = Gst.parse_launch(
            f'pipewiresrc fd={fd} {target} ! '
            'queue max-size-buffers=1 max-size-bytes=0 max-size-time=0 leaky=downstream ! '
            f'videoconvert ! videoscale ! videorate ! '
            f'video/x-raw,format=RGB,width={width},height={height},framerate={fps}/1 ! {sink}')
        received = [False]
        def first_buffer(pad, info):
            received[0] = True
            return Gst.PadProbeReturn.REMOVE
        pipeline.get_by_name('output').get_static_pad('sink').add_probe(Gst.PadProbeType.BUFFER, first_buffer)
        pipeline.set_state(Gst.State.PLAYING)
        started = time.monotonic()
        gstbus = pipeline.get_bus()
        while running and (encoder is None or encoder.poll() is None):
            if not received[0] and time.monotonic() - started > 15:
                raise RuntimeError('O portal não entregou quadros em 15 segundos')
            msg = gstbus.timed_pop_filtered(100 * Gst.MSECOND, Gst.MessageType.ERROR | Gst.MessageType.EOS)
            if msg:
                if msg.type == Gst.MessageType.ERROR:
                    raise RuntimeError(str(msg.parse_error()))
                break
    finally:
        if pipeline: pipeline.set_state(Gst.State.NULL)
        if encoder:
            encoder.terminate()
            try: encoder.wait(timeout=2)
            except subprocess.TimeoutExpired: encoder.kill(); encoder.wait()
        if session:
            try:
                bus.call_sync(DEST, session, 'org.freedesktop.portal.Session', 'Close',
                              None, None, Gio.DBusCallFlags.NONE, 1000, None)
            except Exception: pass
        if 'fd' in locals(): os.close(fd)


if __name__ == '__main__':
    runtime = os.environ.get('XDG_RUNTIME_DIR')
    if runtime:
        try:
            log = os.open(os.path.join(runtime, 'larp-trinus', 'capture-errors.log'),
                          os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            sys.stderr = os.fdopen(log, 'w', buffering=1)
        except OSError:
            pass
    main()
