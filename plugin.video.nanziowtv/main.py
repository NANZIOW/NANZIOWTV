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

# (nome mostrato, nome della cartella da cercare, percorso dentro cui cercarla)
# Il percorso puo' avere piu' livelli separati da "/", per esempio "ON DEMAND/MOVIE CLUB"
VOCI_FISSE = [
    ("PARTITE DEL GIORNO", "LAST MINUTE", ""),
    ("SKY SPORT", "SKY (M3U8)", ""),
    ("CANALI ITA MISTI", "ITA DADDY (Online)", "LIVE"),
]

VOCI_ON_DEMAND = [
    ("CERCA FILM-SERIE", "CERCA FILM-SERIE", "ON DEMAND/MOVIE CLUB"),
    ("SALA 1", "SALA 1", "ON DEMAND/MOVIE CLUB"),
    ("VOD IPTV 1", "VOD IPTV 1", "ON DEMAND/MOVIE CLUB"),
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
    return re.sub(r"[\W_]+", "", senza_tag).lower()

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
        cartella = radice
        for passo in dentro.split("/"):
            cartella = trova_cartella(cartella, passo, 40)
            if not cartella:
                break
        if cartella:
            trovata = trova_cartella(cartella, nome, 40)
    if not trovata:
        trovata = trova_cartella(radice, nome, 90)
    if not trovata:
        avviso("'{}' non trovata in MandraKodi".format(nome), True)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        return
    mostra(trovata)


TOOLS_VOCI = [("SPEED TEST", "speedtest"), ("MOSTRA IP", "ip"),
              ("MOSTRA DNS", "dns"), ("PULISCI CACHE", "cache")]


def separatore(testo):
    xbmcplugin.addDirectoryItem(
        HANDLE, build_url(action="nulla"),
        xbmcgui.ListItem(label="[COLOR yellow][B]__________ {} __________[/B][/COLOR]".format(testo)), True)


def menu():
    separatore("LIVE")
    for etichetta, cerca, dentro in VOCI_FISSE:
        url = build_url(action="voce", nome=cerca, dentro=dentro)
        xbmcplugin.addDirectoryItem(HANDLE, url, xbmcgui.ListItem(label="[COLOR green]" + etichetta + "[/COLOR]"), True)
    def voci_sezione(voci):
    for etichetta, cerca, dentro in voci:
        url = build_url(action="voce", nome=cerca, dentro=dentro)
        xbmcplugin.addDirectoryItem(HANDLE, url, xbmcgui.ListItem(label="[COLOR green]" + etichetta + "[/COLOR]"), True)


def menu():
    separatore("LIVE")
    voci_sezione(VOCI_FISSE)
    separatore("ON DEMAND")
    voci_sezione(VOCI_ON_DEMAND)
    separatore("TOOLS")
    for etichetta, azione in TOOLS_VOCI:
        xbmcplugin.addDirectoryItem(HANDLE, build_url(action=azione), xbmcgui.ListItem(label=etichetta), True)
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)


def risultato(titolo, testo):
    FERMATI.set()  # ferma il chiudi-finestre, cosi' il risultato resta a schermo
    xbmcgui.Dialog().ok(titolo, testo)
    menu_tools()


def mostra_ip():
    import json as _json
    import urllib.request
    locale = xbmc.getInfoLabel("Network.IPAddress") or "non disponibile"
    righe = []
    try:
        req = urllib.request.Request("https://ipinfo.io/json", headers={"User-Agent": "Mozilla/5.0"})
        dati = _json.loads(urllib.request.urlopen(req, timeout=10).read().decode("utf-8"))
        righe.append("IP pubblico: {}".format(dati.get("ip", "?")))
        posto = ", ".join(x for x in (dati.get("city"), dati.get("region"), dati.get("country")) if x)
        if posto:
            righe.append("Posizione: {}".format(posto))
        if dati.get("org"):
            righe.append("Provider: {}".format(dati["org"]))
    except Exception:
        xbmc.log("[nanziowtv] ip:\n" + traceback.format_exc(), xbmc.LOGERROR)
        righe.append("IP pubblico: non disponibile (controlla la connessione)")
    righe.append("IP locale: {}".format(locale))
    risultato("MOSTRA IP", "\n".join(righe))


def mostra_dns():
    dns1 = xbmc.getInfoLabel("Network.DNS1Address")
    dns2 = xbmc.getInfoLabel("Network.DNS2Address")
    gateway = xbmc.getInfoLabel("Network.GatewayAddress")
    if not dns1 and not dns2:
        righe = ["DNS non disponibile su questo dispositivo.",
                 "Alcuni dispositivi (per esempio Android) non lo comunicano a Kodi."]
    else:
        righe = ["DNS primario: {}".format(dns1 or "-"),
                 "DNS secondario: {}".format(dns2 or "-")]
    if gateway:
        righe.append("Router (gateway): {}".format(gateway))
    risultato("MOSTRA DNS", "\n".join(righe))


