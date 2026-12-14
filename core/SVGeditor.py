import json
import os
import xml.etree.ElementTree as ET

# Cesty k souborům
current_dir = os.path.dirname(os.path.abspath(__file__))
root_dir = os.path.join(current_dir, "..")
input_file = os.path.join(root_dir, "assets", "Europe_countries.svg")
data_file = os.path.join(root_dir, "data.json")          # výstup z script.py (Groq)
output_file = os.path.join(root_dir, "assets", "output.svg")

# ISO 3166-1 alpha-3 kódy použité v class atributu dodané mapy -> alpha-2
KODY_MAPY = {
    "ALB": "AL", "AND": "AD", "ARM": "AM", "AUT": "AT",
    "BEL": "BE", "BGR": "BG", "BIH": "BA", "BLR": "BY", "CHE": "CH",
    "CZE": "CZ", "DEU": "DE", "DNK": "DK", "ESP": "ES", "EST": "EE",
    "FIN": "FI", "FRA": "FR", "GBR": "GB", "GEO": "GE", "GRC": "GR",
    "HRV": "HR", "HUN": "HU", "IRL": "IE", "ISL": "IS", "ITA": "IT",
    "LIE": "LI", "LTU": "LT", "LUX": "LU", "LVA": "LV",
    "MDA": "MD", "MKD": "MK", "MLT": "MT", "MNE": "ME", "NLD": "NL",
    "NOR": "NO", "POL": "PL", "PRT": "PT", "ROU": "RO", "RUS": "RU",
    "SMR": "SM", "SVK": "SK", "SVN": "SI", "SWE": "SE", "TUR": "TR",
    "UKR": "UA", "VAT": "VA",
}
ZVLASTNI_TRIDY = {"SPM": "FR", "BLM": "FR", "MAF": "FR", "ALD": "FI"}
VYLOUCENE_ZEME = {"XK", "AZ"}  # Kosovo and Azerbaijan are intentionally not coloured
SIRKA_PX = 2160      # vyšší rozlišení -> ostřejší hranice
BARVA_POZADI = "#0d1b2a"
TLOUSTKA_HRANIC = "1.45"
BARVA_BEZ_DAT = "#4A5568"   # státy, pro které Eurostat nemá data

def text_hodnoty(v):
    """Krátký zápis čísla anglicky: 1,234 / 45.3 / 7."""
    if abs(v) >= 100:
        return f"{v:,.0f}"
    if v == int(v):
        return f"{v:.0f}"
    return f"{v:.1f}"


def nastav_vlastnosti(style, zmeny):
    vlastnosti = dict(
        (cast.split(":", 1)[0].strip(), cast.split(":", 1)[1].strip())
        for cast in style.split(";") if ":" in cast
    )
    vlastnosti.update(zmeny)
    return ";".join(f"{k}:{v}" for k, v in vlastnosti.items())


def transformace(text):
    """Čte matrix() a translate(), které používají skupiny dodané mapy."""
    import re
    matice = []
    for nazev, obsah in re.findall(r"(matrix|translate)\(([^)]*)\)", text or ""):
        hodnoty = [float(v) for v in re.findall(r"[-+]?(?:\d*\.\d+|\d+\.?\d*)(?:[eE][-+]?\d+)?", obsah)]
        if nazev == "matrix" and len(hodnoty) == 6:
            matice.append(tuple(hodnoty))
        elif nazev == "translate" and hodnoty:
            matice.append((1, 0, 0, 1, hodnoty[0], hodnoty[1] if len(hodnoty) > 1 else 0))
    return matice


def transformuj_bod(bod, matice):
    x, y = bod
    for a, b, c, d, e, f in matice:
        x, y = a * x + c * y + e, b * x + d * y + f
    return x, y


