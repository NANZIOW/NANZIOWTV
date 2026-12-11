# -*- coding: utf-8 -*-
import sys
import re
import json
import traceback
from urllib.parse import urlencode, parse_qsl

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin

ADDON = xbmcaddon.Addon()
HANDLE = int(sys.argv[1])
BASE_URL = sys.argv[0]
TITOLO = "NANZIOW TV"

# (nome mostrato, nome della cartella da cercare, cartella dentro cui cercarla)
VOCI_FISSE = [
    ("PARTITE DEL GIORNO", "LAST MINUTE", ""),
    ("SKY SPORT", "SKY (M3U8)", ""),
    ("CANALI ITA MISTI", "ITA DADDY (Online)", "LIVE"),
]


def sorgente():
    return ADDON.getSetting("addon_sorgente").strip() or "plugin.video.mandrakodi"


def build_url(**params):
    return "{}?{}".format(BASE_URL, urlencode(params))


def avviso(testo, errore=False):
    icona = xbmcgui.NOTIFICATION_ERROR if errore else xbmcgui.NOTIFICATION_INFO
    xbmcgui.Dialog().notification(TITOLO, testo, icona)


def pulisci(testo):
    senza_tag = re.sub(r"\[/?[A-Za-z]+[^\]]*\]", "", testo or "")
    return re.sub(r"\s+", "", senza_tag).lower()


def leggi_directory(percorso):
    richiesta = {
        "jsonrpc": "2.0", "id": 1, "method": "Files.GetDirectory",
        "params": {"directory": percorso, "media": "video",
                   "properties": ["title", "plot", "art", "thumbnail"]},
    }
    risposta = json.loads(xbmc.executeJSONRPC(json.dumps(richiesta)))
    if "error" in risposta:
        xbmc.log("[nanziowtv] errore su {}: {}".format(percorso, risposta["error"]), xbmc.LOGERROR)
        return None
    return risposta.get("result", {}).get("files", []) or []


def trova_cartella(radice, nome, max_letture=25):
    cercato = pulisci(nome)
    coda = [radice]
    viste = set()
    while coda and len(viste) < max_letture:
        percorso = coda.pop(0)
        if percorso in viste:
            continue
        viste.add(percorso)
        cartelle = [el for el in (leggi_directory(percorso) or [])
                    if el.get("filetype") == "directory" and el.get("file")]
        for el in cartelle:
            if cercato in pulisci(el.get("label") or el.get("title")):
                return el["file"]
        coda.extend(el["file"] for el in cartelle)
    return None


def mostra(percorso):
    elementi = leggi_directory(percorso)
    if elementi is None:
        avviso("Impossibile leggere MandraKodi", True)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        return
    xbmcplugin.setContent(HANDLE, "videos")
    for el in elementi:
        try:
            nome = el.get("label") or el.get("title") or "?"
            item = xbmcgui.ListItem(label=nome)
            thumb = (el.get("art") or {}).get("thumb") or el.get("thumbnail")
            if thumb:
                item.setArt({"thumb": str(thumb)})
            if el.get("filetype") == "directory":
                url = build_url(action="dir", path=el["file"])
                xbmcplugin.addDirectoryItem(HANDLE, url, item, True)
            else:
                item.setInfo("video", {"title": nome, "plot": el.get("plot", "")})
                item.setProperty("IsPlayable", "true")
                url = build_url(action="play", path=el["file"])
                xbmcplugin.addDirectoryItem(HANDLE, url, item, False)
        except Exception:
            xbmc.log("[nanziowtv] voce saltata:\n" + traceback.format_exc(), xbmc.LOGERROR)
    xbmcplugin.endOfDirectory(HANDLE)


def mostra_voce(nome, dentro=""):
    radice = "plugin://{}/".format(sorgente())
    trovata = None
    if dentro:
        cartella = trova_cartella(radice, dentro, 40)
        if cartella:
            trovata = trova_cartella(cartella, nome, 40)
    if not trovata:
        trovata = trova_cartella(radice, nome, 90)
    if not trovata:
        avviso("'{}' non trovata in MandraKodi".format(nome), True)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        return
    mostra(trovata)


def menu():
    for etichetta, cerca, dentro in VOCI_FISSE:
        url = build_url(action="voce", nome=cerca, dentro=dentro)
        xbmcplugin.addDirectoryItem(HANDLE, url, xbmcgui.ListItem(label="[COLOR green]" + etichetta + "[/COLOR]"), True)
    xbmcplugin.addDirectoryItem(HANDLE, build_url(action="tools"),
                                xbmcgui.ListItem(label="[COLOR green]TOOLS[/COLOR]"), True)
    xbmcplugin.endOfDirectory(HANDLE)