def pulisci_cache():
    import os
    import xbmcvfs
    if not xbmcgui.Dialog().yesno(
            "PULISCI CACHE",
            "Cancello le miniature salvate e i vecchi pacchetti scaricati.\n"
            "Le immagini si riscaricano da sole. Continuare?"):
        menu_tools()
        return
    cartelle = ["special://thumbnails/", "special://home/addons/packages/"]
    file_tolti = 0
    byte_tolti = 0
    for cartella in cartelle:
        radice = xbmcvfs.translatePath(cartella)
        for base, _dirs, files in os.walk(radice):
            for nome in files:
                percorso = os.path.join(base, nome)
                try:
                    dimensione = os.path.getsize(percorso)
                    os.remove(percorso)
                    file_tolti += 1
                    byte_tolti += dimensione
                except Exception:
                    pass
    risultato("PULISCI CACHE", "Fatto.\nFile eliminati: {}\nSpazio liberato: {:.1f} MB\n"
              "Se le immagini non tornano, riavvia Kodi.".format(file_tolti, byte_tolti / 1048576.0))


def speedtest():
    import time
    import urllib.request
    FERMATI.set()  # ferma il chiudi-finestre, cosi' il risultato resta a schermo
    barra = xbmcgui.DialogProgress()
    barra.create("SPEED TEST", "Misuro la latenza...")
    ping = download = upload = None
    errori = []
    cf = {"User-Agent": "Mozilla/5.0", "Referer": "https://speed.cloudflare.com/",
          "Origin": "https://speed.cloudflare.com"}
    normale = {"User-Agent": "Mozilla/5.0"}
    try:
        # latenza: tempo per ricevere i primi byte di una richiesta minuscola
        tempi = []
        for _ in range(3):
            t0 = time.time()
            urllib.request.urlopen(urllib.request.Request(
                "https://speed.cloudflare.com/__down?bytes=1", headers=cf), timeout=10).read()
            tempi.append((time.time() - t0) * 1000)
        ping = min(tempi)
    except Exception as e:
        errori.append("ping: {}".format(e))
    # download: prova piu' server, si ferma al primo che funziona
    barra.update(25, "Misuro il download...")
    server = [("https://speed.cloudflare.com/__down?bytes=25000000", cf),
              ("http://proxy.ovh.net/files/100Mb.dat", normale),
              ("https://speed.hetzner.de/100MB.bin", normale),
              ("http://ipv4.download.thinkbroadband.com/50MB.zip", normale)]
    for url, intestazioni in server:
        if barra.iscanceled():
            break
        try:
            t0 = time.time()
            letti = 0
            risposta = urllib.request.urlopen(urllib.request.Request(url, headers=intestazioni), timeout=15)
            while time.time() - t0 < 8:
                if barra.iscanceled():
                    break
                blocco = risposta.read(65536)
                if not blocco:
                    break
                letti += len(blocco)
            risposta.close()
            if letti > 0:
                download = letti * 8 / max(time.time() - t0, 0.001) / 1e6
                break
        except Exception as e:
            errori.append("download: {}".format(e))
    # upload: invia 8 MB
    if not barra.iscanceled():
        barra.update(65, "Misuro l'upload...")
        try:
            dati = b"0" * 8000000
            t0 = time.time()
            urllib.request.urlopen(urllib.request.Request(
                "https://speed.cloudflare.com/__up", data=dati, headers=cf, method="POST"), timeout=30).read()
            upload = len(dati) * 8 / max(time.time() - t0, 0.001) / 1e6
        except Exception as e:
            errori.append("upload: {}".format(e))
    barra.close()
    for e in errori:
        xbmc.log("[nanziowtv] speedtest " + e, xbmc.LOGERROR)
    righe = []
    righe.append("Latenza: {:.0f} ms".format(ping) if ping is not None else "Latenza: non disponibile")
    righe.append("Download: {:.1f} Mbps".format(download) if download is not None else "Download: non disponibile")
    righe.append("Upload: {:.1f} Mbps".format(upload) if upload is not None else "Upload: non disponibile")
    if errori and (download is None or upload is None):
        righe.append("Dettaglio: " + errori[-1][:70])
    risultato("SPEED TEST", "\n".join(righe))


import threading
FERMATI = threading.Event()


