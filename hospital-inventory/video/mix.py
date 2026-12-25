# 목소리와 누르는 소리를 영상 길이에 맞춰 놓고 한 파일로 합친다.  사용법: python mix.py 작업폴더 결과.mp4
import json, subprocess, sys, re, numpy as np, soundfile as sf
out, result = sys.argv[1], sys.argv[2]; plan = json.load(open(out + '/plan.json')); sr = 44100
a = np.zeros(int(plan['total'] * sr) + sr, np.float32)
for v in plan['voice']:
    w, r = sf.read(f"{out}/voice/{v['i']:02d}.wav", dtype='float32'); assert r == sr; k = int(v['t'] * sr); a[k:k + len(w)] += w * (0.09 / np.sqrt(np.mean(w[np.abs(w) > .01] ** 2)))
t = np.arange(int(.03 * sr)) / sr; tick = (np.sin(2 * np.pi * 1900 * t) * np.exp(-t * 260) + .5 * np.sin(2 * np.pi * 900 * t) * np.exp(-t * 160)).astype(np.float32) * .07
for c in plan['clicks']: k = int(c * sr); a[k:k + len(tick)] += tick
a = a[:int(plan['total'] * sr)]; sf.write(out + '/mix.wav', a, sr)
m = subprocess.run(['ffmpeg', '-hide_banner', '-i', out + '/mix.wav', '-af', 'loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json', '-f', 'null', '-'], capture_output=True, text=True).stderr
j = json.loads(re.search(r'\{[^{}]*input_i[^{}]*\}', m).group(0)); f = 'loudnorm=I=-16:TP=-1.5:LRA=11:measured_I=%s:measured_TP=%s:measured_LRA=%s:measured_thresh=%s:offset=%s:linear=true' % (j['input_i'], j['input_tp'], j['input_lra'], j['input_thresh'], j['target_offset'])
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', out + '/picture.mp4', '-i', out + '/mix.wav', '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-af', f, '-ar', '48000', '-c:a', 'aac', '-b:a', '160k', '-movflags', '+faststart', '-shortest', result], check=True); print('완성', result)
