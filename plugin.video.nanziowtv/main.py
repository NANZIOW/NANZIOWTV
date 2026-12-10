# -*- coding: utf-8 -*-
import sys
import os
import re
import json
import traceback
from urllib.parse import urlencode, parse_qsl

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin
import xbmcvfs

ADDON = xbmcaddon.Addon()
HANDLE = int(sys.argv[1])
BASE_URL = sys.argv[0]
PROFILO = xbmcvfs.translatePath(ADDON.getAddonInfo("profile"))
FILE_MIEI = os.path.join(PROFILO, "miei_contenuti.json")
TITOLO = "NANZIOW TV"

# Voci fisse del menu: (nome mostrato, nome della cartella da cercare dentro MandraKodi)
VOCI_FISSE = [
    ("PARTITE DEL GIORNO", "LAST MINUTE"),
    ("SKY SPORT", "SKY (M3U8)"),
]


def log(testo, livello=xbmc.LOGINFO):
    xbmc.log("[nanziowtv] {}".format(testo), livello)


def id_sorgente():
    return ADDON.getSetting("addon_sorgente").strip()


def build_url(**params):
    return "{}?{}".format(BASE_URL, urlencode(params))


def avviso(testo, icona=xbmcgui.NOTIFICATION_INFO):
    xbmcgui.Dialog().notification(TITOLO, testo, icona)


def pulisci(testo):
    """Toglie i tag colore/grassetto di Kodi e rende minuscolo, per confrontare i nomi."""
    return re.sub(r"\[/?[A-Za-z]+[^\]]*\]", "", testo or "").strip().lower()


# ---------- I miei contenuti (salvati su file) ----------

def carica_miei():
    try:
        with open(FILE_MIEI, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def salva_miei(lista):
    if not os.path.isdir(PROFILO):
        os.makedirs(PROFILO)
    with open(FILE_MIEI, "w", encoding="utf-8") as f:
        json.dump(lista, f,
