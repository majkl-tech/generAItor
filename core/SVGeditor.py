import json
import os
import re
import xml.etree.ElementTree as ET

# Cesty k souborům
current_dir = os.path.dirname(os.path.abspath(__file__))
root_dir = os.path.join(current_dir, "..")
input_file = os.path.join(root_dir, "assets", "world (1).svg")
data_file = os.path.join(root_dir, "data.json")          # výstup z script.py (Groq)
output_file = os.path.join(root_dir, "assets", "output.svg")

# Státy z více částí (ostrovy) nemají v SVG id, jen class s anglickým názvem
TRIDA = {
    "France": "FR", "Italy": "IT", "Greece": "GR", "Denmark": "DK",
    "Norway": "NO", "United Kingdom": "GB", "Russian Federation": "RU",
    "Cyprus": "CY", "Malta": "MT", "Turkey": "TR", "Azerbaijan": "AZ",
}

# Rusko sahá až k Tichému oceánu – do výřezu bereme jen evropskou část
# (body západně od Uralu, souřadnice x v mapě)
URAL_X = 1235

# Části států mimo Evropu (Francouzská Guyana apod.) se do výřezu nepočítají
EVROPA_OBLAST = (880, 0, 1300, 300)   # min_x, min_y, max_x, max_y

# Arktické ostrovy (Svalbard, Země Františka Josefa...) leží celé severně
# od této čáry -> skryjí se. Nová země je jižněji a zůstane.
SEVER_Y = 31

ODSAZENI = 0.03       # okraj kolem mapy (3 %)
SIRKA_PX = 2160      # vyšší rozlišení -> ostřejší hranice
BARVA_POZADI = "#0d1b2a"
TLOUSTKA_HRANIC = "0.6"
BARVA_BEZ_DAT = "#4A5568"   # státy, pro které Eurostat nemá data


def kod_statu(e):
    """Vrátí kód státu (CZ, FR...) pro <path> v SVG."""
    return e.get("id") or TRIDA.get(e.get("class"))


def body_cesty(d):
    """Projde atribut d (příkazy M, m, l, Z) a vrátí body po jednotlivých částech."""
    casti, body = [], []
    x = y = 0.0
    start = (0.0, 0.0)
    prikaz = "M"
    cisla = []
    for tok in re.findall(r"[MmLlZz]|-?\d*\.?\d+", d):
        if tok in "MmLlZz":
            prikaz = tok
            if tok in "Zz":
                x, y = start
            continue
        cisla.append(float(tok))
        if len(cisla) < 2:
            continue
        dx, dy = cisla
        cisla = []
        if prikaz in "Mm":
            if body:
                casti.append(body)
            body = []
            x, y = (dx, dy) if prikaz == "M" else (x + dx, y + dy)
            start = (x, y)
            prikaz = "L" if prikaz == "M" else "l"   # další dvojice = čára
        elif prikaz == "l":
            x, y = x + dx, y + dy
        else:   # L nebo čísla navazující po M
            x, y = dx, dy
        body.append((x, y))
    if body:
        casti.append(body)
    return casti


def je_arkticky_ostrov(e):
    """True, když celá cesta leží severně od SEVER_Y (Svalbard apod.)."""
    body = [p for cast in body_cesty(e.get("d", "")) for p in cast]
    return bool(body) and max(p[1] for p in body) < SEVER_Y


def vyrez(paths):
    """Spočítá výřez, ve kterém jsou celé všechny zobrazené státy."""
    min_x0, min_y0, max_x0, max_y0 = EVROPA_OBLAST
    xs, ys = [], []
    for e in paths:
        for cast in body_cesty(e.get("d", "")):
            cx = sum(p[0] for p in cast) / len(cast)
            cy = sum(p[1] for p in cast) / len(cast)
            if not (min_x0 <= cx <= max_x0 and min_y0 <= cy <= max_y0):
                continue   # zámořská část státu
            for px, py in cast:
                if kod_statu(e) == "RU" and px > URAL_X:
                    continue
                xs.append(px)
                ys.append(py)

    min_x, max_x, min_y, max_y = min(xs), max(xs), min(ys), max(ys)
    okraj = max(max_x - min_x, max_y - min_y) * ODSAZENI
    return (min_x - okraj, min_y - okraj,
            max_x - min_x + 2 * okraj, max_y - min_y + 2 * okraj)


def obarvi_mapu(data):
    tree = ET.parse(input_file)
    root = tree.getroot()

    # kód státu -> barva z gradientu, kterou spočítal script.py
    selected = {c["code"]: c["color"] for c in data["countries"]}
    # státy bez dat zůstanou na mapě šedé, aby v ní nebyla díra
    for kod in data.get("bez_dat", []):
        selected.setdefault(kod, BARVA_BEZ_DAT)

    zobrazene = []
    for e in root.iter():
        if e.tag.endswith("circle"):
            e.set("display", "none")

        if e.tag.endswith("path"):
            barva = selected.get(kod_statu(e))
            if barva and je_arkticky_ostrov(e):
                barva = None
            if barva:
                e.set("fill", barva)
                e.set("stroke", BARVA_POZADI)
                e.set("stroke-width", TLOUSTKA_HRANIC)
                e.set("stroke-linejoin", "round")
                zobrazene.append(e)
            else:
                e.set("display", "none")   # stát není v datech -> schovat

    # Výřez podle zobrazených států (celá Skandinávie, Island, Kypr...)
    x, y, w, h = vyrez(zobrazene)
    root.attrib.pop("viewbox", None)
    root.set("viewBox", f"{x:.1f} {y:.1f} {w:.1f} {h:.1f}")
    root.set("width", str(SIRKA_PX))
    root.set("height", str(round(SIRKA_PX * h / w)))

    # Tmavé pozadí (moře) jako obdélník pod mapou
    pozadi = ET.Element("rect", {"x": f"{x:.1f}", "y": f"{y:.1f}", "width": f"{w:.1f}",
                                 "height": f"{h:.1f}", "fill": BARVA_POZADI})
    root.insert(0, pozadi)

    ET.register_namespace("", "http://www.w3.org/2000/svg")
    tree.write(output_file, encoding="utf-8", xml_declaration=True)

    return {c["code"] for c in data["countries"]} - {kod_statu(e) for e in zobrazene}


if __name__ == "__main__":
    with open(data_file, encoding="utf-8") as f:
        data = json.load(f)

    nenalezeno = obarvi_mapu(data)
    print("Mapa uložena:", os.path.normpath(output_file))
    if nenalezeno:
        print("Na mapě chybí (mikrostáty):", ", ".join(sorted(nenalezeno)))
