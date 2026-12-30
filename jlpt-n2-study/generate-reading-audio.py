"""Generate calm Japanese reading audio using licensed VOICEVOX Nemo.
Dependencies: VOICEVOX CORE 0.17.2, Nemo n0.vvm and matching ONNX runtime/dict,
pyopenjtalk-plus 0.4.1.post11, SudachiPy 0.7.0, numpy/scipy, FFmpeg.
Set VOICEVOX_NEMO_RUNTIME to the local downloader output directory and set
PYTHONPATH to the isolated dependencies. Runtime/models are NOT in the repository.
Only reviewed original passages are rendered. Full input phonemes are compared to
the independently verified Open JTalk labels, including contextual homographs,
long vowels, and spoken particles. Any mismatch aborts, not guesses.
"""
import argparse, hashlib, io, json, os, pathlib, re, subprocess, tempfile
from dataclasses import asdict
import numpy as np
from scipy.io import wavfile
import pyopenjtalk as jt
from voicevox_core.blocking import Synthesizer, OpenJtalk, Onnxruntime, VoiceModelFile
ROOT=pathlib.Path(__file__).resolve().parent
DIR=ROOT/'reading-audio'
MANIFEST=DIR/'readings.json'
ENGINE='VOICEVOX Nemo'
CREDIT='VOICEVOX Nemo - https://voicevox.hiroshiba.jp/nemo/term/'
STYLE=10006
SPEED=.82
INTONATION=.90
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

def norm_phone(x):
    return {'I':'i','U':'u'}.get(x,x)  # devoicing is not a lexical change

