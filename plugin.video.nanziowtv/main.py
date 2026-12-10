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

# Voci fisse del menu: vengono cercate per nome dentro MandraKodi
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
        log("errore JSON-RPC su {}: {}".format(percorso, risposta["error"]), xbmc.LOGERROR)
        return None
    elementi = risposta.get("result", {}).get("files", []) or []
    log("letti {} elementi da {}".format(len(elementi), percorso))
    return elementi


def normalizza(el):
    # Teniamo solo miniatura e icona: lo sfondo (fanart) di MandraKodi non viene copiato
    orig = el.get("art") or {}
    art = {}
    thumb = orig.get("thumb") or el.get("thumbnail")
    if thumb:
        art["thumb"] = str(thumb)
    if orig.get("icon"):
        art["icon"] = str(orig["icon"])
    return {
        "label": el.get("label") or el.get("title") or "?",
        "path": el["file"],
        "folder": el.get("filetype") == "directory",
        "art": art,
        "plot": el.get("plot", ""),
    }


def trova_cartella(radice, nome, max_letture=25):
    """Cerca per nome una cartella dentro l'addon sorgente (ricerca per livelli)."""
    cercato = pulisci(nome)
    coda = [radice]
    viste = set()
    while coda and len(viste) < max_letture:
        percorso = coda.pop(0)
        if percorso in viste:
            continue
        viste.add(percorso)
        elementi = leggi_directory(percorso) or []
        cartelle = [el for el in elementi if el.get("filetype") == "directory" and el.get("file")]
        for el in cartelle:
            if cercato in pulisci(el.get("label") or el.get("title")):
                return el["file"]
        coda.extend(el["file"] for el in cartelle)
    return None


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
        try:
            aggiungi_voce(normalizza(el), "sfoglia")
        except Exception:
            # una voce difettosa non deve bloccare tutte le altre
            log("voce saltata {}:\n{}".format(el, traceback.format_exc()), xbmc.LOGERROR)
    xbmcplugin.endOfDirectory(HANDLE)


def mostra_voce_fissa(nome):
    sorgente = id_sorgente()
    avviso("Cerco {}...".format(nome))
    trovata = trova_cartella("plugin://{}/".format(sorgente), nome)
    if not trovata:
        avviso("'{}' non trovata in MandraKodi".format(nome), xbmcgui.NOTIFICATION_ERROR)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        return
    mostra_sfoglia(trovata)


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
        voci = [(etichetta, build_url(action="voce", nome=cerca)) for etichetta, cerca in VOCI_FISSE]
    voci.append(("I miei contenuti", build_url(action="miei")))
    voci.append(("Sfoglia MandraKodi", build_url(action="dir", path="plugin://{}/".format(sorgente))))
    for nome, url in voci:
        xbmcplugin.addDirectoryItem(HANDLE, url, xbmcgui.ListItem(label=nome), True)
    xbmcplugin.endOfDirectory(HANDLE)


def riproduci(percorso):
    xbmcplugin.setResolvedUrl(HANDLE, True, listitem=xbmcgui.ListItem(path=percorso))


def router(paramstring):
    params = dict(parse_qsl(paramstring))
    action = params.get("action")
    try:
        if action == "play":
            riproduci(params["path"])
        elif action == "dir":
            mostra_sfoglia(params["path"])
        elif action == "voce":
            mostra_voce_fissa(params["nome"])
        elif action == "miei":
            mostra_miei()
        elif action == "add":
            aggiungi(params)
        elif action == "rimuovi":
            rimuovi(params["path"])
        else:
            menu_principale()
    except Exception as e:
        log("ERRORE in '{}':\n{}".format(action, traceback.format_exc()), xbmc.LOGERROR)
        avviso("Errore: {}".format(e)[:90], xbmcgui.NOTIFICATION_ERROR)
        try:
            xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        except Exception:
            pass


if __name__ == "__main__":
    router(sys.argv[2][1:])
