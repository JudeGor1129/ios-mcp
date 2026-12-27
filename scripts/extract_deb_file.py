#!/usr/bin/env python3
"""Extract one file from a Debian data archive."""
import gzip, lzma, pathlib, sys, tarfile, tempfile

def unpack(raw):
    if raw.startswith(b'\xfd7zXZ\x00'): return lzma.decompress(raw)
    if len(raw) >= 13 and raw[0] < 225:
        prop=raw[0]; lc=prop%9; prop//=9; lp=prop%5; pb=prop//5
        dictionary=int.from_bytes(raw[1:5],'little')
        return lzma.decompress(raw[13:],format=lzma.FORMAT_RAW,
            filters=[{'id':lzma.FILTER_LZMA1,'dict_size':dictionary,'lc':lc,'lp':lp,'pb':pb}])
    if raw.startswith(b'\x1f\x8b'): return gzip.decompress(raw)
    if raw.startswith(b'BZh'):
        import bz2
        return bz2.decompress(raw)
    if raw.startswith(b'\x28\xb5\x2f\xfd'):
        import zstandard
        return zstandard.ZstdDecompressor().decompress(raw)
    return raw

def main(deb, wanted, dest):
    data = pathlib.Path(deb).read_bytes()
    if not data.startswith(b'!<arch>\n'): raise ValueError('not an ar archive')
    pos=8; ar={}
    while pos < len(data):
        h=data[pos:pos+60]
        if len(h)!=60 or h[58:60]!=b'`\n': raise ValueError('bad ar header')
        name=h[:16].decode().strip().rstrip('/'); size=int(h[48:58].decode().strip()); pos+=60
        ar[name]=data[pos:pos+size]; pos+=size+(size&1)
    raw=next(v for k,v in ar.items() if k.startswith('data.tar'))
    with tempfile.NamedTemporaryFile() as f:
        f.write(unpack(raw)); f.flush()
        with tarfile.open(f.name,'r:*') as t:
            hits=[m for m in t.getmembers() if m.name==wanted or m.name.endswith('/'+wanted)]
            if len(hits)!=1: raise ValueError(f'expected one {wanted}; found {len(hits)}')
            pathlib.Path(dest).write_bytes(t.extractfile(hits[0]).read())
            print('extracted',hits[0].name,hits[0].size)
if __name__=='__main__': main(*sys.argv[1:])
