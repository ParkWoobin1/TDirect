"""Stage only the JLPT application for GitHub Pages."""
import hashlib, json, pathlib, shutil, struct, zlib
src=pathlib.Path(__file__).resolve().parent
out=pathlib.Path("_jlpt_site/jlpt-n2-study")
out.mkdir(parents=True, exist_ok=True)
names=("index.html","manifest.webmanifest","sw.js","build-pwa.py")
version=hashlib.sha256(b"".join((src/n).read_bytes() for n in names)).hexdigest()[:16]
for name in names[:3]:
    content=(src/name).read_text(encoding="utf-8").replace("__JLPT_BUILD_ID__",version)
    (out/name).write_text(content,encoding="utf-8")
(out/"version.json").write_text(json.dumps({"version":version}),encoding="utf-8")
def icon(size):
    def chunk(tag, data):
        return struct.pack(">I",len(data))+tag+data+struct.pack(">I",zlib.crc32(tag+data)&0xffffffff)
    # N2 lettering on navy, inside maskable safe area.
    def pixel(x,y):
        x=x/size; y=y/size
        n=(.24<=x<=.30 and .31<=y<=.69) or (.45<=x<=.51 and .31<=y<=.69) or (.28<=x<=.47 and .31<=y<=.69 and abs(x-(.28+(y-.31)*.46))<.035)
        two=(.57<=x<=.76 and (.31<=y<=.37 or .47<=y<=.53 or .63<=y<=.69)) or (.70<=x<=.76 and .35<=y<=.50) or (.57<=x<=.63 and .50<=y<=.65)
        return bytes((255,255,255) if n or two else (25,61,88))
    raw=b"".join(b"\x00"+b"".join(pixel(x,y) for x in range(size)) for y in range(size))
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",size,size,8,2,0,0,0))+chunk(b"IDAT",zlib.compress(raw))+chunk(b"IEND",b"")
for name,size in (("icon-192.png",192),("icon-512.png",512),("apple-touch-icon.png",180)):
    (out/name).write_bytes(icon(size))
pathlib.Path("_jlpt_site/index.html").write_text('<!doctype html><html lang="ko"><meta charset="utf-8"><meta http-equiv="refresh" content="0;url=./jlpt-n2-study/"><title>JLPT N2</title><a href="./jlpt-n2-study/">JLPT N2 학습 열기</a></html>',encoding="utf-8")
pathlib.Path("_jlpt_site/.nojekyll").touch()
print("JLPT PWA build:",version)
