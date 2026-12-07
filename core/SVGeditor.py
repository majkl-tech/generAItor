import json
import os
import re
import xml.etree.ElementTree as ET

# Cesty k souborům
current_dir = os.path.dirname(os.path.abspath(__file__))
root_dir = os.path.join(current_dir, "..")
input_file = os.path.join(root_dir, "assets", "Europe_countries.svg")
data_file = os.path.join(root_dir, "data.json")          # výstup z script.py (Groq)
output_file = os.path.join(root_dir, "assets", "output.svg")

# ISO 3166-1 alpha-3 kódy použité v class atributu dodané mapy -> alpha-2
KODY_MAPY = {
    "ALB": "AL", "AND": "AD", "ARM": "AM", "AUT": "AT", "AZE": "AZ",
    "BEL": "BE", "BGR": "BG", "BIH": "BA", "BLR": "BY", "CHE": "CH",
    "CZE": "CZ", "DEU": "DE", "DNK": "DK", "ESP": "ES", "EST": "EE",
    "FIN": "FI", "FRA": "FR", "GBR": "GB", "GEO": "GE", "GRC": "GR",
    "HRV": "HR", "HUN": "HU", "IRL": "IE", "ISL": "IS", "ITA": "IT",
    "KOS": "XK", "LIE": "LI", "LTU": "LT", "LUX": "LU", "LVA": "LV",
    "MDA": "MD", "MKD": "MK", "MLT": "MT", "MNE": "ME", "NLD": "NL",
    "NOR": "NO", "POL": "PL", "PRT": "PT", "ROU": "RO", "RUS": "RU",
    "SMR": "SM", "SVK": "SK", "SVN": "SI", "SWE": "SE", "TUR": "TR",
    "UKR": "UA", "VAT": "VA",
}
ZVLASTNI_TRIDY = {"SPM": "FR", "BLM": "FR", "MAF": "FR", "ALD": "FI"}
SIRKA_PX = 2160      # vyšší rozlišení -> ostřejší hranice
BARVA_POZADI = "#0d1b2a"
TLOUSTKA_HRANIC = "0.6"
BARVA_BEZ_DAT = "#4A5568"   # státy, pro které Eurostat nemá data

# Popisky s hodnotou uvnitř států (velikost písma v jednotkách mapy)
# Nové SVG používá regionální cesty a transformace, pro které starý výpočet
# středů států neplatí.
POPISKY = False
PISMO_MIN = 3.2       # menší státy (Lucembursko, Malta...) popisek nedostanou
PISMO_MAX = 9.0
FONT = "DejaVu Sans, Arial, Helvetica, sans-serif"


def kod_statu(e):
    """Vrátí alpha-2 kód státu z regionální třídy dodané mapy."""
    tridy = e.get("class", "").split()
    if "region" not in tridy or not tridy:
        return None
    kod = tridy[-1]
    return ZVLASTNI_TRIDY.get(kod, KODY_MAPY.get(kod))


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


def plocha(poly):
    """Plocha mnohoúhelníku (shoelace)."""
    return abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]))) / 2


def je_uvnitr(px, py, poly):
    """Paprskový test: leží bod uvnitř mnohoúhelníku?"""
    uvnitr = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > py) != (y2 > py) and px < x1 + (py - y1) * (x2 - x1) / (y2 - y1):
            uvnitr = not uvnitr
    return uvnitr


def vzdalenost_k_okraji(px, py, poly):
    """Nejmenší vzdálenost bodu od hranice mnohoúhelníku."""
    nejmensi = float("inf")
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        dx, dy = x2 - x1, y2 - y1
        d2 = dx * dx + dy * dy
        t = 0 if d2 == 0 else max(0, min(1, ((px - x1) * dx + (py - y1) * dy) / d2))
        vx, vy = x1 + t * dx - px, y1 + t * dy - py
        nejmensi = min(nejmensi, vx * vx + vy * vy)
    return nejmensi ** 0.5


def misto_pro_popisek(casti, okno):
    """Najde v největší části státu bod, který je nejdál od hranic
    (střed největšího kruhu, který se do státu vejde). Vrací (x, y, poloměr)."""
    ox, oy, ow, oh = okno
    casti = [c for c in casti if len(c) >= 3]
    if not casti:
        return None
    poly = max(casti, key=plocha)
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    x0, x1 = max(min(xs), ox), min(max(xs), ox + ow)
    y0, y1 = max(min(ys), oy), min(max(ys), oy + oh)
    if x0 >= x1 or y0 >= y1:
        return None

    nejlepsi = None
    for krok in range(2):                      # hrubé hledání, pak zpřesnění
        n = 24 if krok == 0 else 10
        if krok == 1:
            bx, by, br = nejlepsi
            sx, sy = (x1 - x0) / 24, (y1 - y0) / 24
            x0, x1, y0, y1 = bx - sx, bx + sx, by - sy, by + sy
        for i in range(n + 1):
            for j in range(n + 1):
                px = x0 + (x1 - x0) * i / n
                py = y0 + (y1 - y0) * j / n
                if not (ox <= px <= ox + ow and oy <= py <= oy + oh):
                    continue
                if not je_uvnitr(px, py, poly):
                    continue
                r = vzdalenost_k_okraji(px, py, poly)
                # popisek nesmí přečnívat přes okraj výřezu (Rusko u Uralu)
                r = min(r, px - ox, ox + ow - px, py - oy, oy + oh - py)
                if nejlepsi is None or r > nejlepsi[2]:
                    nejlepsi = (px, py, r)
        if nejlepsi is None:
            return None
    return nejlepsi


