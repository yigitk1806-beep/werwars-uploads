"""Prüfweg vor jedem Upload (nach Boris Cherny: Ergebnis immer automatisch prüfen).
Aufruf: python pruefen_video.py <datei.mp4> [...]   → Exit 1, wenn ein Video durchfällt.
Läuft automatisch als git pre-commit-Hook für alle neuen/geänderten .mp4 im Repo."""
import json, re, subprocess, sys, os

def run(args):
    return subprocess.run(args, capture_output=True, text=True, encoding='utf-8', errors='replace')

def pruefe(path):
    fehler, hinweise = [], []
    p = json.loads(run(['ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', path]).stdout or '{}')
    v = [s for s in p.get('streams', []) if s['codec_type'] == 'video']; a = [s for s in p.get('streams', []) if s['codec_type'] == 'audio']
    dur = float(p.get('format', {}).get('duration', 0)); mb = os.path.getsize(path) / 1e6
    if not v: fehler.append('kein Videostream')
    else:
        w, h = v[0]['width'], v[0]['height']
        if (w, h) not in ((1080, 1920), (1920, 1080), (1080, 1080)): fehler.append(f'Auflösung {w}x{h}')
    if not a: fehler.append('keine Tonspur')
    if not 5 <= dur <= 600: fehler.append(f'Dauer {dur:.1f}s')
    if mb > 95: fehler.append(f'{mb:.0f} MB – zu groß für das Upload-Repo (neu kodieren mit -b:v 7800k)')
    if v and a:
        r = run(['ffmpeg', '-hide_banner', '-nostats', '-i', path, '-vf', 'blackdetect=d=1.0:pix_th=0.06,freezedetect=n=0.002:d=5', '-af', 'silencedetect=n=-55dB:d=3,ebur128=peak=true', '-f', 'null', '-']).stderr
        for m in re.finditer(r'black_start:([\d.]+) black_end:([\d.]+)', r): fehler.append(f'Schwarzbild {float(m[1]):.1f}–{float(m[2]):.1f}s')
        for m in re.finditer(r'silence_start: ([\d.]+)', r):
            if float(m[1]) < dur - 1: fehler.append(f'Ton fehlt ab {float(m[1]):.1f}s')
        for m in re.finditer(r'freeze_start: ([\d.]+)', r): hinweise.append(f'Standbild ab {float(m[1]):.1f}s (≥5 s)')
        I = re.findall(r'I:\s+(-?[\d.]+) LUFS', r); TP = re.findall(r'Peak:\s+(-?[\d.]+) dBFS', r)
        if I:
            lufs = float(I[-1])
            if not -18 <= lufs <= -10: fehler.append(f'Lautheit {lufs} LUFS (Ziel −14)')
        if TP and float(TP[-1]) > -0.5: fehler.append(f'True Peak {TP[-1]} dBFS (Übersteuerung)')
    return fehler, hinweise, dur, mb

if __name__ == '__main__':
    bad = 0
    for f in sys.argv[1:]:
        fe, hi, dur, mb = pruefe(f)
        name = os.path.basename(f)
        print(f"{'OK ' if not fe else 'FEHLER'}  {name}  ({dur:.1f}s, {mb:.0f} MB)")
        for x in fe: print('   ✗', x)
        for x in hi: print('   ! ', x)
        bad += bool(fe)
    sys.exit(1 if bad else 0)
