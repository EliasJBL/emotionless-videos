"""Montage d'un épisode phase rupture : plans recadrés 9:16, gros sous-titres, musique.
Usage: python3 montage.py <episodes.json> <numero> <dossier_clips> <musique.mp3> <sortie.mp4>
Les clips attendus : <dossier_clips>/p1.mp4 ... ; un plan sans clip devient un fond noir à reflet rouge."""
import json, os, subprocess, sys, textwrap
from PIL import Image, ImageDraw, ImageFont

REPO = "/home/claude/emotionless-videos"
FONT = os.path.join(REPO, "studio/fonts/B800.woff")
W, H = 1080, 1920
# position verticale du sous-titre par plan (épisode 1) : au-dessus de l'action quand elle est au centre
YPOS = {1: 0.25, 3: 0.27}

def sh(*a):
    subprocess.run(a, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

def wrap(draw, text, font, maxw):
    text = text.replace("« ", "«\u00a0").replace(" »", "\u00a0»").replace(" :", "\u00a0:").replace(" €", "\u00a0€")
    words, lines, cur = [w for w in text.split(" ") if w], [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=font) <= maxw:
            cur = t
        else:
            if cur: lines.append(cur)
            cur = w
    if cur: lines.append(cur)
    return lines

def caption_png(text, path, ypos=0.60):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    size = 84
    font = ImageFont.truetype(FONT, size)
    maxw = 880  # marge gauche 80, marge droite ~120 (icônes TikTok)
    lines = wrap(d, text, font, maxw)
    while len(lines) > 4:
        size -= 6; font = ImageFont.truetype(FONT, size); lines = wrap(d, text, font, maxw)
    lh = int(size * 1.18)
    block = lh * len(lines)
    y0 = int(H * ypos) - block // 2  # au-dessus de la zone légende/UI TikTok
    # bandeau sombre doux derrière le texte pour la lisibilité
    pad = 34
    widest = max(d.textlength(l, font=font) for l in lines)
    x_c = 80 + maxw / 2
    d.rounded_rectangle([x_c - widest / 2 - pad, y0 - pad + 6, x_c + widest / 2 + pad, y0 + block + pad - 6],
                        radius=28, fill=(0, 0, 0, 120))
    for i, l in enumerate(lines):
        tw = d.textlength(l, font=font)
        d.text((x_c - tw / 2, y0 + i * lh), l, font=font, fill=(255, 255, 255, 255),
               stroke_width=7, stroke_fill=(0, 0, 0, 255))
    img.save(path)

def main():
    ep_file, num, clips, music, out = sys.argv[1:6]
    ep = next(e for e in json.load(open(ep_file))["episodes"] if e["numero"] == int(num))
    tmp = os.path.join(os.path.dirname(out), "tmp"); os.makedirs(tmp, exist_ok=True)
    parts = []
    for i, p in enumerate(ep["plans"], 1):
        dur = p["duree_s"]
        png = os.path.join(tmp, f"t{i}.png"); caption_png(p["texte_ecran"], png, YPOS.get(i, 0.60))
        src = os.path.join(clips, f"p{i}.mp4")
        seg = os.path.join(tmp, f"s{i}.mp4")
        if os.path.exists(src):
            vin = ["-i", src]
            base = (f"[0:v]scale=-2:{H},crop={W}:{H},setsar=1,fps=30,"
                    f"eq=contrast=1.05:saturation=0.85,trim=0:{dur},setpts=PTS-STARTPTS[b]")
        else:  # écran noir, léger reflet rouge qui s'éteint
            vin = ["-f", "lavfi", "-i", f"color=c=black:s={W}x{H}:r=30:d={dur}"]
            base = (f"[0:v]geq=r='40*exp(-((X-540)*(X-540)+(Y-1100)*(Y-1100))/90000)*(1-T/{dur})':g=0:b=0,"
                    f"format=yuv420p[b]")
        fade = "" if i == 1 else ",fade=t=in:st=0:d=0.25:alpha=1"
        fc = (f"{base};[1:v]format=rgba{fade}[t];"
              f"[b][t]overlay=0:0,format=yuv420p[v]")
        sh("ffmpeg", "-y", *vin, "-loop", "1", "-t", str(dur), "-i", png,
           "-filter_complex", fc, "-map", "[v]", "-t", str(dur), "-an",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", "30", seg)
        parts.append(seg)
    lst = os.path.join(tmp, "list.txt")
    open(lst, "w").write("".join(f"file '{p}'\n" for p in parts))
    total = sum(p["duree_s"] for p in ep["plans"])
    silent = os.path.join(tmp, "silent.mp4")
    sh("ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", silent)
    sh("ffmpeg", "-y", "-i", silent, "-i", music, "-filter_complex",
       f"[1:a]atrim=0:{total},asetpts=PTS-STARTPTS,afade=t=in:st=0:d=0.4,"
       f"afade=t=out:st={total-1.5}:d=1.5,loudnorm=I=-15:TP=-1.5[a]",
       "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
       "-movflags", "+faststart", "-t", str(total), out)
    print(out, total)

if __name__ == "__main__":
    main()
