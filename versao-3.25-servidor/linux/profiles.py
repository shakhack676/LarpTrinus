"""Validated, user-selected local profiles."""
import json
import re

DEFAULT = dict(sensitivity=800, source='x11', size='1280x720', fps=15, quality=7, encoder='mjpeg', width=960, bitrate=6, layout='mono', adaptive=False)


def validate(data):
    if not isinstance(data, dict):
        raise ValueError('Perfil inválido')
    result = {**DEFAULT, **{k: data[k] for k in DEFAULT if k in data}}
    if result['source'] not in ('x11', 'x11-desktop', 'x11-monitor', 'x11-window', 'wayland', 'wayland-window', 'steamvr', 'test') or not isinstance(result['size'], str) or not re.fullmatch(
            r'[1-9][0-9]{1,3}x[1-9][0-9]{1,3}', result['size']):
        raise ValueError('Fonte ou tamanho inválido')
    for name, low, high in [('sensitivity', 50, 3000), ('fps', 5, 60), ('quality', 2, 20)]:
        value = result[name]
        if type(value) not in (float, int) or not low <= value <= high:
            raise ValueError('Valor inválido: ' + name)
    if result['encoder'] not in ('auto','mjpeg','h264_nvenc','h264_amf','h264_qsv','libx264'):
        raise ValueError('Encoder inválido')
    if result['width'] not in (640,960,1280,1920) or type(result['bitrate']) != int or not 1<=result['bitrate']<=40:
        raise ValueError('Qualidade inválida')
    if result['layout'] not in ('flat','mono','sbs','fake') or type(result['adaptive']) != bool:
        raise ValueError('Modo inválido')
    if 'monitor' in data:
        if not isinstance(data['monitor'],str) or len(data['monitor'])>128: raise ValueError('Monitor inválido')
        result['monitor']=data['monitor']
    return result
