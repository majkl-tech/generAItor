import os
import json

from groq import Groq

# Kódy evropských států (ISO 3166-1 alpha-2), stejné jako id států v SVG mapě
EVROPA = {
    "AL", "AD", "AT", "BY", "BE", "BA", "BG", "HR", "CY", "CZ", "DK", "EE",
    "FI", "FR", "DE", "GR", "HU", "IS", "IE", "IT", "XK", "LV", "LI", "LT",
    "LU", "MT", "MD", "MC", "ME", "NL", "MK", "NO", "PL", "PT", "RO", "RU",
    "SM", "RS", "SK", "SI", "ES", "SE", "CH", "UA", "GB", "VA",
}

SYSTEM_PROMPT = (
    "Jsi scenárista krátkých videí o statistikách v Evropě. "
    "Odpovídej POUZE validním JSON v tomto tvaru:\n"
    "{\n"
    '  "title": str,\n'
    '  "unit": str,\n'
    '  "countries": [{"code": str, "name": str, "value": number}]\n'
    "}\n"
    "Pravidla:\n"
    "- title je krátký název videa, unit je jednotka hodnot (např. 'mil. obyvatel').\n"
    "- countries obsahuje všechny evropské státy; code je dvoupísmenný kód "
    "ISO 3166-1 alpha-2 velkými písmeny (např. DE, FR, CZ); value je číslo "
    "(bez textu a bez jednotky).\n"
    "- Nic dalšího kromě JSON nepiš."
)


def _uprav_scenar(scenar: dict) -> dict:
    """Ošetří odpověď od AI: správné typy, velká písmena kódů, jen evropské státy."""
    countries = []
    for c in scenar.get("countries", []):
        code = str(c.get("code", "")).strip().upper()
        try:
            value = float(c["value"])
        except (KeyError, TypeError, ValueError):
            continue
        if code in EVROPA:
            countries.append(
                {"code": code, "name": str(c.get("name", code)), "value": value}
            )

    return {
        "title": str(scenar.get("title", "")),
        "unit": str(scenar.get("unit", "")),
        "countries": countries,
    }


def vytvor_seznam_zemi(tema: str) -> dict:
    """Zavolá Groq a vrátí seznam zemí s jejich hodnotami pro mapu."""
    client = Groq(api_key=os.environ["GROQ_API_KEY"])

    odpoved = client.chat.completions.create(
        model="openai/gpt-oss-120b",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"Vytvoř seznam evropských států pro téma: {tema}.",
            },
        ],
        response_format={"type": "json_object"},
        temperature=0.7,
    )

    return _uprav_scenar(json.loads(odpoved.choices[0].message.content))


if __name__ == "__main__":
    data = vytvor_seznam_zemi("Populace evropských zemí")

    # uložit pro další krok (SVGeditor.py)
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(data["title"], f"({data['unit']})", len(data["countries"]), "států")
    for c in data["countries"]:
        print(" ", c["code"], c["name"], c["value"])
