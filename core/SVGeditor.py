
import json
import os
import xml.etree.ElementTree as ET


# Cesty k souborům
current_dir = os.path.dirname(os.path.abspath(__file__))
root_dir = os.path.join(current_dir, "..")

input_file = os.path.join(root_dir, "assets", "Europe_countries.svg")
data_file = os.path.join(root_dir, "data.json")
output_file = os.path.join(root_dir, "assets", "output.svg")


# Nastavení mapy
SVG = "{http://www.w3.org/2000/svg}"

VYLOUCENE_ZEME = {"XK", "AZ"}

SIRKA_PX = 2160
BARVA_POZADI = "#0d1b2a"
BARVA_BEZ_DAT = "#4A5568"
TLOUSTKA_HRANIC = "1.45"


# Úprava vlastností SVG
def nastav_vlastnosti(style, zmeny):
    vlastnosti = {}

    for cast in style.split(";"):
        if ":" in cast:
            klic, hodnota = cast.split(":", 1)
            vlastnosti[klic.strip()] = hodnota.strip()

    vlastnosti.update(zmeny)

    return ";".join(f"{k}:{v}" for k, v in vlastnosti.items())


# Hlavní funkce pro vytvoření mapy
def obarvi_mapu(data):

    tree = ET.parse(input_file)
    root = tree.getroot()

    # Načtení barev z JSON
    barvy = {
        c["code"]: c["color"]
        for c in data["countries"]
        if c["code"] not in VYLOUCENE_ZEME
    }

    # Vyhledání skupiny států
    countries = next(
        e for e in root.iter(SVG + "g")
        if e.get("id") == "countries"
    )

    # Obarvení států
    nalezene_zeme = set()

    for stat in countries:
        kod = stat.get("id", "").upper()

        if kod.startswith("MERGED-COVER-"):
            kod = kod.rsplit("-", 1)[-1]

        if len(kod) != 2 or kod in VYLOUCENE_ZEME:
            continue

        barva = barvy.get(kod, BARVA_BEZ_DAT)

        stat.set(
            "style",
            nastav_vlastnosti(
                stat.get("style", ""),
                {"fill": barva}
            )
        )

        nalezene_zeme.add(kod)

    # Skrytí Kosova
    for prvek in root.iter(SVG + "path"):
        if "KOS" in prvek.get("class", "").split():
            prvek.set("display", "none")

    # Úprava hranic států
    borders = next(
        (e for e in root.iter(SVG + "g")
         if e.get("id") == "borders"),
        None
    )

    if borders is not None:
        borders.set(
            "style",
            nastav_vlastnosti(
                borders.get("style", ""),
                {"stroke-width": TLOUSTKA_HRANIC}
            )
        )

    # Zachování původního výřezu mapy
    x, y, w, h = map(float, root.get("viewBox").split())

    root.set("width", str(SIRKA_PX))
    root.set("height", str(round(SIRKA_PX * h / w)))

    # Přidání tmavého pozadí
    pozadi = ET.Element("rect", {
        "x": str(x),
        "y": str(y),
        "width": str(w),
        "height": str(h),
        "fill": BARVA_POZADI
    })

    root.insert(0, pozadi)

    # Uložení výsledné mapy
    ET.register_namespace("", "http://www.w3.org/2000/svg")

    tree.write(
        output_file,
        encoding="utf-8",
        xml_declaration=True
    )

    # Státy z JSON, které nebyly nalezeny v mapě
    nenalezeno = set(barvy) - nalezene_zeme

    return nenalezeno


# Spuštění programu
if __name__ == "__main__":

    with open(data_file, encoding="utf-8") as f:
        data = json.load(f)

    nenalezeno = obarvi_mapu(data)

    print("Map saved:", os.path.normpath(output_file))

    if nenalezeno:
        print("Not on the map:", ", ".join(sorted(nenalezeno)))
