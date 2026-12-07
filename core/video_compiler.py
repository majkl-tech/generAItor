"""Složí výsledné video 1080x1920 (9:16).

Vstupy (z předchozích kroků):
  data.json            – výstup script.py (název, jednotka, státy s barvami)
  assets/output.svg    – výstup SVGeditor.py (obarvená mapa)
  assets/background/   – videa na pozadí, vybere se náhodně jedno
  assets/music/        – hudba, vybere se náhodně jedna
Výstup:
  video.mp4
"""
import json
import os
import random
import re
import shutil
import subprocess
import tempfile
import textwrap

# Cesty k souborům
current_dir = os.path.dirname(os.path.abspath(__file__))
root_dir = os.path.normpath(os.path.join(current_dir, ".."))
data_file = os.path.join(root_dir, "data.json")
mapa_svg = os.path.join(root_dir, "assets", "output.svg")
slozka_pozadi = os.path.join(root_dir, "assets", "background")
slozka_hudba = os.path.join(root_dir, "assets", "music")
vystup = os.path.join(root_dir, "video.mp4")

# Nastavení videa
SIRKA, VYSKA = 1080, 1920
FPS = 30
DELKA = 15              # délka videa v sekundách
SIRKA_MAPY = 1080       # mapa přes celou šířku videa
ZTMAVENI = 0.45         # 0 = pozadí beze změny, 1 = úplně černé
ROZOSTRENI = 20         # síla rozostření pozadí (0 = ostré)
HLASITOST = 0.8         # hlasitost hudby

# Písmo s diakritikou (první, které existuje)
FONTY = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",   # Linux / GitHub Actions
    "C:/Windows/Fonts/arialbd.ttf",                             # Windows
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",       # macOS
]

PRIPONY_VIDEA = (".mp4", ".mov", ".webm", ".mkv")
PRIPONY_HUDBY = (".mp3", ".wav", ".m4a", ".ogg")


def nahodny_soubor(slozka, pripony):
    soubory = [f for f in os.listdir(slozka) if f.lower().endswith(pripony)]
    if not soubory:
        raise FileNotFoundError(f"Ve složce {slozka} není žádný soubor {pripony}")
    return os.path.join(slozka, random.choice(soubory))


def delka_souboru(cesta):
    """Délka audia/videa v sekundách (přes ffprobe)."""
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", cesta],
        capture_output=True, text=True, check=True,
    ).stdout
    return float(out.strip())


def svg_na_png(svg, png, sirka):
    """Převede SVG na PNG. Zkusí cairosvg, jinak program rsvg-convert."""
    try:
        import cairosvg
        cairosvg.svg2png(url=svg, write_to=png, output_width=sirka)
        return
    except ImportError:
        pass
    if shutil.which("rsvg-convert"):
        subprocess.run(["rsvg-convert", "-w", str(sirka), "-o", png, svg], check=True)
        return
    raise RuntimeError("Chybí převodník SVG -> PNG: nainstaluj 'cairosvg' (pip) "
                       "nebo 'rsvg-convert' (balíček librsvg2-bin).")


def pruhledna_mapa(zdroj, cil):
    """Kopie mapy bez tmavého obdélníku (moře), aby státy ležely přímo na videu."""
    with open(zdroj, encoding="utf-8") as f:
        svg = f.read()
    svg = re.sub(r"<rect[^>]*/>", "", svg, count=1)
    with open(cil, "w", encoding="utf-8") as f:
        f.write(svg)


def najdi_font():
    for f in FONTY:
        if os.path.exists(f):
            # FFmpeg: dvojtečku (C:) je potřeba escapovat
            return f.replace("\\", "/").replace(":", "\\:")
    return None


def text_filtr(soubor, font, velikost, y, vstup, vystup_stitek, od=0.0, box=True):
    """drawtext filtr, který čte text ze souboru (kvůli diakritice a uvozovkám)."""
    cesta = soubor.replace("\\", "/").replace(":", "\\:")
    f = (f"drawtext=textfile='{cesta}':fontcolor=white:fontsize={velikost}"
         f":x=(w-text_w)/2:y={y}:line_spacing=14:expansion=none"
         f":borderw=4:bordercolor=black@0.6"
         f":alpha='if(lt(t,{od}),0,min(1,(t-{od})/0.4))'")
    if font:
        f += f":fontfile='{font}'"
    if box:
        f += ":box=1:boxcolor=black@0.35:boxborderw=24"
    return f"[{vstup}]{f}[{vystup_stitek}]"


