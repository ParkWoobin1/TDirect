"""Stage only the JLPT application for GitHub Pages."""
import hashlib, json, pathlib, shutil, struct, zlib
src=pathlib.Path(__file__).resolve().parent
out=pathlib.Path("_jlpt_site/jlpt-n2-study")
out.mkdir(parents=True, exist_ok=True)
daily_files=sorted(src.glob("daily-lessons-????-??.json"))
names=("index.html","manifest.webmanifest","sw.js","build-pwa.py")
days=[]
for f in daily_files:
    payload=json.loads(f.read_text(encoding="utf-8"))
    assert payload.get("schema")==1 and isinstance(payload.get("days"),list), f"Invalid daily schema: {f}"
    for d in payload["days"]:
        assert isinstance(d["day"],int) and d["day"]>=1 and d["date"].startswith(f.stem[-7:]), f"Invalid day/date: {d}"
        assert len(d["vocab"])==20 and all(len(v)==3 and all(v) for v in d["vocab"])
        words={v[0] for v in d["vocab"]}
        assert len(words)==20 and len(d["reading"])==2 and len(d["grammar"]) in (8,20)
        extra_words=set(words)
        for group in d.get("extraVocab",[]):
            assert group["title"] and isinstance(group["words"],list) and group["words"]
            for v in group["words"]:
                assert len(v)==3 and all(v) and v[0] not in extra_words, (d["day"],v)
                extra_words.add(v[0])
        designated=[]
        for p in d["reading"]:
            assert len(p["targets"])==10 and len(p["questions"])==2 and p["text"] and p["translation"]
            for word,surface in p["targets"]:
                assert word in words and surface and surface in p["text"], (d["day"],word,surface)
                designated.append(word)
        assert len(designated)==20 and set(designated)==words, f"Missing or duplicate target: DAY {d['day']}"
        for q in [q for p in d["reading"] for q in p["questions"]]+d["grammar"]:
            assert q["q"] and len(q["options"])==4 and len(set(q["options"]))==4 and type(q["a"]) is int and 0<=q["a"]<4 and q["explanation"]
        assert all(q["form"] and q["translation"] for q in d["grammar"]) and d["listening"]
        days.append(d)
days.sort(key=lambda d:d["day"])
assert days and len({d["date"] for d in days})==len(days) and [d["day"] for d in days]==list(range(1,len(days)+1)), "Daily lesson dates/IDs must be unique and sequential"
# Use only independently checked readings and content-addressed MP3 files.
# Legacy recordings are retained in git for rollback, not published.
manifest=src/"reading-audio"/"readings.json"
records=json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else []
assert len({(r["day"],r["reading"]) for r in records})==len(records), "Duplicate audio reading"
record_by_id={(r["day"],r["reading"]):r for r in records}
audio_files=[]
credit_names=set()
for d in days:
    for i,p in enumerate(d["reading"],1):
        p.pop("audio",None)
        p.pop("readingKana",None)
        p.pop("audioEngine",None)
        r=record_by_id.get((d["day"],i))
        if not r or not r.get("reading_verified"):
            continue
        original_hash=hashlib.sha256(p["text"].encode("utf-8")).hexdigest()
        assert r["source_sha256"]==original_hash, f"Stale audio reading: DAY {d['day']} R{i}"
        assert r["kana"] and p["text"].count("。")==r["kana"].count("。")
        audio_hash=r["audio_sha256"]
        assert len(audio_hash)==64 and all(c in "0123456789abcdef" for c in audio_hash)
        rel=pathlib.Path("reading-audio")/f"day{d['day']}-r{i}-{original_hash[:16]}-{audio_hash[:16]}.mp3"
        assert r["path"]==rel.as_posix() and (src/rel).is_file(), f"Missing reviewed MP3: {rel}"
        audio=src/rel
        assert hashlib.sha256(audio.read_bytes()).hexdigest()==audio_hash, f"Audio hash mismatch: {rel}"
        p["readingKana"]=r["kana"]
        p["audio"]=rel.as_posix()
        engine=r.get("engine","Open JTalk / HTS Voice Mei")
        assert engine in ("VOICEVOX Nemo","Open JTalk / HTS Voice Mei"),f"Unknown voice engine: {engine}"
        p["audioEngine"]=engine
        if engine=="VOICEVOX Nemo":
            assert r.get("phoneme_sha256") and r.get("query_sha256") and r.get("phoneme_count",0)>0
            credit_names.add("LICENSE-Nemo.txt")
        else:
            credit_names.add("LICENSE-Mei.txt")
        target=out/rel
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(audio,target)
        audio_files.append(audio)
credits=[src/"reading-audio"/name for name in sorted(credit_names)]
for credit in credits:
    assert credit.is_file()
    shutil.copyfile(credit,out/"reading-audio"/credit.name)
version=hashlib.sha256(b"".join((src/n).read_bytes() for n in names)+b"".join(f.read_bytes() for f in daily_files)+b"".join(f.read_bytes() for f in audio_files)+(manifest.read_bytes() if manifest.exists() else b"")+b"".join(credit.read_bytes() for credit in credits)).hexdigest()[:16]
(out/"daily-lessons.json").write_text(json.dumps({"schema":1,"days":days},ensure_ascii=False,separators=(",",":")),encoding="utf-8")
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
