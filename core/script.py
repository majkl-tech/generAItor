import os
import re
import json
import random

from groq import Groq

# Kódy evropských států (ISO 3166-1 alpha-2), stejné jako id států v SVG mapě
EVROPA = {
    "AL", "AD", "AT", "BY", "BE", "BA", "BG", "HR", "CY", "CZ", "DK", "EE",
    "FI", "FR", "DE", "GR", "HU", "IS", "IE", "IT", "XK", "LV", "LI", "LT",
    "LU", "MT", "MD", "MC", "ME", "NL", "MK", "NO", "PL", "PT", "RO", "RU",
    "SM", "RS", "SK", "SI", "ES", "SE", "CH", "UA", "GB", "VA",
}

# Z těchto oblastí se při každém spuštění náhodně vybere jedna,
# Groq v ní pak sám vymyslí konkrétní téma -> každé video je jiné.
OBLASTI = [
    "ekonomika a peníze", "jídlo a pití", "sport", "příroda a krajina",
    "počasí a klima", "doprava a cestování", "zdraví a délka života",
    "vzdělání a školy", "technologie a internet", "kultura a zábava",
    "bydlení", "práce a platy", "turismus", "zvířata", "energie",
    "zvyky a životní styl", "historie", "geografie a rozloha",
]

SYSTEM_PROMPT = (
    "Jsi scenárista krátkých videí o statistikách v Evropě. "
    "Odpovídej POUZE validním JSON v tomto tvaru:\n"
    "{\n"
    '  "title": str,\n'
    '  "unit": str,\n'
    '  "countries": [{"code": str, "name": str, "value": number, "color": str}]\n'
    "}\n"
    "Pravidla:\n"
    "- title je krátký a poutavý název videa, unit je jednotka hodnot "
    "(např. 'mil. obyvatel', 'litrů na osobu', '%').\n"
    "- countries obsahuje všechny evropské státy; code je dvoupísmenný kód "
    "ISO 3166-1 alpha-2 velkými písmeny (např. DE, FR, CZ); name je český název; "
    "value je číslo (bez textu a bez jednotky).\n"
    "- color je barva státu jako hex kód ve tvaru #RRGGBB.\n"
    "- Barvy: rozděl státy podle hodnoty do 5 až 7 skupin. Každá skupina má "
    "výrazně JINOU barvu (jiný barevný tón, ne jen světlejší a tmavší odstín "
    "jedné barvy), např. postupně fialová, modrá, zelená, žlutá, oranžová, "
    "červená. Státy ve stejné skupině mají stejnou barvu. Barvy musí být "
    "syté a dobře viditelné na tmavě modrém pozadí.\n"
    "- Nic dalšího kromě JSON nepiš."
)

HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _uprav_scenar(scenar: dict) -> dict:
    """Ošetří odpověď od AI: správné typy, velká písmena kódů, jen evropské státy."""
    countries = []
    for c in scenar.get("countries", []):
        code = str(c.get("code", "")).strip().upper()
        try:
            value = float(c["value"])
        except (KeyError, TypeError, ValueError):
            continue
        color = str(c.get("color", "")).strip()
        if not HEX.match(color):
            color = "#888888"   # AI poslala nesmysl -> šedá, ať se nic nerozbije
        if code in EVROPA:
            countries.append(
                {"code": code, "name": str(c.get("name", code)),
                 "value": value, "color": color.upper()}
            )

    return {
        "title": str(scenar.get("title", "")),
        "unit": str(scenar.get("unit", "")),
        "countries": countries,
    }


def vytvor_seznam_zemi(oblast: str) -> dict:
    """Zavolá Groq: vymyslí téma z dané oblasti a vrátí státy s hodnotami a barvami."""
    client = Groq(api_key=os.environ["GROQ_API_KEY"])

    odpoved = client.chat.completions.create(
        model="openai/gpt-oss-120b",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    f"Vymysli jedno konkrétní, zajímavé a měřitelné téma statistiky "
                    f"evropských států z oblasti: {oblast}. Vyhni se úplně běžným "
                    f"tématům jako počet obyvatel nebo HDP. Pak k němu vytvoř seznam států."
                ),
            },
        ],
        response_format={"type": "json_object"},
        temperature=1.0,
    )

    return _uprav_scenar(json.loads(odpoved.choices[0].message.content))


if __name__ == "__main__":
    oblast = random.choice(OBLASTI)
    print("Oblast:", oblast)

    data = vytvor_seznam_zemi(oblast)
    data["oblast"] = oblast

    # uložit pro další krok (SVGeditor.py)
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(data["title"], f"({data['unit']})", len(data["countries"]), "států")
    for c in data["countries"]:
        print(" ", c["code"], c["color"], c["name"], c["value"])
