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
    '  "countries": [{"code": str, "name": str, "value": number}],\n'
    '  "scenes": [{"text": str, "duration": number, "highlight": [str]}]\n'
    "}\n"
    "Pravidla:\n"
    "- title je krátký název videa, unit je jednotka hodnot (např. 'mil. obyvatel').\n"
    "- countries obsahuje 10 až 20 evropských států; code je dvoupísmenný kód "
    "ISO 3166-1 alpha-2 velkými písmeny (např. DE, FR, CZ); value je číslo "
    "(bez textu a bez jednotky).\n"
    "- scenes má 4 až 6 scén; duration jsou sekundy (číslo); highlight je seznam "
    "kódů států z countries, o kterých scéna právě mluví (může být prázdný).\n"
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

    kody = {c["code"] for c in countries}

    scenes = []
    for s in scenar.get("scenes", []):
        try:
            duration = float(s["duration"])
        except (KeyError, TypeError, ValueError):
            duration = 5.0
        highlight = [
            str(k).strip().upper() for k in s.get("highlight", [])
            if str(k).strip().upper() in kody
        ]
        scenes.append(
            {"text": str(s.get("text", "")), "duration": duration, "highlight": highlight}
        )

    return {
        "title": str(scenar.get("title", "")),
        "unit": str(scenar.get("unit", "")),
        "countries": countries,
        "scenes": scenes,
    }


def vytvor_scenar(tema: str, jazyk: str = "česky") -> dict:
    """Zavolá Groq a vrátí scénář videa včetně dat států pro mapu."""
    client = Groq(api_key=os.environ["GROQ_API_KEY"])

    odpoved = client.chat.completions.create(
        model="openai/gpt-oss-120b",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"Vytvoř scénář o tématu: {tema}. Texty scén piš {jazyk}.",
            },
        ],
        response_format={"type": "json_object"},
        temperature=0.7,
    )
    return _uprav_scenar(json.loads(odpoved.choices[0].message.content))