# --- ACCESSO CON USERNAME E PASSWORD -------------------------------------
# L'elenco degli utenti autorizzati e' nel file utenti.txt del repository GitHub.
# Per togliere l'accesso a una persona basta cancellare la sua riga da quel file.
URL_UTENTI = "https://raw.githubusercontent.com/NANZIOW/NANZIOWTV/main/utenti.txt"
SALE = "NZW-8f3a1c7e"
MINUTI_CONTROLLO = 10      # ogni quanto riverifica online che l'utente sia ancora abilitato
ORE_SENZA_RETE = 24        # per quanto tempo funziona se internet o GitHub non rispondono


def calcola_hash(utente, password):
    import hashlib
    testo = "{}:{}:{}".format(SALE, utente.strip().lower(), password)
    return hashlib.sha256(testo.encode("utf-8")).hexdigest()


def file_stato():
    import os
    import xbmcvfs
    cartella = xbmcvfs.translatePath(ADDON.getAddonInfo("profile"))
    if not os.path.isdir(cartella):
        os.makedirs(cartella)
    return os.path.join(cartella, "accesso.json")


def leggi_stato():
    try:
        with open(file_stato(), "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def scrivi_stato(stato):
    try:
        with open(file_stato(), "w", encoding="utf-8") as f:
            json.dump(stato, f)
    except Exception:
        xbmc.log("[nanziowtv] stato:\n" + traceback.format_exc(), xbmc.LOGERROR)


def scarica_utenti():
    # restituisce {utente: hash}, oppure None se non riesce a scaricare l'elenco
    import time
    import urllib.request
    try:
        req = urllib.request.Request("{}?t={}".format(URL_UTENTI, int(time.time())),
                                     headers={"User-Agent": "Mozilla/5.0"})
        testo = urllib.request.urlopen(req, timeout=10).read().decode("utf-8")
    except Exception:
        xbmc.log("[nanziowtv] utenti:\n" + traceback.format_exc(), xbmc.LOGERROR)
        return None
    utenti = {}
    for riga in testo.splitlines():
        riga = riga.strip()
        if not riga or riga.startswith("#") or ":" not in riga:
            continue
        nome, codice = riga.split(":", 1)
        utenti[nome.strip().lower()] = codice.strip().lower()
    return utenti


def messaggio(testo):
    FERMATI.set()  # ferma il chiudi-finestre, cosi' il messaggio resta a schermo
    xbmcgui.Dialog().ok(TITOLO, testo)


def login():
    import time
    for _ in range(3):
        utente = xbmcgui.Dialog().input("Username", type=xbmcgui.INPUT_ALPHANUM).strip().lower()
        if not utente:
            return False
        password = xbmcgui.Dialog().input("Password", type=xbmcgui.INPUT_ALPHANUM,
                                          option=xbmcgui.ALPHANUM_HIDE_INPUT)
        if not password:
            return False
        utenti = scarica_utenti()
        if utenti is None:
            messaggio("Impossibile controllare l'accesso. Verifica la connessione a internet e riprova.")
            return False
        codice = calcola_hash(utente, password)
        if utenti.get(utente) == codice:
            scrivi_stato({"utente": utente, "codice": codice, "ultimo_ok": time.time()})
            return True
        messaggio("Username o password non corretti.")
    return False


def accesso_ok():
    import time
    stato = leggi_stato()
    if not stato.get("utente") or not stato.get("codice"):
        return login()
    adesso = time.time()
    ultimo = float(stato.get("ultimo_ok", 0))
    if adesso - ultimo < MINUTI_CONTROLLO * 60:
        return True
    utenti = scarica_utenti()
    if utenti is None:
        if adesso - ultimo < ORE_SENZA_RETE * 3600:
            return True
        messaggio("Impossibile controllare l'accesso. Collegati a internet e riprova.")
        return False
    if utenti.get(stato["utente"]) == stato["codice"]:
        stato["ultimo_ok"] = adesso
        scrivi_stato(stato)
        return True
    scrivi_stato({})
    messaggio("Accesso non piu' valido. Contatta chi ti ha dato l'addon.")
    return False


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
        if action == "nulla":
            xbmcplugin.endOfDirectory(HANDLE, succeeded=False, cacheToDisc=False)
            return
        if action != "play" and not accesso_ok():
            xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
            return
        if action == "play":
            percorso = params["path"]
            xbmcplugin.setResolvedUrl(HANDLE, True, listitem=xbmcgui.ListItem(path=percorso))
        elif action == "dir":
            mostra(params["path"])
        elif action == "tools":
            menu_tools()
        elif action == "speedtest":
            speedtest()
        elif action == "ip":
            mostra_ip()
        elif action == "dns":
            mostra_dns()
        elif action == "cache":
            pulisci_cache()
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
