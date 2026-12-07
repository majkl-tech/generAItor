"""Skutečná data z Eurostatu (veřejné API, bez klíče).

Každá datová sada má:
  kod      – kód tabulky v Eurostatu
  filtr    – výběr řádků (pohlaví, jednotka...), aby na každý stát připadla jedna hodnota
  popis    – co číslo znamená (česky, pro Groq a do videa)
  jednotka – jednotka do videa
  nasob    – volitelně: hodnotu vynásobit (např. 1e-6 -> miliony)
"""
import json
import urllib.parse
import urllib.request

API = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"

DATASETY = [
    {"kod": "nrg_ind_ren", "filtr": {"nrg_bal": "REN", "unit": "PC"},
     "popis": "Podíl obnovitelných zdrojů na spotřebě energie", "jednotka": "%"},
    {"kod": "demo_mlexpec", "filtr": {"sex": "T", "age": "Y_LT1", "unit": "YR"},
     "popis": "Naděje dožití při narození", "jednotka": "let"},
    {"kod": "une_rt_a", "filtr": {"age": "Y15-74", "sex": "T", "unit": "PC_ACT"},
     "popis": "Míra nezaměstnanosti", "jednotka": "%"},
    {"kod": "road_eqs_carhab", "filtr": {"unit": "NR"},
     "popis": "Počet osobních aut na 1000 obyvatel", "jednotka": "aut na 1000 obyvatel"},
    {"kod": "demo_find", "filtr": {"indic_de": "TOTFERRT"},
     "popis": "Průměrný počet dětí na jednu ženu", "jednotka": "dětí na ženu"},
    {"kod": "demo_find", "filtr": {"indic_de": "AGEMOTH1"},
     "popis": "Průměrný věk matky při narození prvního dítěte", "jednotka": "let"},
    {"kod": "env_wasmun", "filtr": {"wst_oper": "GEN", "unit": "KG_HAB"},
     "popis": "Komunální odpad na obyvatele za rok", "jednotka": "kg na osobu"},
    {"kod": "earn_mw_cur", "filtr": {"currency": "EUR"},
     "popis": "Minimální mzda za měsíc", "jednotka": "€ měsíčně"},
    {"kod": "yth_demo_030", "filtr": {"sex": "T", "unit": "AVG"},
     "popis": "Průměrný věk, kdy mladí odcházejí od rodičů", "jednotka": "let"},
    {"kod": "ilc_peps01n", "filtr": {"sex": "T", "age": "TOTAL", "unit": "PC"},
     "popis": "Podíl lidí ohrožených chudobou nebo sociálním vyloučením", "jednotka": "%"},
    {"kod": "edat_lfse_03", "filtr": {"isced11": "ED5-8", "age": "Y25-34", "sex": "T", "unit": "PC"},
     "popis": "Podíl vysokoškoláků ve věku 25–34 let", "jednotka": "%"},
    {"kod": "tour_occ_ninat", "filtr": {"c_resid": "TOTAL", "unit": "NR", "nace_r2": "I551-I553"},
     "popis": "Počet nocí strávených turisty v ubytování za rok", "jednotka": "mil. nocí",
     "nasob": 1e-6},
    {"kod": "prc_ppp_ind", "filtr": {"na_item": "PLI_EU27_2020", "ppp_cat": "GDP"},
     "popis": "Cenová hladina – jak drahá je země (průměr EU = 100)", "jednotka": "EU = 100"},
    {"kod": "prc_hicp_aind", "filtr": {"coicop": "CP00", "unit": "RCH_A_AVG"},
     "popis": "Roční inflace", "jednotka": "%"},
    {"kod": "isoc_ci_ifp_iu", "filtr": {"ind_type": "IND_TOTAL", "indic_is": "I_ILT12", "unit": "PC_IND"},
     "popis": "Podíl lidí, kteří za poslední rok použili internet", "jednotka": "%"},
]

# Eurostat používá jiné kódy než ISO pro Řecko a Británii
KODY = {"EL": "GR", "UK": "GB"}

MAX_STARI = 2   # bere se jen hodnota nejvýš 2 roky starší než nejnovější rok v sadě


def _stahni_json(dataset, od_roku):
    parametry = dict(dataset["filtr"], format="JSON", lang="EN", sinceTimePeriod=str(od_roku))
    url = API + dataset["kod"] + "?" + urllib.parse.urlencode(parametry)
    pozadavek = urllib.request.Request(url, headers={"User-Agent": "generAItor"})
    with urllib.request.urlopen(pozadavek, timeout=60) as odpoved:
        return json.loads(odpoved.read().decode("utf-8"))


def precti_hodnoty(j, povolene_kody):
    """Z odpovědi Eurostatu (JSON-stat) vytáhne nejnovější hodnotu pro každý stát.

    Vrací {kód_státu: (hodnota, období)}.
    """
    ids, velikosti = j["id"], j["size"]
    i_geo, i_cas = ids.index("geo"), ids.index("time")

    geo = {v: k for k, v in j["dimension"]["geo"]["category"]["index"].items()}
    cas = {v: k for k, v in j["dimension"]["time"]["category"]["index"].items()}

    # krok v plochém seznamu hodnot pro každý rozměr
    kroky = []
    for i in range(len(ids)):
        k = 1
        for s in velikosti[i + 1:]:
            k *= s
        kroky.append(k)

    nejnovejsi = {}
    for index, hodnota in j["value"].items():
        if hodnota is None:
            continue
        n = int(index)
        pozice = []
        for k in kroky:
            pozice.append(n // k)
            n %= k
        kod = geo[pozice[i_geo]]
        kod = KODY.get(kod, kod)
        if kod not in povolene_kody:
            continue
        obdobi = cas[pozice[i_cas]]
        if kod not in nejnovejsi or obdobi > nejnovejsi[kod][1]:
            nejnovejsi[kod] = (float(hodnota), obdobi)

    if not nejnovejsi:
        return {}

    # zahodit státy, kde je poslední číslo moc staré
    posledni_rok = max(int(o[:4]) for _, o in nejnovejsi.values())
    return {k: (v, o) for k, (v, o) in nejnovejsi.items()
            if int(o[:4]) >= posledni_rok - MAX_STARI}


def nacti(dataset, povolene_kody, od_roku):
    """Stáhne datovou sadu a vrátí {kód: (hodnota, období)} pro povolené státy."""
    hodnoty = precti_hodnoty(_stahni_json(dataset, od_roku), povolene_kody)
    nasob = dataset.get("nasob", 1)
    return {k: (round(v * nasob, 2), o) for k, (v, o) in hodnoty.items()}