def body_svg(d):
    """Vzorkuje M/L/H/V/C cest, které tvoří obrysy států v mapě."""
    import re
    tokeny = re.findall(r"[MmLlHhVvCcZz]|[-+]?(?:\d*\.\d+|\d+\.?\d*)(?:[eE][-+]?\d+)?", d or "")
    krouzky, krouzek = [], []
    x = y = sx = sy = 0.0
    prikaz = None
    i = 0
    while i < len(tokeny):
        if tokeny[i].isalpha():
            prikaz = tokeny[i]
            i += 1
            if prikaz in "Zz":
                if len(krouzek) >= 3:
                    krouzky.append(krouzek)
                krouzek = []
                x, y = sx, sy
                prikaz = None
            continue
        if prikaz is None:
            i += 1
            continue
        relative = prikaz.islower()
        cmd = prikaz.upper()
        if cmd in "ML":
            if i + 1 >= len(tokeny) or tokeny[i].isalpha():
                prikaz = None
                continue
            nx, ny = float(tokeny[i]), float(tokeny[i + 1]); i += 2
            if relative:
                nx, ny = x + nx, y + ny
            if cmd == "M":
                if len(krouzek) >= 3:
                    krouzky.append(krouzek)
                x, y = nx, ny
                sx, sy = x, y
                krouzek = [(x, y)]
                prikaz = "l" if relative else "L"
            else:
                x, y = nx, ny
                krouzek.append((x, y))
        elif cmd == "H":
            nx = float(tokeny[i]); i += 1
            x = x + nx if relative else nx
            krouzek.append((x, y))
        elif cmd == "V":
            ny = float(tokeny[i]); i += 1
            y = y + ny if relative else ny
            krouzek.append((x, y))
        elif cmd == "C":
            if i + 5 >= len(tokeny):
                break
            vals = [float(v) for v in tokeny[i:i + 6]]; i += 6
            if relative:
                c1 = (x + vals[0], y + vals[1]); c2 = (x + vals[2], y + vals[3]); end = (x + vals[4], y + vals[5])
            else:
                c1, c2, end = (vals[0], vals[1]), (vals[2], vals[3]), (vals[4], vals[5])
            ox, oy = x, y
            for step in range(1, 5):
                t = step / 4; u = 1 - t
                krouzek.append((u**3*ox + 3*u*u*t*c1[0] + 3*u*t*t*c2[0] + t**3*end[0],
                                u**3*oy + 3*u*u*t*c1[1] + 3*u*t*t*c2[1] + t**3*end[1]))
            x, y = end
    if len(krouzek) >= 3:
        krouzky.append(krouzek)
    return krouzky


def centroid(poly):
    area2 = sum(x1*y2 - x2*y1 for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]))
    if abs(area2) < 1e-8:
        return (sum(x for x, _ in poly) / len(poly), sum(y for _, y in poly) / len(poly))
    cx = sum((x1+x2)*(x1*y2-x2*y1) for (x1,y1),(x2,y2) in zip(poly,poly[1:]+poly[:1])) / (3*area2)
    cy = sum((y1+y2)*(x1*y2-x2*y1) for (x1,y1),(x2,y2) in zip(poly,poly[1:]+poly[:1])) / (3*area2)
    return cx, cy


def uvnitr(px, py, poly):
    inside = False
    for (x1,y1),(x2,y2) in zip(poly,poly[1:]+poly[:1]):
        if (y1 > py) != (y2 > py) and px < x1 + (py-y1)*(x2-x1)/(y2-y1):
            inside = not inside
    return inside


def misto_popisku(rings):
    """Vybere v největší souvislé části státu bod uvnitř hranice."""
    if not rings:
        return None
    poly = max(rings, key=lambda p: abs(sum(x1*y2-x2*y1 for (x1,y1),(x2,y2) in zip(p,p[1:]+p[:1]))))
    point = centroid(poly)
    if uvnitr(*point, poly):
        return point, poly
    ys = [sum(y for _, y in poly)/len(poly)]
    ymin, ymax = min(y for _, y in poly), max(y for _, y in poly)
    ys.extend(ymin + (ymax-ymin)*i/40 for i in range(1, 40))
    candidates = []
    for py in ys:
        xs = []
        for (x1,y1),(x2,y2) in zip(poly,poly[1:]+poly[:1]):
            if (y1 > py) != (y2 > py):
                xs.append(x1 + (py-y1)*(x2-x1)/(y2-y1))
        xs.sort()
        for left, right in zip(xs[::2], xs[1::2]):
            candidates.append((right-left, ((left+right)/2, py)))
    if not candidates:
        return None
    return max(candidates, key=lambda item:item[0])[1], poly


