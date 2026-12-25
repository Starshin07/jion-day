# 대본을 Supertonic 남자 1번(M1) 목소리로 읽는다.  사용법: python voice.py 작업폴더 [문장번호,...]
import json, os, sys, numpy as np, soundfile as sf
from supertonic import TTS
out = sys.argv[1]; only = {int(x) for x in sys.argv[2].split(',')} if len(sys.argv) > 2 else None
lines = [l['say'] for s in json.load(open(out + '/scenes.json', encoding='utf-8'))['scenes'] for l in s['lines']]
os.makedirs(out + '/voice', exist_ok=True); f = out + '/voice/dur.json'; dur = json.load(open(f)) if only else [0] * len(lines)
tts = TTS(auto_download=True); style = tts.get_voice_style(voice_name='M1'); sr = tts.sample_rate
for i, text in enumerate(lines):
    if only and i not in only: continue
    wav, _ = tts.synthesize(text, voice_style=style, lang='ko', total_steps=12, speed=1.0)
    w = np.asarray(wav, dtype=np.float32).reshape(-1); loud = np.where(np.abs(w) > 0.012)[0]          # 앞뒤 빈 소리 잘라내기
    w = w[max(0, loud[0] - int(.04 * sr)): loud[-1] + int(.12 * sr)]; n = int(.02 * sr); w[-n:] *= np.linspace(1, 0, n)
    sf.write(f'{out}/voice/{i:02d}.wav', w, sr); dur[i] = round(len(w) / sr, 3)
json.dump(dur, open(f, 'w')); print('목소리', sr, 'Hz, 합계', round(sum(dur), 1), '초')
