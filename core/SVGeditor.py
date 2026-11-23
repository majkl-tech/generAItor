import json
import os
import xml.etree.ElementTree as ET
from svgpathtools import parse_path

# Barvy států
data = """
{
    "changes": [
        {"country_id": "Czech Republic", "hex_code": "#FF0000"},
        {"country_id": "Germany", "hex_code": "#00FF00"},
        {"country_id": "France", "hex_code": "#0000FF"}
    ]
}
"""

# Cesty k souborům
current_dir = os.path.dirname(os.path.abspath(__file__))
input_file = os.path.join(current_dir, "..", "assets", "world (1).svg")
output_file = os.path.join(current_dir, "..", "assets", "output.svg")

# Načtení SVG a JSON
tree = ET.parse(input_file)
root = tree.getroot()
changes = json.loads(data)["changes"]

# Vybrané státy
selected = {
    item["country_id"]: item["hex_code"]
    for item in changes
}

# Změna barev a schování ostatních států
bounds = []

for e in root.iter():

    if e.tag.endswith("circle"):
        e.set("display", "none")

    if e.tag.endswith("path"):

        country = e.get("class") or e.get("name")

        if country in selected:
            e.set("fill", selected[country])
            bounds.append(parse_path(e.get("d")).bbox())

        else:
            e.set("display", "none")

# Automatické vycentrování a zoom
min_x = min(b[0] for b in bounds)
max_x = max(b[1] for b in bounds)
min_y = min(b[2] for b in bounds)
max_y = max(b[3] for b in bounds)

padding = max(max_x - min_x, max_y - min_y) * 0.05

width = max_x - min_x + 2 * padding
height = max_y - min_y + 2 * padding

root.set("viewBox", f"{min_x-padding} {min_y-padding} {width} {height}")
root.set("width", "1200")
root.set("height", str(1200 * height / width))

# Uložení
ET.register_namespace("", "http://www.w3.org/2000/svg")
tree.write(output_file, encoding="utf-8", xml_declaration=True)