#!/usr/bin/env python3
"""Audit a RootHide Debian package without dpkg-deb."""
import gzip, lzma, pathlib, subprocess, sys, tarfile, tempfile

def ar_members(path):
    data = pathlib.Path(path).read_bytes()
    if not data.startswith(b'!<arch>\n'): raise ValueError('not a Debian ar archive')
    out = {}; pos = 8
    while pos < len(data):
        h = data[pos:pos+60]
        if len(h) != 60 or h[58:60] != b'`\n': raise ValueError('invalid ar header')
        name = h[:16].decode('ascii').strip().rstrip('/')
        size = int(h[48:58].decode('ascii').strip()); pos += 60
        out[name] = data[pos:pos+size]; pos += size + (size & 1)
    return out

def unpack(raw):
    if raw.startswith(b'\xfd7zXZ\x00'): return lzma.decompress(raw)
    if raw.startswith(b'\x1f\x8b'): return gzip.decompress(raw)
    if raw.startswith(b'BZh'):
        import bz2
        return bz2.decompress(raw)
    if raw.startswith(b'\x28\xb5\x2f\xfd'):
        import zstandard
        return zstandard.ZstdDecompressor().decompress(raw)
    if len(raw) >= 13 and raw[0] < 225:
        prop = raw[0]
        lc = prop % 9
        prop //= 9
        lp = prop % 5
        pb = prop // 5
        dictionary = int.from_bytes(raw[1:5], 'little')
        return lzma.decompress(raw[13:], format=lzma.FORMAT_RAW,
            filters=[{'id': lzma.FILTER_LZMA1, 'dict_size': dictionary,
                      'lc': lc, 'lp': lp, 'pb': pb}])
    return raw

def tar_file(raw, wanted):
    with tempfile.NamedTemporaryFile() as f:
        f.write(unpack(raw)); f.flush()
        with tarfile.open(f.name, 'r:*') as t:
            hits = [m for m in t.getmembers() if m.name.lstrip('./') == wanted or m.name.endswith('/'+wanted)]
            if len(hits) != 1: raise ValueError(f'expected one {wanted}; found {len(hits)}')
            return t.extractfile(hits[0]).read(), hits[0]

def main(path):
    ar = ar_members(path)
    ctlraw = next(v for k,v in ar.items() if k.startswith('control.tar'))
    dataraw = next(v for k,v in ar.items() if k.startswith('data.tar'))
    ctl, _ = tar_file(ctlraw, 'control')
    fields = {}
    for line in ctl.decode().splitlines():
        if line and not line[0].isspace() and ':' in line:
            k,v = line.split(':',1); fields[k.strip()] = v.strip()
    expected = {'Package':'com.witchan.ios-mcp','Version':'1.2.9+loopback.1','Architecture':'iphoneos-arm64e'}
    for k,v in expected.items(): assert fields.get(k) == v, (k, fields.get(k), v)
    payload, member = tar_file(dataraw, 'ios-mcp.dylib')
    with tempfile.NamedTemporaryFile(suffix='.dylib') as f:
        f.write(payload); f.flush()
        info = subprocess.check_output(['lipo','-info',f.name], text=True)
        subprocess.check_call(['lipo', f.name, '-verify_arch', 'arm64e'])
        s = subprocess.check_output(['strings',f.name], text=True, errors='replace')
        assert '1.2.9+loopback.1' in s and '127.0.0.1:<server-port>' in s
        assert 'device-ip:<server-port>' not in s
    print('DEB audit passed:', *(f'{k}={fields[k]}' for k in expected))
    print('payload:', member.name, len(payload), info.strip())
if __name__ == '__main__': main(sys.argv[1])
