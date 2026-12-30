"""Render reading audio only after manually reviewed kana matches actual Open JTalk token readings.

Install pyopenjtalk-plus==0.4.1.post11 and SudachiPy in an isolated environment.
Set PYTHONPATH to that environment if necessary. FFmpeg and numpy/scipy required.
readings.json is reviewed input; add each future passage with day, reading, kana,
checks, and explicit overrides if needed. This generator refuses mismatches.
"""
import argparse, hashlib, json, pathlib, re, subprocess, tempfile
import numpy as np
from scipy.io import wavfile
import pyopenjtalk as jt

ROOT=pathlib.Path(__file__).resolve().parent
DIR=ROOT/'reading-audio'
MANIFEST=DIR/'readings.json'
CREDIT='HTS Voice Mei - MMDAgent Project Team, Nagoya Institute of Technology, Department of Computer Science (c) 2009-2013; CC BY 3.0 https://creativecommons.org/licenses/by/3.0/'
def sha(b): return hashlib.sha256(b).hexdigest()
def kata(text): return ''.join(chr(ord(ch)+96) if 'ぁ'<=ch<='ゖ' else ch for ch in text).replace('。','、')
def get_features(source, record):
    features=jt.run_frontend(source,use_sudachi_kanji_yomi=False,predict_nani=False)
    # Reviewed contextual homographs. Keep original morphological context.
    for fix in record.get('overrides',[]):
        matches=[f for f in features if f['string']==fix['surface'] and f['read']==fix['from']]
        if len(matches)!=fix.get('count',1): raise ValueError((record['day'],record['reading'],fix,'unexpected token'))
        for f in matches:
            f.update(read=fix['to'],pron=fix['pron'],mora_size=fix['mora'],acc=fix['accent'])
    reading=''.join(f['read'] if f['read'] not in ('*','',None) else f['string'] for f in features)
    if kata(record['kana'])!=kata(reading): raise ValueError((record['day'],record['reading'],'reviewed kana mismatch',reading,kata(record['kana'])))
    # Verify the engine pronounces written topic/direction particles, not their literal kana.
    for f in features:
        if f['pos']=='助詞' and f['string'] in ('は','へ'):
            expected={'は':'ワ','へ':'エ'}[f['string']]
            if f['pron']!=expected: raise ValueError((record['day'],record['reading'],'particle',f))
    return features
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--day',type=int);args=ap.parse_args()
    sources={(d['day'],i):p['text'] for file in sorted(ROOT.glob('daily-lessons-????-??.json')) for d in json.loads(file.read_text(encoding='utf8'))['days'] for i,p in enumerate(d['reading'],1)}
    records=json.loads(MANIFEST.read_text(encoding='utf-8-sig'))
    assert len({(r['day'],r['reading']) for r in records})==len(records)
    expected={(d,i) for d,i in sources if args.day is None or args.day==d}
    selected=[r for r in records if (r['day'],r['reading']) in expected]
    assert {(r['day'],r['reading']) for r in selected}==expected,'Missing reviewed readings'
    for record in selected:
        key=(record['day'],record['reading'])
        source=sources[key]
        assert re.fullmatch(r'[\u3041-\u3096\u30A1-\u30FAー、。！？!?・\s]+',record['kana'])
        assert source.count('。')==record['kana'].count('。')
        feats=get_features(source,record)
        labels=jt.make_label(feats)
        assert labels
        waveform,sr=jt.synthesize(labels,speed=.94)
        assert sr==48000 and np.isfinite(waveform).all() and len(waveform)/sr>8
        peak=float(np.max(np.abs(waveform)));assert peak>1
        pcm=(waveform/peak*28000).astype(np.int16)
        with tempfile.TemporaryDirectory() as folder:
            wav=pathlib.Path(folder)/'speech.wav';mp3=pathlib.Path(folder)/'speech.mp3'
            wavfile.write(wav,sr,pcm)
            subprocess.run(['ffmpeg','-v','error','-y','-i',str(wav),'-ac','1','-ar','24000','-codec:a','libmp3lame','-b:a','64k','-metadata','artist='+CREDIT,'-metadata','title=fixed Japanese reading',str(mp3)],check=True)
            audio=mp3.read_bytes()
            subprocess.run(['ffmpeg','-v','error','-i',str(mp3),'-f','null','-'],check=True)
        source_hash=sha(source.encode('utf8'));audio_hash=sha(audio)
        filename=f'day{key[0]}-r{key[1]}-{source_hash[:16]}-{audio_hash[:16]}.mp3'
        (DIR/filename).write_bytes(audio)
        record.update(source_sha256=source_hash,audio_sha256=audio_hash,path='reading-audio/'+filename,duration_seconds=round(len(pcm)/sr,2),engine='Open JTalk / HTS Voice Mei',label_sha256=sha('\n'.join(labels).encode('utf8')),reading_verified=True)
        print(key,'complete',record['duration_seconds'],len(audio),filename)
    MANIFEST.write_text(json.dumps(records,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
if __name__=='__main__':main()
