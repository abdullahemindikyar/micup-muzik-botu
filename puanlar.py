"""Oyun puanları; bu klasördeki puanlar.json'da sunucu sunucu saklanır."""

import json
import logging
import os

log = logging.getLogger("micup.puan")
DOSYA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "puanlar.json")
ODUL = (3, 2, 1)


def _oku():
    try:
        with open(DOSYA, encoding="utf-8") as d:
            return json.load(d)
    except FileNotFoundError:
        return {}
    except ValueError:
        # Bozuk dosyanın üstüne yazılırsa puanlar kaybolur; yeniden adlandırılır.
        log.warning("puanlar.json okunamadı, puanlar.bozuk.json olarak ayrıldı")
        os.replace(DOSYA, DOSYA.replace(".json", ".bozuk.json"))
        return {}


def ekle(sunucu_id, kazanclar):
    """kazanclar: [(kullanıcı id, ad, puan, birinci mi)]"""
    hepsi = _oku()
    tablo = hepsi.setdefault(str(sunucu_id), {})
    for kimlik, ad, puan, birinci in kazanclar:
        k = tablo.setdefault(str(kimlik), {"puan": 0, "galibiyet": 0})
        k["ad"] = ad
        k["puan"] += puan
        k["galibiyet"] += bool(birinci)
    gecici = DOSYA + ".yeni"
    with open(gecici, "w", encoding="utf-8") as d:
        json.dump(hepsi, d, ensure_ascii=False, indent=1)
    os.replace(gecici, DOSYA)


def siralama(sunucu_id):
    """[(ad, puan, galibiyet)], en yüksekten."""
    tablo = _oku().get(str(sunucu_id), {}).values()
    return sorted(((k["ad"], k["puan"], k["galibiyet"]) for k in tablo), key=lambda k: (-k[1], -k[2], k[0]))
