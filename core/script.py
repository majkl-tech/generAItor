import os
import json
import random
import colorsys
import datetime

from groq import Groq

from eurostat import DATASETY, nacti

# Všechny evropské státy + Turecko a Kavkaz (ISO 3166-1 alpha-2), stejné jako id států v SVG mapě
EVROPA = {
    "AL": "Albania", "AD": "Andorra", "AT": "Austria", "BY": "Belarus",
    "BE": "Belgium", "BA": "Bosnia and Herzegovina", "BG": "Bulgaria",
    "HR": "Croatia", "CY": "Cyprus", "CZ": "Czechia", "DK": "Denmark",
    "EE": "Estonia", "FI": "Finland", "FR": "France", "DE": "Germany",
    "GR": "Greece", "HU": "Hungary", "IS": "Iceland", "IE": "Ireland",
    "IT": "Italy", "XK": "Kosovo", "LV": "Latvia", "LI": "Liechtenstein",
    "LT": "Lithuania", "LU": "Luxembourg", "MT": "Malta", "MD": "Moldova",
    "MC": "Monaco", "ME": "Montenegro", "NL": "Netherlands",
    "MK": "North Macedonia", "NO": "Norway", "PL": "Poland",
    "PT": "Portugal", "RO": "Romania", "RU": "Russia", "SM": "San Marino",
    "RS": "Serbia", "SK": "Slovakia", "SI": "Slovenia", "ES": "Spain",
    "SE": "Sweden", "CH": "Switzerland", "UA": "Ukraine",
    "GB": "United Kingdom", "VA": "Vatican City",
    # Turecko a Kavkaz
    "TR": "Turkey", "GE": "Georgia", "AM": "Armenia", "AZ": "Azerbaijan",
}

# Mikrostáty na mapě nejsou vidět, proto se nepočítají do rozsahu barev
MIKROSTATY = {"AD", "LI", "MC", "SM", "VA"}

# Datová sada se použije, jen když má data aspoň pro tolik států
MIN_STATU = 25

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

