"""Loudspeakers and volume of this Mac, through CoreAudio. Nothing to install, and it takes milliseconds."""
import ctypes
import re
import struct

CA = CF = None
SYSTEM = 1


class Address(ctypes.Structure):
    _fields_ = [('selector', ctypes.c_uint32), ('scope', ctypes.c_uint32), ('element', ctypes.c_uint32)]


def code(text):
    return struct.unpack('>I', text.encode())[0]


def _load():
    global CA, CF
    if CA is None:
        CF = ctypes.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
        CF.CFStringGetCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
        CF.CFRelease.argtypes = [ctypes.c_void_p]
        CA = ctypes.CDLL('/System/Library/Frameworks/CoreAudio.framework/CoreAudio')


def _get(device, selector, kind, scope='glob', element=0):
    """One value, or None when the device does not have it."""
    a, v, n = Address(code(selector), code(scope), element), kind(), ctypes.c_uint32(ctypes.sizeof(kind))
    return None if CA.AudioObjectGetPropertyData(device, ctypes.byref(a), 0, None, ctypes.byref(n), ctypes.byref(v)) else v


def _set(device, selector, value, scope='glob', element=0):
    a = Address(code(selector), code(scope), element)
    return not CA.AudioObjectSetPropertyData(device, ctypes.byref(a), 0, None, ctypes.sizeof(value), ctypes.byref(value))


def _size(device, selector, scope='glob'):
    a, n = Address(code(selector), code(scope), 0), ctypes.c_uint32()
    return 0 if CA.AudioObjectGetPropertyDataSize(device, ctypes.byref(a), 0, None, ctypes.byref(n)) else n.value


def _name(device):
    s = _get(device, 'lnam', ctypes.c_void_p)
    if not s or not s.value:
        return ''
    b = ctypes.create_string_buffer(256)
    CF.CFStringGetCString(s, b, 256, 0x08000100)
    CF.CFRelease(s)
    return b.value.decode(errors='replace')


def _channels(device):
    return [e for e in (0, 1, 2) if _get(device, 'volm', ctypes.c_float, 'outp', e) is not None]


def status():
    """Every loudspeaker with its volume in percent, None where it has no volume of its own."""
    _load()
    ids = (ctypes.c_uint32 * (_size(SYSTEM, 'dev#') // 4))()
    a, n = Address(code('dev#'), code('glob'), 0), ctypes.c_uint32(ctypes.sizeof(ids))
    CA.AudioObjectGetPropertyData(SYSTEM, ctypes.byref(a), 0, None, ctypes.byref(n), ctypes.byref(ids))
    now = _get(SYSTEM, 'dOut', ctypes.c_uint32)
    out = []
    for d in ids:
        if not _size(d, 'stm#', 'outp'):
            continue
        levels = [_get(d, 'volm', ctypes.c_float, 'outp', e).value for e in _channels(d)]
        mute = _get(d, 'mute', ctypes.c_uint32, 'outp')
        out.append({'id': d, 'name': _name(d), 'in_use': bool(now and now.value == d),
                    'volume': round(100 * max(levels)) if levels else None, 'muted': bool(mute and mute.value)})
    return out


def pick(devices, words):
    """The one device he means, or None when it is unclear."""
    words = words.lower()
    if re.search(r'\b(?:laptop|macbook|built.?in|internal|mac)\b', words):
        words = 'macbook'
    want = set(re.findall(r'\w{2,}', words)) - {'the', 'my', 'to', 'speaker', 'speakers', 'headset', 'headphones', 'pro'}
    score = [(len(want & set(re.findall(r'\w{2,}', d['name'].lower()))), d) for d in devices]
    best = max((s for s, _ in score), default=0)
    found = [d for s, d in score if s == best]
    return found[0] if best and len(found) == 1 else None


def use(device):
    return _set(SYSTEM, 'dOut', ctypes.c_uint32(device['id']))


def volume(device, percent):
    v = ctypes.c_float(min(max(percent, 0), 100) / 100)
    elements = _channels(device['id'])
    elements = [0] if 0 in elements else elements
    if percent > 0 and device['muted']:
        _set(device['id'], 'mute', ctypes.c_uint32(0), 'outp')
    return bool(elements) and all([_set(device['id'], 'volm', v, 'outp', e) for e in elements])
