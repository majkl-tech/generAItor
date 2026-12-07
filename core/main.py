import json

from script import vytvor_scenar


def main():
    scenar = vytvor_scenar("Populace evropských zemí")

    # uložit pro další kroky (mapa, FFmpeg...)
    with open("scenar.json", "w", encoding="utf-8") as f:
        json.dump(scenar, f, ensure_ascii=False, indent=2)

    print(scenar["title"], f"({scenar['unit']})")

    print("Státy pro mapu:")
    for c in scenar["countries"]:
        print(" ", c["code"], c["name"], c["value"])

    print("Scény:")
    for i, scena in enumerate(scenar["scenes"]):
        print(i, scena["text"], scena["duration"], scena["highlight"])
        # tady navážou další kroky na video


if __name__ == "__main__":
    main()