def text_hodnoty(v):
    """Krátký zápis čísla anglicky: 1,234 / 45.3 / 7."""
    if abs(v) >= 100:
        return f"{v:,.0f}"
    if v == int(v):
        return f"{v:.0f}"
    return f"{v:.1f}"


def je_svetla(barva):
    r, g, b = (int(barva[i:i + 2], 16) for i in (1, 3, 5))
    return 0.299 * r + 0.587 * g + 0.114 * b > 150


def pridej_popisky(root, zobrazene, data, okno):
    hodnoty = {c["code"]: (c["value"], c["color"], c.get("odhad", False)) for c in data["countries"]}
    casti_statu = {}
    for e in zobrazene:
        kod = kod_statu(e)
        if kod in hodnoty:
            casti_statu.setdefault(kod, []).extend(body_cesty(e.get("d", "")))

    pocet = 0
    for kod, casti in casti_statu.items():
        misto = misto_pro_popisek(casti, okno)
        if not misto:
            continue
        x, y, r = misto
        hodnota, barva, odhad = hodnoty[kod]
        text = ("~" if odhad else "") + text_hodnoty(hodnota)   # ~ = odhad, ne data Eurostatu
        # písmo tak velké, aby se text vešel do kruhu o poloměru r
        velikost = min(PISMO_MAX, r * 1.1, 1.8 * r / (0.62 * max(len(text), 2)))
        if velikost < PISMO_MIN:
            continue

        svetla = je_svetla(barva)
        spolecne = {
            "data-kod": kod,
            "x": f"{x:.2f}", "y": f"{y:.2f}", "dy": "0.35em",
            "font-family": FONT, "font-weight": "bold", "font-size": f"{velikost:.2f}",
            "text-anchor": "middle",
        }
        if not svetla:
            # tmavý obrys pod bílým textem, aby byl čitelný
            obrys = ET.SubElement(root, "text", dict(
                spolecne, fill="none", stroke=BARVA_POZADI,
                **{"stroke-width": f"{velikost * 0.18:.2f}", "stroke-linejoin": "round"}))
            obrys.text = text
        popisek = ET.SubElement(root, "text", dict(
            spolecne, fill="#1A1A1A" if svetla else "#FFFFFF", stroke="none"))
        popisek.text = text
        pocet += 1
    return pocet


def obarvi_mapu(data):
    tree = ET.parse(input_file)
    root = tree.getroot()

    # kód státu -> barva z gradientu, kterou spočítal script.py
    selected = {c["code"]: c["color"] for c in data["countries"]}
    # Každý stát z mapy zůstane viditelný; chybějící data dostanou neutrální barvu.
    for kod in KODY_MAPY.values():
        selected.setdefault(kod, BARVA_BEZ_DAT)
    for kod in ZVLASTNI_TRIDY.values():
        selected.setdefault(kod, BARVA_BEZ_DAT)
    for kod in data.get("bez_dat", []):
        selected.setdefault(kod, BARVA_BEZ_DAT)

    zobrazene = []
    for e in root.iter():
        if e.tag.endswith("circle"):
            e.set("display", "none")

        if e.tag.endswith("path"):
            barva = selected.get(kod_statu(e))
            if barva:
                # Mapa obsahuje více regionálních cest pro jeden stát. Barva je
                # nastavena přímo do style, protože source SVG používá fill:inherit.
                style = [p for p in e.get("style", "").split(";") if p and not p.strip().startswith("fill:")]
                style.append(f"fill:{barva}")
                e.set("style", ";".join(style))
                e.set("fill", barva)
                e.set("data-kod", kod_statu(e))   # pro postupné odhalování ve videu
                e.set("stroke", BARVA_POZADI)
                e.set("stroke-width", TLOUSTKA_HRANIC)
                e.set("stroke-linejoin", "round")
                zobrazene.append(e)
            elif kod_statu(e):
                e.set("display", "none")   # stát není v datech -> schovat

    # Dodaná mapa už má správný evropský výřez; ponecháme její původní viewBox.
    x, y, w, h = map(float, root.get("viewBox").split())
    root.set("width", str(SIRKA_PX))
    root.set("height", str(round(SIRKA_PX * h / w)))

    # Tmavé pozadí (moře) jako obdélník pod mapou
    pozadi = ET.Element("rect", {"x": f"{x:.1f}", "y": f"{y:.1f}", "width": f"{w:.1f}",
                                 "height": f"{h:.1f}", "fill": BARVA_POZADI})
    root.insert(0, pozadi)

    if POPISKY:
        pocet = pridej_popisky(root, zobrazene, data, (x, y, w, h))
        print(f"Value labels: {pocet} countries")

    ET.register_namespace("", "http://www.w3.org/2000/svg")
    tree.write(output_file, encoding="utf-8", xml_declaration=True)

    return {c["code"] for c in data["countries"]} - {kod_statu(e) for e in zobrazene}


if __name__ == "__main__":
    with open(data_file, encoding="utf-8") as f:
        data = json.load(f)

    nenalezeno = obarvi_mapu(data)
    print("Map saved:", os.path.normpath(output_file))
    if nenalezeno:
        print("Not on the map (microstates):", ", ".join(sorted(nenalezeno)))
