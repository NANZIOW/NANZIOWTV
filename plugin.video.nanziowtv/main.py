# -*- coding: utf-8 -*-
import sys
import json
from urllib.parse import urlencode, parse_qsl

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin

ADDON = xbmcaddon.Addon()
HANDLE = int(sys.argv[1])
BASE_URL = sys.argv[0]


def id_sorgente():
    return ADDON.getSetting("addon_sorgente").strip()


def build_url(**params):
    return "{}?{}".format(BASE_URL, urlencode(params))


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


def mostra(percorso):
    elementi = leggi_directory(percorso)
    if elementi is None:
        xbmcgui.Dialog().notification("NANZIOW TV",
                                      "Impossibile leggere l'addon sorgente", xbmcgui.NOTIFICATION_ERROR)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        return

    xbmcplugin.setContent(HANDLE, "videos")
    for el in elementi:
        etichetta = el.get("label") or el.get("title") or "?"
        item = xbmcgui.ListItem(label=etichetta)
        art = el.get("art") or {}
        if el.get("thumbnail"):
            art.setdefault("thumb", el["thumbnail"])
        if art:
            item.setArt(art)

        if el.get("filetype") == "directory":
            url = build_url(action="dir", path=el["file"])
            xbmcplugin.addDirectoryItem(HANDLE, url, item, True)
        else:
            item.setInfo("video", {"title": etichetta, "plot": el.get("plot", "")})
            item.setProperty("IsPlayable", "true")
            url = build_url(action="play", path=el["file"])
            xbmcplugin.addDirectoryItem(HANDLE, url, item, False)
    xbmcplugin.endOfDirectory(HANDLE)


def riproduci(percorso):
    xbmcplugin.setResolvedUrl(HANDLE, True, listitem=xbmcgui.ListItem(path=percorso))


def router(paramstring):
    params = dict(parse_qsl(paramstring))
    action = params.get("action")
    if action == "play":
        riproduci(params["path"])
    elif action == "dir":
        mostra(params["path"])
    else:
        sorgente = id_sorgente()
        if not sorgente:
            xbmcgui.Dialog().ok("NANZIOW TV", "Imposta l'ID dell'addon sorgente nelle impostazioni.")
            ADDON.openSettings()
            xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
            return
        mostra("plugin://{}/".format(sorgente))


if __name__ == "__main__":
    router(sys.argv[2][1:])
