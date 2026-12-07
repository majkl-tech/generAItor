import os
import json
import random
import colorsys
import datetime

from groq import Groq

from eurostat import DATASETY, nacti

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
    "Jsi scenárista krátkých videí o statistikách v Evropě. Dostaneš skutečná "
    "data z Eurostatu. Odpovídej POUZE validním JSON v tomto tvaru:\n"
    '{"title": str, "paleta": str, "odhady": {"KÓD": number}}\n'
    "Pravidla:\n"
    "- title je krátký, poutavý název videa v češtině (nejvýš 45 znaků), "
    "který diváka zaujme, např. otázkou. NEPIŠ do něj jednotku ani čísla v závorce.\n"
    "- paleta je název barevné palety, která se nejlépe hodí k tématu "
    "(např. voda -> Moře, peníze nebo teplo -> Plamen, příroda -> Tropy). "
    "Vyber přesně jeden z: " + ", ".join(PALETY) + ".\n"
    "- odhady: pro KAŽDÝ stát ze seznamu 'Chybí data' odhadni co nejrealističtější "
    "hodnotu ve stejné jednotce. Vycházej ze svých znalostí o daném státu a z hodnot "
    "podobných sousedních států. Klíč je kód státu, hodnota je číslo.\n"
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
            print(f"Eurostat {dataset['kod']}: chyba ({chyba}), zkouším jinou sadu")
            continue
        viditelne = [k for k in hodnoty if k not in MIKROSTATY]
        if len(viditelne) >= MIN_STATU:
            return dataset, hodnoty
        print(f"Eurostat {dataset['kod']}: jen {len(viditelne)} států, zkouším jinou sadu")
    raise RuntimeError("Z Eurostatu se nepodařilo načíst žádnou datovou sadu")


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
        f"Téma: {dataset['popis']} (jednotka: {dataset['jednotka']}).\n"
        f"Skutečná data Eurostatu (od nejmenší hodnoty): {seznam}.\n"
        f"Chybí data: {', '.join(f'{k} ({EVROPA[k]})' for k in chybi) or 'žádné'}.\n"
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
        print("Groq selhal, použije se popis datové sady:", chyba)
    if paleta not in PALETY:
        paleta = random.choice(list(PALETY))

    # co Groq neodhadl, dostane medián skutečných hodnot
    median = sorted(znama.values())[len(znama) // 2]
    for kod in chybi:
        if kod not in odhady:
            print(f"Odhad pro {kod} chybí, použije se medián {median:g}")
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
        "zdroj": f"Zdroj: Eurostat ({dataset['kod']}), {rok}; odhad pro {', '.join(chybi) or '-'}",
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
    print(f"{len(data['countries'])} států, odhadnuté: {', '.join(data['odhadnute']) or '-'}",
          "| paleta", data["paleta"])
    for c in sorted(data["countries"], key=lambda c: c["value"]):
        print(" ", c["code"], c["color"], c["name"], c["value"], "odhad" if c["odhad"] else c["obdobi"])
