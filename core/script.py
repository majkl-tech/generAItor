import os
import json
import random
import colorsys

from groq import Groq

# Všechny evropské státy + Turecko a Kavkaz (ISO 3166-1 alpha-2), stejné jako id států v SVG mapě
EVROPA = {
    "AL": "Albánie", "AD": "Andorra", "AT": "Rakousko", "BY": "Bělorusko",
    "BE": "Belgie", "BA": "Bosna a Hercegovina", "BG": "Bulharsko",
    "HR": "Chorvatsko", "CY": "Kypr", "CZ": "Česko", "DK": "Dánsko",
    "EE": "Estonsko", "FI": "Finsko", "FR": "Francie", "DE": "Německo",
    "GR": "Řecko", "HU": "Maďarsko", "IS": "Island", "IE": "Irsko",
    "IT": "Itálie", "XK": "Kosovo", "LV": "Lotyšsko", "LI": "Lichtenštejnsko",
    "LT": "Litva", "LU": "Lucembursko", "MT": "Malta", "MD": "Moldavsko",
    "MC": "Monako", "ME": "Černá Hora", "NL": "Nizozemsko",
    "MK": "Severní Makedonie", "NO": "Norsko", "PL": "Polsko",
    "PT": "Portugalsko", "RO": "Rumunsko", "RU": "Rusko", "SM": "San Marino",
    "RS": "Srbsko", "SK": "Slovensko", "SI": "Slovinsko", "ES": "Španělsko",
    "SE": "Švédsko", "CH": "Švýcarsko", "UA": "Ukrajina",
    "GB": "Spojené království", "VA": "Vatikán",
    # Turecko a Kavkaz
    "TR": "Turecko", "GE": "Gruzie", "AM": "Arménie", "AZ": "Ázerbájdžán",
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

# Mikrostáty na mapě nejsou vidět, proto se nepočítají do rozsahu barev
# (jinak by např. Vatikán s mini hodnotou posunul celou škálu)
MIKROSTATY = {"AD", "LI", "MC", "SM", "VA"}

# Vyladěné dvojice barev (nejmenší hodnota -> největší), dobře vidět na
# tmavém pozadí. Groq vybere jednu podle tématu, Python dopočítá přechod.
PALETY = {
    "Plamen":       ("#FFE45E", "#FF2E63"),   # žlutá -> růžovo-červená
    "Led a oheň":   ("#4CC9F0", "#F72585"),   # azurová -> fuchsiová
    "Neon":         ("#00F5D4", "#9B5DE5"),   # tyrkysová -> fialová
    "Západ slunce": ("#FFB703", "#B5179E"),   # oranžová -> purpurová
    "Tropy":        ("#FFF275", "#0FA36B"),   # žlutá -> zelená
    "Limetka":      ("#C6FF00", "#00B4D8"),   # limetková -> modrozelená
    "Moře":         ("#80FFDB", "#4361EE"),   # mátová -> královsky modrá
    "Malina":       ("#FEE440", "#F15BB5"),   # citronová -> malinová
}

POKUSY = 3   # kolikrát zkusit Groq znovu, když vynechá nějaké státy

SYSTEM_PROMPT = (
    "Jsi scenárista krátkých videí o statistikách v Evropě. "
    "Odpovídej POUZE validním JSON v tomto tvaru:\n"
    "{\n"
    '  "title": str,\n'
    '  "unit": str,\n'
    '  "paleta": str,\n'
    '  "countries": [{"code": str, "value": number}]\n'
    "}\n"
    "Pravidla:\n"
    "- title je krátký a poutavý název videa, unit je jednotka hodnot "
    "(např. 'litrů na osobu', '%', 'dní v roce').\n"
    "- countries MUSÍ obsahovat KAŽDÝ z těchto států, žádný nevynechej: "
    + ", ".join(sorted(EVROPA)) + ". "
    "code je přesně jeden z těchto kódů; value je číslo (bez textu a bez jednotky).\n"
    "- paleta je název barevné palety, která se nejlépe hodí k tématu "
    "(např. voda -> Moře, teplo nebo alkohol -> Plamen, příroda -> Tropy). "
    "Vyber přesně jeden z: " + ", ".join(PALETY) + ".\n"
    "- Nic dalšího kromě JSON nepiš."
)

def gradient(t, color_min, color_max):
    """Barva mezi color_min (t=0) a color_max (t=1)."""
    # Přechod v HSL (odstín, světlost, sytost) místo RGB: barvy jdou přes
    # spektrum (žlutá -> oranžová -> červená) a nezešednou uprostřed.
    h1, l1, s1 = colorsys.rgb_to_hls(*[int(color_min[i:i + 2], 16) / 255 for i in (1, 3, 5)])
    h2, l2, s2 = colorsys.rgb_to_hls(*[int(color_max[i:i + 2], 16) / 255 for i in (1, 3, 5)])
    dh = h2 - h1
    if dh > 0.5:      # jít kratší cestou kolem barevného kruhu
        dh -= 1
    elif dh < -0.5:
        dh += 1
    rgb = colorsys.hls_to_rgb((h1 + dh * t) % 1, l1 + (l2 - l1) * t, s1 + (s2 - s1) * t)
    return "#%02X%02X%02X" % tuple(round(v * 255) for v in rgb)


def _uprav_scenar(scenar: dict) -> dict:
    """Ošetří odpověď od AI: správné typy, jen evropské státy, dopočítá barvy."""
    hodnoty = {}
    for c in scenar.get("countries", []):
        code = str(c.get("code", "")).strip().upper()
        try:
            value = float(c["value"])
        except (KeyError, TypeError, ValueError):
            continue
        if code in EVROPA:
            hodnoty[code] = value

    paleta = str(scenar.get("paleta", "")).strip()
    if paleta not in PALETY:
        paleta = random.choice(list(PALETY))   # Groq poslal nesmysl -> náhodná
    color_min, color_max = PALETY[paleta]

    # Barva podle pořadí, ne podle velikosti hodnoty: státy se rovnoměrně
    # rozloží po celém přechodu, takže mapa je pestrá, i když má jeden stát
    # obří hodnotu. Stejné hodnoty dostanou stejnou barvu.
    # Mikrostáty (na mapě nejsou vidět) se do pořadí nepočítají.
    poradi = sorted({v for k, v in hodnoty.items() if k not in MIKROSTATY})

    def pozice(v):
        mensich = sum(1 for x in poradi if x < v)
        return mensich / (len(poradi) - 1) if len(poradi) > 1 else 0.5

    countries = []
    for code, value in hodnoty.items():
        countries.append({
            "code": code,
            "name": EVROPA[code],
            "value": value,
            "color": gradient(min(pozice(value), 1.0), color_min, color_max),
        })

    return {
        "title": str(scenar.get("title", "")),
        "unit": str(scenar.get("unit", "")),
        "paleta": paleta,
        "color_min": color_min,
        "color_max": color_max,
        "countries": countries,
    }


def vytvor_seznam_zemi(oblast: str) -> dict:
    """Zavolá Groq: vymyslí téma z dané oblasti a vrátí všechny státy s hodnotami a barvami."""
    client = Groq(api_key=os.environ["GROQ_API_KEY"])

    nejlepsi = None
    for pokus in range(1, POKUSY + 1):
        odpoved = client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": (
                        f"Vymysli jedno konkrétní, zajímavé a měřitelné téma statistiky "
                        f"evropských států z oblasti: {oblast}. Vyhni se úplně běžným "
                        f"tématům jako počet obyvatel nebo HDP. Pak k němu uveď hodnoty "
                        f"pro všech {len(EVROPA)} států."
                    ),
                },
            ],
            response_format={"type": "json_object"},
            temperature=1.0,
        )
        data = _uprav_scenar(json.loads(odpoved.choices[0].message.content))

        if nejlepsi is None or len(data["countries"]) > len(nejlepsi["countries"]):
            nejlepsi = data
        chybi = set(EVROPA) - {c["code"] for c in data["countries"]}
        if not chybi:
            break
        print(f"Pokus {pokus}: chybí {len(chybi)} států ({', '.join(sorted(chybi))})")

    return nejlepsi


if __name__ == "__main__":
    oblast = random.choice(OBLASTI)
    print("Oblast:", oblast)

    data = vytvor_seznam_zemi(oblast)
    data["oblast"] = oblast

    # uložit pro další krok (SVGeditor.py)
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(data["title"], f"({data['unit']})",
          f"{len(data['countries'])}/{len(EVROPA)} států",
          "paleta", data["paleta"], data["color_min"], "->", data["color_max"])
    for c in sorted(data["countries"], key=lambda c: c["value"]):
        print(" ", c["code"], c["color"], c["name"], c["value"])