def pridej_popisky(root, country_groups, data, rodi):
    hodnoty = {c["code"]: c for c in data["countries"] if c["code"] not in VYLOUCENE_ZEME}
    pocet = 0
    for kod, skupina in country_groups.items():
        if kod not in hodnoty:
            continue
        rings = []
        for path in skupina.iter():
            if not path.tag.endswith("path") or "KOS" in path.get("class", "").split():
                continue
            chain, node = [], path
            while node is not None:
                chain.extend(transformace(node.get("transform", "")))
                node = rodi.get(node)
            for ring in body_svg(path.get("d", "")):
                rings.append([transformuj_bod(point, chain) for point in ring])
        found = misto_popisku(rings)
        if not found:
            continue
        (x, y), poly = found
        country = hodnoty[kod]
        text = ("~" if country.get("odhad") else "") + text_hodnoty(country["value"])
        xs, ys = [p[0] for p in poly], [p[1] for p in poly]
        width, height = max(xs)-min(xs), max(ys)-min(ys)
        size = min(34, width * 0.72 / max(len(text), 2), height * 0.52)
        if size < 5:
            continue
        common = {"data-kod": kod, "x": f"{x:.2f}", "y": f"{y:.2f}",
                  "font-family": "DejaVu Sans, Arial, sans-serif", "font-weight": "bold",
                  "font-size": f"{size:.2f}", "text-anchor": "middle",
                  "stroke-linejoin": "round", "paint-order": "stroke fill"}
        shadow = ET.SubElement(root, "text", dict(common, x=f"{x+1.7:.2f}", y=f"{y+2.2:.2f}",
                                                   fill="#000000", stroke="#000000", **{"stroke-width": "2.5"}))
        shadow.text = text
        label = ET.SubElement(root, "text", dict(common, fill="#FFFFFF", stroke="#111111",
                                                  **{"stroke-width": "1.6"}))
        label.text = text
        pocet += 1
    return pocet


def obarvi_mapu(data):
    tree = ET.parse(input_file)
    root = tree.getroot()

    # kód státu -> barva z gradientu, kterou spočítal script.py
    selected = {c["code"]: c["color"] for c in data["countries"] if c["code"] not in VYLOUCENE_ZEME}
    # Každý stát z mapy zůstane viditelný; chybějící data dostanou neutrální barvu.
    for kod in KODY_MAPY.values():
        if kod in VYLOUCENE_ZEME:
            continue
        selected.setdefault(kod, BARVA_BEZ_DAT)
    for kod in ZVLASTNI_TRIDY.values():
        selected.setdefault(kod, BARVA_BEZ_DAT)
    for kod in data.get("bez_dat", []):
        selected.setdefault(kod, BARVA_BEZ_DAT)

    svg = "{http://www.w3.org/2000/svg}"
    countries = next(e for e in root.iter(svg + "g") if e.get("id") == "countries")
    country_groups = {}
    for e in countries:
        kod = e.get("id", "").upper()
        if kod.startswith("MERGED-COVER-"):
            kod = kod.rsplit("-", 1)[-1]
        elif len(kod) == 2 and kod not in VYLOUCENE_ZEME:
            selected.setdefault(kod, BARVA_BEZ_DAT)
        if len(kod) == 2 and kod in selected:
            colour = selected[kod]
            e.set("style", nastav_vlastnosti(e.get("style", ""), {"fill": colour}))
            if e.get("id", "").lower() == kod.lower():
                country_groups[kod] = e

    # Kosovo is a separate shape inside the Serbian group; keep Serbia and hide Kosovo.
    for e in root.iter(svg + "path"):
        if "KOS" in e.get("class", "").split():
            e.set("display", "none")

    borders = next((e for e in root.iter(svg + "g") if e.get("id") == "borders"), None)
    if borders is not None:
        borders.set("style", nastav_vlastnosti(borders.get("style", ""),
                                                {"stroke-width": TLOUSTKA_HRANIC}))

    rodi = {child: parent for parent in root.iter() for child in parent}

    # Dodaná mapa už má správný evropský výřez; ponecháme její původní viewBox.
    x, y, w, h = map(float, root.get("viewBox").split())
    root.set("width", str(SIRKA_PX))
    root.set("height", str(round(SIRKA_PX * h / w)))

    # Tmavé pozadí (moře) jako obdélník pod mapou
    pozadi = ET.Element("rect", {"x": f"{x:.1f}", "y": f"{y:.1f}", "width": f"{w:.1f}",
                                 "height": f"{h:.1f}", "fill": BARVA_POZADI})
    root.insert(0, pozadi)

    pocet = pridej_popisky(root, country_groups, data, rodi)
    print(f"Value labels: {pocet} countries")

    ET.register_namespace("", "http://www.w3.org/2000/svg")
    tree.write(output_file, encoding="utf-8", xml_declaration=True)

    return {c["code"] for c in data["countries"] if c["code"] not in VYLOUCENE_ZEME} - set(country_groups)


if __name__ == "__main__":
    with open(data_file, encoding="utf-8") as f:
        data = json.load(f)

    nenalezeno = obarvi_mapu(data)
    print("Map saved:", os.path.normpath(output_file))
    if nenalezeno:
        print("Not on the map (microstates):", ", ".join(sorted(nenalezeno)))
