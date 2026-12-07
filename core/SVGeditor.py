import json
import os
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
    "Cyprus": "CY", "Malta": "MT",
}

# Pevný výřez Evropy (x y šířka výška v souřadnicích mapy)
VYREZ = (920, 95, 300, 185)

BARVA_POZADI = "#0d1b2a"
BARVA_OSTATNI = "#3a4654"   # státy mimo data (např. Turecko, Afrika)


def kod_statu(e):
    """Vrátí kód státu (CZ, FR...) pro <path> v SVG."""
    return e.get("id") or TRIDA.get(e.get("class"))


def obarvi_mapu(data):
    tree = ET.parse(input_file)
    root = tree.getroot()

    # kód státu -> barva, kterou vybral Groq ve script.py
    selected = {c["code"]: c["color"] for c in data["countries"]}

    for e in root.iter():
        if e.tag.endswith("circle"):
            e.set("display", "none")

        if e.tag.endswith("path"):
            e.set("stroke", BARVA_POZADI)
            e.set("stroke-width", "0.3")
            e.set("fill", selected.get(kod_statu(e), BARVA_OSTATNI))

    # Zoom na Evropu (původní atribut "viewbox" malými písmeny odstraníme)
    x, y, w, h = VYREZ
    root.attrib.pop("viewbox", None)
    root.set("viewBox", f"{x} {y} {w} {h}")
    root.set("width", "1080")
    root.set("height", str(round(1080 * h / w)))

    # Tmavé pozadí (moře) jako obdélník pod mapou
    pozadi = ET.Element("rect", {"x": str(x), "y": str(y), "width": str(w),
                                 "height": str(h), "fill": BARVA_POZADI})
    root.insert(0, pozadi)

    ET.register_namespace("", "http://www.w3.org/2000/svg")
    tree.write(output_file, encoding="utf-8", xml_declaration=True)

    nenalezeno = set(selected) - {kod_statu(e) for e in root.iter() if e.tag.endswith("path")}
    return nenalezeno


if __name__ == "__main__":
    with open(data_file, encoding="utf-8") as f:
        data = json.load(f)

    nenalezeno = obarvi_mapu(data)
    print("Mapa uložena:", os.path.normpath(output_file))
    if nenalezeno:
        print("Na mapě chybí (mikrostáty):", ", ".join(sorted(nenalezeno)))