SYSTEM_PROMPT = (
    "You write short viral videos about statistics in Europe. You get real "
    "data from Eurostat. Reply ONLY with valid JSON in this format:\n"
    '{"title": str, "paleta": str, "odhady": {"CODE": number}}\n'
    "Rules:\n"
    "- title is a short, catchy video title in ENGLISH (max 45 characters) "
    "that hooks the viewer, e.g. a question. Do NOT put the unit or numbers in brackets in it.\n"
    "- paleta is the name of the colour palette that best fits the topic "
    "(e.g. water -> Moře, money or heat -> Plamen, nature -> Tropy). "
    "Pick exactly one of: " + ", ".join(PALETY) + ".\n"
    "- odhady: for EVERY country in the 'Missing data' list, estimate the most "
    "realistic value in the same unit, based on your knowledge of that country and "
    "the values of similar neighbouring countries. Key is the country code, value is a number.\n"
    "- Write nothing except the JSON."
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


def obarvi(hodnoty, paleta):
    """Barva podle pořadí, ne podle velikosti hodnoty: státy se rovnoměrně
    rozloží po celém přechodu, takže mapa je pestrá, i když má jeden stát
    obří hodnotu. Stejné hodnoty dostanou stejnou barvu."""
    color_min, color_max = PALETY[paleta]
    poradi = sorted({v for k, v in hodnoty.items() if k not in MIKROSTATY})

    def pozice(v):
        mensich = sum(1 for x in poradi if x < v)
        return min(mensich / (len(poradi) - 1), 1.0) if len(poradi) > 1 else 0.5

    return {k: gradient(pozice(v), color_min, color_max) for k, v in hodnoty.items()}


def nacti_data():
    """Náhodně vybere datovou sadu z Eurostatu, která má dost států.
    Když jedna selže (výpadek, málo dat), zkusí další."""
    od_roku = datetime.date.today().year - 6
    poradi = random.sample(DATASETY, len(DATASETY))
    for dataset in poradi:
        try:
            hodnoty = nacti(dataset, set(EVROPA), od_roku)
        except Exception as chyba:
            print(f"Eurostat {dataset['kod']}: error ({chyba}), trying another dataset")
            continue
        viditelne = [k for k in hodnoty if k not in MIKROSTATY]
        if len(viditelne) >= MIN_STATU:
            return dataset, hodnoty
        print(f"Eurostat {dataset['kod']}: only {len(viditelne)} countries, trying another dataset")
    raise RuntimeError("Could not load any dataset from Eurostat")


def _rozumny_odhad(v, znama):
    """Odhad od Groqu oříznutý do rozumného rozsahu kolem skutečných hodnot."""
    lo, hi = min(znama), max(znama)
    rozpeti = (hi - lo) or abs(hi) or 1
    v = max(lo - rozpeti * 0.5, min(hi + rozpeti * 0.5, v))
    if lo >= 0:
        v = max(v, 0)
    return round(v, 1) if abs(v) < 100 else round(v)


def zeptej_se_groqu(dataset, hodnoty, chybi):
    """Groq napíše poutavý název, vybere paletu a odhadne hodnoty pro státy,
    které v Eurostatu chybí. Když selže, použije se popis a medián."""
    znama = {k: v for k, (v, _) in hodnoty.items()}
    seznam = ", ".join(f"{k} ({EVROPA[k]}) {v:g}" for k, v in sorted(znama.items(), key=lambda kv: kv[1]))
    zadani = (
        f"Topic: {dataset['popis']} (unit: {dataset['jednotka']}).\n"
        f"Real Eurostat data (from lowest value): {seznam}.\n"
        f"Missing data: {', '.join(f'{k} ({EVROPA[k]})' for k in chybi) or 'none'}.\n"
    )
    title, paleta, odhady = dataset["popis"], "", {}
    try:
        client = Groq(api_key=os.environ["GROQ_API_KEY"])
        odpoved = client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": zadani},
            ],
            response_format={"type": "json_object"},
            temperature=0.8,
        )
        vysledek = json.loads(odpoved.choices[0].message.content)
        title = str(vysledek.get("title", "")).strip() or dataset["popis"]
        paleta = str(vysledek.get("paleta", "")).strip()
        for kod, v in (vysledek.get("odhady") or {}).items():
            kod = str(kod).strip().upper()
            try:
                if kod in chybi:
                    odhady[kod] = _rozumny_odhad(float(v), list(znama.values()))
            except (TypeError, ValueError):
                pass
    except Exception as chyba:
        print("Groq failed, using the dataset description instead:", chyba)
    if paleta not in PALETY:
        paleta = random.choice(list(PALETY))

    # co Groq neodhadl, dostane medián skutečných hodnot
    median = sorted(znama.values())[len(znama) // 2]
    for kod in chybi:
        if kod not in odhady:
            print(f"No estimate for {kod}, using the median {median:g}")
            odhady[kod] = median
    return title, paleta, odhady


def vytvor_seznam_zemi():
    dataset, hodnoty = nacti_data()
    chybi = sorted(set(EVROPA) - set(hodnoty) - MIKROSTATY)
    title, paleta, odhady = zeptej_se_groqu(dataset, hodnoty, chybi)

    vse = {k: v for k, (v, _) in hodnoty.items()}
    vse.update(odhady)
    barvy = obarvi(vse, paleta)

    roky = sorted({o[:4] for _, o in hodnoty.values()})
    rok = roky[-1] if len(roky) == 1 else f"{roky[0]}–{roky[-1]}"

    countries = [
        {"code": k, "name": EVROPA[k], "value": v, "obdobi": o, "odhad": False, "color": barvy[k]}
        for k, (v, o) in hodnoty.items()
    ] + [
        {"code": k, "name": EVROPA[k], "value": v, "obdobi": None, "odhad": True, "color": barvy[k]}
        for k, v in odhady.items()
    ]

    return {
        "title": title,
        "unit": dataset["jednotka"],
        "popis": dataset["popis"],
        "zdroj": f"Source: Eurostat ({dataset['kod']}), {rok}; estimated: {', '.join(chybi) or '-'}",
        "dataset": dataset["kod"],
        "paleta": paleta,
        "color_min": PALETY[paleta][0],
        "color_max": PALETY[paleta][1],
        "countries": countries,
        "odhadnute": chybi,
    }


if __name__ == "__main__":
    data = vytvor_seznam_zemi()

    # uložit pro další krok (SVGeditor.py)
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(data["title"], f"({data['unit']})")
    print(data["popis"], "|", data["zdroj"])
    print(f"{len(data['countries'])} countries, estimated: {', '.join(data['odhadnute']) or '-'}",
          "| palette", data["paleta"])
    for c in sorted(data["countries"], key=lambda c: c["value"]):
        print(" ", c["code"], c["color"], c["name"], c["value"], "estimate" if c["odhad"] else c["obdobi"])