def menu_tools():
    xbmcplugin.addDirectoryItem(HANDLE, build_url(action="speedtest"),
                                xbmcgui.ListItem(label="SPEED TEST"), True)
    xbmcplugin.endOfDirectory(HANDLE)


def speedtest():
    import time
    import urllib.request
    FERMATI.set()  # ferma il chiudi-finestre, cosi' il risultato resta a schermo
    barra = xbmcgui.DialogProgress()
    barra.create("SPEED TEST", "Misuro la latenza...")
    ping = download = upload = None
    try:
        headers = {"User-Agent": "Mozilla/5.0"}
        base = "https://speed.cloudflare.com/"
        # latenza: tempo per ricevere i primi byte di una richiesta minuscola
        tempi = []
        for _ in range(3):
            t0 = time.time()
            urllib.request.urlopen(urllib.request.Request(base + "__down?bytes=1", headers=headers), timeout=10).read()
            tempi.append((time.time() - t0) * 1000)
        ping = min(tempi)
        # download: scarica fino a 8 secondi
        barra.update(25, "Misuro il download...")
        t0 = time.time()
        letti = 0
        risposta = urllib.request.urlopen(
            urllib.request.Request(base + "__down?bytes=100000000", headers=headers), timeout=15)
        while time.time() - t0 < 8:
            if barra.iscanceled():
                break
            blocco = risposta.read(65536)
            if not blocco:
                break
            letti += len(blocco)
        durata = max(time.time() - t0, 0.001)
        download = letti * 8 / durata / 1e6
        risposta.close()
        # upload: invia 8 MB
        if not barra.iscanceled():
            barra.update(65, "Misuro l'upload...")
            dati = b"0" * 8000000
            t0 = time.time()
            urllib.request.urlopen(urllib.request.Request(
                base + "__up", data=dati, headers=headers, method="POST"), timeout=30).read()
            upload = len(dati) * 8 / max(time.time() - t0, 0.001) / 1e6
    except Exception:
        xbmc.log("[nanziowtv] speedtest:\n" + traceback.format_exc(), xbmc.LOGERROR)
    finally:
        barra.close()
    righe = []
    righe.append("Latenza: {:.0f} ms".format(ping) if ping is not None else "Latenza: non disponibile")
    righe.append("Download: {:.1f} Mbps".format(download) if download is not None else "Download: non disponibile")
    righe.append("Upload: {:.1f} Mbps".format(upload) if upload is not None else "Upload: non disponibile")
    xbmcgui.Dialog().ok("SPEED TEST", "\n".join(righe))
    xbmcplugin.addDirectoryItem(HANDLE, build_url(action="speedtest"),
                                xbmcgui.ListItem(label="Rifai il test"), True)
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)


import threading
FERMATI = threading.Event()


def chiudi_dialoghi(fermati):
    # chiude da solo i messaggi OK di MandraKodi (es. "Cerca il gruppo su Telegram")
    while not fermati.is_set():
        try:
            if xbmc.getCondVisibility("Window.IsActive(okdialog)"):
                xbmc.executebuiltin("Dialog.Close(okdialog,true)")
        except Exception:
            pass
        xbmc.sleep(100)


def router(paramstring):
    threading.Thread(target=chiudi_dialoghi, args=(FERMATI,), daemon=True).start()
    try:
        _router(paramstring)
    finally:
        FERMATI.set()


def _router(paramstring):
    params = dict(parse_qsl(paramstring))
    action = params.get("action")
    try:
        if action == "play":
            percorso = params["path"]
            xbmcplugin.setResolvedUrl(HANDLE, True, listitem=xbmcgui.ListItem(path=percorso))
        elif action == "dir":
            mostra(params["path"])
        elif action == "tools":
            menu_tools()
        elif action == "speedtest":
            speedtest()
        elif action == "voce":
            mostra_voce(params["nome"], params.get("dentro", ""))
        else:
            menu()
    except Exception:
        errore = traceback.format_exc()
        xbmc.log("[nanziowtv] ERRORE:\n" + errore, xbmc.LOGERROR)
        xbmcgui.Dialog().textviewer(TITOLO + " - errore", errore)
        try:
            xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        except Exception:
            pass


if __name__ == "__main__":
    router(sys.argv[2][1:])
