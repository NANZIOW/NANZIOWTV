# -*- coding: utf-8 -*-
import sys
import os
import json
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


def id_sorgente():
    return ADDON.getSetting("addon_sorgente").strip()


def build_url(**params):
    return "{}?{}".format(BASE_URL, urlencode(params))


def avviso(testo, icona=xbmcgui.NOTIFICATION_INFO):
    xbmcgui.Dialog().notification(TITOLO, testo, icona)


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
        json.dump(lista, f, ensure_ascii=False, indent=2)


def aggiungi(params):
    lista = carica_miei()
    if any(v["path"] == params["path"] for v in lista):
        avviso("Gia' presente in I miei contenuti")
        return
    lista.append({
        "label": params.get("label", "?"),
        "path": params["path"],
        "folder": params.get("folder") == "1",
        "art": {"thumb": params["thumb"]} if params.get("thumb") else {},
    })
    salva_miei(lista)
    avviso("Aggiunto a I miei contenuti")


def rimuovi(path):
    lista = [v for v in carica_miei() if v["path"] != path]
    salva_miei(lista)
    avviso("Rimosso da I miei contenuti")
    xbmc.executebuiltin("Container.Refresh")


# ---------- Lettura dell'addon sorgente ----------

def leggi_directory(percorso):
    richiesta = {
        "jsonrpc": "2.0", "id": 1, "method": "Files.GetDirectory",
        "params": {
            "directory": percorso, "media": "video",
            "properties": ["title", "plot", "art", "thumbnail"],
        },
    }
    risposta = json.loads(xbmc.executeJSONRPC(json.dumps(richiesta)))
    if "error" in risposta:
        xbmc.log("[nanziowtv] errore JSON-RPC: {}".format(risposta["error"]), xbmc.LOGERROR)
        return None
    return risposta.get("result", {}).get("files", [])


def normalizza(el):
    art = dict(el.get("art") or {})
    if el.get("thumbnail"):
        art.setdefault("thumb", el["thumbnail"])
    return {
        "label": el.get("label") or el.get("title") or "?",
        "path": el["file"],
        "folder": el.get("filetype") == "directory",
        "art": art,
        "plot": el.get("plot", ""),
    }


# ---------- Costruzione delle voci ----------

def aggiungi_voce(v, contesto):
    item = xbmcgui.ListItem(label=v["label"])
    art = dict(v.get("art") or {})
    if art:
        item.setArt(art)

    if v["folder"]:
        url = build_url(action="dir", path=v["path"])
    else:
        item.setInfo("video", {"title": v["label"], "plot": v.get("plot", "")})
        item.setProperty("IsPlayable", "true")
        url = build_url(action="play", path=v["path"])

    if contesto == "sfoglia":
        comando = build_url(action="add", label=v["label"], path=v["path"],
                            folder=1 if v["folder"] else 0,
                            thumb=art.get("thumb") or art.get("icon") or "")
        voce = ("Aggiungi a I miei contenuti", 'RunPlugin("{}")'.format(comando))
    else:
        comando = build_url(action="rimuovi", path=v["path"])
        voce = ("Rimuovi da I miei contenuti", 'RunPlugin("{}")'.format(comando))
    item.addContextMenuItems([voce])
    xbmcplugin.addDirectoryItem(HANDLE, url, item, v["folder"])


def mostra_sfoglia(percorso):
    elementi = leggi_directory(percorso)
    if elementi is None:
        avviso("Impossibile leggere l'addon sorgente", xbmcgui.NOTIFICATION_ERROR)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        return
    xbmcplugin.setContent(HANDLE, "videos")
    for el in elementi:
        aggiungi_voce(normalizza(el), "sfoglia")
    xbmcplugin.endOfDirectory(HANDLE)


def mostra_miei():
    lista = carica_miei()
    if not lista:
        avviso("Vuoto: aggiungi voci da Sfoglia MandraKodi (tasto OK premuto a lungo)")
    xbmcplugin.setContent(HANDLE, "videos")
    for v in lista:
        aggiungi_voce(v, "miei")
    xbmcplugin.endOfDirectory(HANDLE)


def menu_principale():
    sorgente = id_sorgente()
    if not sorgente:
        xbmcgui.Dialog().ok(TITOLO, "Imposta l'ID dell'addon sorgente nelle impostazioni.")
        ADDON.openSettings()
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        return
    voci = [
        ("I miei contenuti", build_url(action="miei")),
        ("Sfoglia MandraKodi", build_url(action="dir", path="plugin://{}/".format(sorgente))),
    ]
    for nome, url in voci:
        xbmcplugin.addDirectoryItem(HANDLE, url, xbmcgui.ListItem(label=nome), True)
    xbmcplugin.endOfDirectory(HANDLE)


def riproduci(percorso):
    xbmcplugin.setResolvedUrl(HANDLE, True, listitem=xbmcgui.ListItem(path=percorso))


def router(paramstring):
    params = dict(parse_qsl(paramstring))
    action = params.get("action")
    if action == "play":
        riproduci(params["path"])
    elif action == "dir":
        mostra_sfoglia(params["path"])
    elif action == "miei":
        mostra_miei()
    elif action == "add":
        aggiungi(params)
    elif action == "rimuovi":
        rimuovi(params["path"])
    else:
        menu_principale()


if __name__ == "__main__":
    router(sys.argv[2][1:])