def vytvor_video(data):
    pozadi = nahodny_soubor(slozka_pozadi, PRIPONY_VIDEA)
    hudba = nahodny_soubor(slozka_hudba, PRIPONY_HUDBY)
    print("Pozadí:", os.path.basename(pozadi))
    print("Hudba: ", os.path.basename(hudba))

    # Náhodný začátek v pozadí i v hudbě, ať nejsou videa stejná
    delka_pozadi = delka_souboru(pozadi)
    delka_hudby = delka_souboru(hudba)
    start_pozadi = random.uniform(0, max(0.0, delka_pozadi - DELKA))
    start_hudby = random.uniform(0, max(0.0, min(delka_hudby - DELKA, delka_hudby * 0.5)))

    font = najdi_font()
    tmp = tempfile.mkdtemp(prefix="video_")
    try:
        mapa_bez_more = os.path.join(tmp, "mapa.svg")
        mapa_png = os.path.join(tmp, "mapa.png")
        pruhledna_mapa(mapa_svg, mapa_bez_more)
        svg_na_png(mapa_bez_more, mapa_png, SIRKA_MAPY)
        vyska_mapy = int(subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "stream=height",
             "-of", "default=nw=1:nk=1", mapa_png],
            capture_output=True, text=True, check=True).stdout.strip())

        # Texty: nadpis nahoře, pod mapou co číslo znamená
        radky = textwrap.wrap(data["title"].upper(), 18) or [" "]
        popis = data.get("popis", "")
        jednotka = data.get("unit", "")
        vysvetlivka = f"{popis} ({jednotka})" if popis and jednotka else (popis or jednotka or " ")
        radky_popisu = textwrap.wrap(vysvetlivka, 30) or [" "]
        if any(c.get("odhad") for c in data["countries"]):
            radky_popisu.append("~ = odhad")

        texty = {f"nadpis{i}": r for i, r in enumerate(radky)}
        texty.update({f"popis{i}": r for i, r in enumerate(radky_popisu)})
        soubory = {}
        for k, v in texty.items():
            soubory[k] = os.path.join(tmp, f"{k}.txt")
            with open(soubory[k], "w", encoding="utf-8") as f:
                f.write(v)

        # Rozložení: celý blok (nadpis + mapa + popis) svisle na střed
        RADEK_NADPISU, RADEK_POPISU = 95, 58
        vyska_pruhu = len(radky) * RADEK_NADPISU + 50
        vyska_bloku = vyska_pruhu + 50 + vyska_mapy + 40 + len(radky_popisu) * RADEK_POPISU
        horni = max(110, (VYSKA - vyska_bloku) // 2)
        y_pruh = horni
        y_mapa = y_pruh + vyska_pruhu + 50
        y_popis = y_mapa + vyska_mapy + 40

        filtry = [
            # pozadí: přiříznout na 1080x1920, rozostřit, ztmavit, pruh pod nadpisem
            f"[0:v]scale={SIRKA}:{VYSKA}:force_original_aspect_ratio=increase,"
            f"crop={SIRKA}:{VYSKA},fps={FPS},"
            + (f"boxblur=luma_radius={ROZOSTRENI}:luma_power=2," if ROZOSTRENI else "")
            + f"drawbox=x=0:y=0:w=iw:h=ih:color=black@{ZTMAVENI}:t=fill,"
            f"drawbox=x=0:y={y_pruh}:w=iw:h={vyska_pruhu}:color=black@0.45:t=fill[bg]",
            # mapa: plynulé objevení
            "[1:v]format=rgba,fade=t=in:st=0.3:d=0.6:alpha=1[mapa]",
            f"[bg][mapa]overlay=(W-w)/2:{y_mapa}[v0]",
        ]
        posledni = "v0"
        for i in range(len(radky)):
            dalsi = f"n{i}"
            filtry.append(text_filtr(soubory[f"nadpis{i}"], font, 72, y_pruh + 30 + i * RADEK_NADPISU,
                                     posledni, dalsi, box=False))
            posledni = dalsi
        for i, r in enumerate(radky_popisu):
            dalsi = f"p{i}"
            velikost = 34 if r == "~ = odhad" else 44
            filtry.append(text_filtr(soubory[f"popis{i}"], font, velikost, y_popis + i * RADEK_POPISU,
                                     posledni, dalsi, od=1.0, box=False))
            posledni = dalsi
        # hudba: hlasitost, zesílení na začátku a zeslabení na konci
        filtry.append(f"[2:a]volume={HLASITOST},afade=t=in:d=0.5,"
                      f"afade=t=out:st={DELKA - 1.5}:d=1.5[a]")

        cmd = [
            "ffmpeg", "-y", "-loglevel", "error",
            "-ss", f"{start_pozadi:.2f}", "-stream_loop", "-1", "-i", pozadi,
            "-loop", "1", "-i", mapa_png,
            "-ss", f"{start_hudby:.2f}", "-i", hudba,
            "-filter_complex", ";".join(filtry),
            "-map", f"[{posledni}]", "-map", "[a]",       # zvuk z pozadí se nepoužije
            "-t", str(DELKA),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart",
            vystup,
        ]
        subprocess.run(cmd, check=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    with open(data_file, encoding="utf-8") as f:
        data = json.load(f)

    vytvor_video(data)
    print("Video uloženo:", vystup)