def prepare(synth, source, record):
    features=get_features(source,record)
    labels=jt.make_label(features)
    expected=[norm_phone(re.search(r'-(.*?)\+',x).group(1)) for x in labels]
    expected=[x for x in expected if x not in ('sil','pau')]
    fixed=source
    for fix in record.get('nemo_replacements',[]):
        assert fixed.count(fix['surface'])==fix.get('count',1),(record['day'],record['reading'],fix)
        fixed=fixed.replace(fix['surface'],fix['spoken'])
    # Sentence boundaries are preserved, with intentional silence between sentences.
    sentences=[x for x in re.findall(r'[^\u3002\uff01\uff1f]+[\u3002\uff01\uff1f]?',fixed) if x.strip()]
    assert ''.join(sentences)==fixed,('unparsed sentence boundary',record['day'],record['reading'])
    queries=[]
    for i,sentence in enumerate(sentences):
        q=synth.create_audio_query(sentence,STYLE)
        q.speed_scale=SPEED
        q.intonation_scale=INTONATION
        q.pitch_scale=-.01
        q.pre_phoneme_length=.10 if i else .18
        q.post_phoneme_length=.50 if i+1<len(sentences) else .20
        q.output_sampling_rate=24000
        q.volume_scale=1.0
        for p in q.accent_phrases:
            if isinstance(p.pause_mora,dict):
                p.pause_mora['vowel_length']=max(.24,min(.35,p.pause_mora['vowel_length']*1.15))
            elif p.pause_mora:
                p.pause_mora.vowel_length=max(.24,min(.35,p.pause_mora.vowel_length*1.15))
        queries.append(q)
    actual=[norm_phone(x) for q in queries for ap in q.accent_phrases for m in ap.moras for x in (m.consonant,m.vowel) if x]
    if actual!=expected:
        import difflib
        raise ValueError((record['day'],record['reading'],'Nemo phoneme mismatch',list(difflib.SequenceMatcher(None,expected,actual,autojunk=False).get_opcodes())))
    return queries,expected,labels

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--day',type=int)
    ap.add_argument('--check-only',action='store_true')
    ap.add_argument('--nemo-runtime',default=os.environ.get('VOICEVOX_NEMO_RUNTIME'))
    args=ap.parse_args()
    assert args.nemo_runtime,'VOICEVOX_NEMO_RUNTIME must be set to approved local runtime'
    rt=pathlib.Path(args.nemo_runtime)
    synth=Synthesizer(Onnxruntime.load_once(filename=str(rt/'onnxruntime/lib/voicevox_onnxruntime.dll')),
                      OpenJtalk(str(rt/'dict/open_jtalk_dic_utf_8-1.11')),
                      acceleration_mode='CPU',cpu_num_threads=2)
    with VoiceModelFile.open(str(rt/'models/vvms/n0.vvm')) as model:
        synth.load_voice_model(model)
    sources={(d['day'],i):p['text'] for file in sorted(ROOT.glob('daily-lessons-????-??.json')) for d in json.loads(file.read_text(encoding='utf8'))['days'] for i,p in enumerate(d['reading'],1)}
    records=json.loads(MANIFEST.read_text(encoding='utf-8-sig'))
    assert len({(r['day'],r['reading']) for r in records})==len(records)
    expected={(d,i) for d,i in sources if args.day is None or args.day==d}
    selected=[r for r in records if (r['day'],r['reading']) in expected]
    assert {(r['day'],r['reading']) for r in selected}==expected,'Missing reviewed readings'
    prepared=[]
    for record in selected:
        key=record['day'],record['reading']; source=sources[key]
        assert re.fullmatch(r'[\u3041-\u3096\u30A1-\u30FA\u30fc\u3001\u3002\uff01\uff1f!?\s]+',record['kana'])
        assert source.count('\u3002')==record['kana'].count('\u3002')
        queries,phones,labels=prepare(synth,source,record)
        prepared.append((record,key,source,queries,phones,labels))
        print(key,'verified',len(phones),'phonemes',len(queries),'sentences',flush=True)
    if args.check_only:return
    for record,key,source,queries,phones,labels in prepared:
        parts=[]
        for q in queries:
            wav=synth.synthesis(q,STYLE,enable_interrogative_upspeak=False)
            sr,part=wavfile.read(io.BytesIO(wav))
            assert sr==24000 and part.ndim==1 and len(part) and np.isfinite(part).all()
            peak=float(np.max(np.abs(part.astype(np.float64))))
            assert peak>100
            parts.append(part)
        pcm=np.concatenate(parts)
        peak=float(np.max(np.abs(pcm.astype(np.float64))))
        # even volume across recordings without modifying pitch/timing
        pcm=(pcm.astype(np.float64)/peak*22000).astype(np.int16)
        assert len(pcm)/sr>8
        with tempfile.TemporaryDirectory() as folder:
            wav=pathlib.Path(folder)/'speech.wav';mp3=pathlib.Path(folder)/'speech.mp3'
            wavfile.write(wav,sr,pcm)
            subprocess.run(['ffmpeg','-v','error','-y','-i',str(wav),'-ac','1','-ar','24000','-codec:a','libmp3lame','-b:a','80k','-metadata','artist='+CREDIT,'-metadata','title=calm Japanese reading',str(mp3)],check=True)
            subprocess.run(['ffmpeg','-v','error','-i',str(mp3),'-f','null','-'],check=True)
            audio=mp3.read_bytes()
        source_hash=sha(source.encode('utf8'));audio_hash=sha(audio)
        filename=f'day{key[0]}-r{key[1]}-{source_hash[:16]}-{audio_hash[:16]}.mp3'
        (DIR/filename).write_bytes(audio)
        record.update(source_sha256=source_hash,audio_sha256=audio_hash,path='reading-audio/'+filename,duration_seconds=round(len(pcm)/sr,2),engine=ENGINE,voice_style=STYLE,speed_scale=SPEED,intonation_scale=INTONATION,sentence_count=len(queries),phoneme_count=len(phones),phoneme_sha256=sha(' '.join(phones).encode()),label_sha256=sha('\n'.join(labels).encode()),query_sha256=sha(json.dumps([asdict(q) for q in queries],ensure_ascii=False,sort_keys=True).encode('utf8')),reading_verified=True)
        print(key,'complete',record['duration_seconds'],len(audio),filename,flush=True)
    MANIFEST.write_text(json.dumps(records,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
if __name__=='__main__':main()
