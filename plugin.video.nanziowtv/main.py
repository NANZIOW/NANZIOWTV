# -*- coding: utf-8 -*-
import json
import os
import re
import sys
import threading
import time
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
TITOLO = "NANZIOW TV"
SORGENTE = "plugin://plugin.video.mandrakodi/"
USER_AGENT = {"User-Agent": "Mozilla/5.0"}

# Ferma il thread che chiude le finestre OK, cosi' i nostri messaggi restano a schermo
FERMATI = threading.Event()

# (nome mostrato, nome della cartella da cercare, percorso dentro cui cercarla)
# Il percorso puo' avere piu' livelli separati da "/", per esempio "ON DEMAND/MOVIE CLUB"
VOCI_FISSE = [
    ("LAST MINUTE", "LAST MINUTE", ""),
    ("LISTA EVENTI 1", "LISTA 1 (Daddy)", "SPORT/LISTE EVENTI"),
    ("CANALI SPORT", "SKY (M3U8)", ""),
    ("CANALI ITA MISTI", "ITA DADDY (Online)", "LIVE"),
]

VOCI_ON_DEMAND = [
    ("CERCA FILM-SERIE", "CERCA FILM-SERIE", "ON DEMAND/MOVIE CLUB"),
    ("SALA 1", "SALA 1", "ON DEMAND/MOVIE CLUB"),
    ("VOD", "VOD IPTV 1", "ON DEMAND/MOVIE CLUB"),
]

# Icone delle voci del menu (nome cercato -> file in resources/media)
ICONE = {
    "LAST MINUTE": "last_minute.png",
    "SKY (M3U8)": "canali_sport_2.png",
    "ITA DADDY (Online)": "canali_misti_2.png",
    "CERCA FILM-SERIE": "cerca_film_serie_2.png",
    "SALA 1": "sala_1_2.png",
    "VOD IPTV 1": "vod_2.png",
    "LISTA 1 (Daddy)": "lista_eventi_1.png",
}

# Icone dei titoli di sezione (testo del titolo -> file in resources/media)
ICONE_SEZIONI = {
    "LIVE": "live.png",
    "ON DEMAND": "on_demand.png",
    "TOOLS": "tools.png",
    "STREAM4ME": "stream4me.PNG",
}

# Icone dei TOOLS (azione -> file in resources/media)
ICONE_TOOLS = {
    "speedtest": "speed_test.png",
    "ip": "mostra_ip.png",
    "dns": "mostra_dns.png",
    "cache": "pulisci_cache.png",
    "wireguard": "wireguard.png",
    "canali": "aggiorna_canali.png",
    "info": "info_diagnosi.png",
    "aggiorna": "aggiorna_nanziow_tv.png",
    "avvisi": "rivedi_avvisi.png",
    "update_code": "tools.png",
    "squadra": "squadra_del_cuore.png",
    "scegli_squadra": "squadra_del_cuore.png",
}

TOOLS_VOCI = [("SPEED TEST", "speedtest"), ("MOSTRA IP", "ip"),
              ("MOSTRA DNS", "dns"), ("STATO WIREGUARD", "wireguard"),
              ("AGGIORNA NANZIOW TV", "aggiorna"), ("AGGIORNA CANALI", "canali"),
              ("UPDATE CODE", "update_code"), ("PULISCI CACHE", "cache"),
              ("RIVEDI AVVISI", "avvisi"), ("SCEGLI SQUADRA DEL CUORE", "scegli_squadra"), ("INFO / DIAGNOSI", "info")]

# Voci che mostrano un avviso quando si aprono (nome cercato -> testo).
# E' una notifica, non una finestra: non blocca e non va chiusa a mano.
AVVISI_VOCE = {
    "LAST MINUTE": "ATTIVARE WIREGUARD PRIMA DI VEDERE DAZN",
    "SKY (M3U8)": "ATTIVARE WIREGUARD PRIMA DI VEDERE DAZN",
}

# Cache dei percorsi trovati: evita di rileggere decine di cartelle a ogni apertura
FILE_PERCORSI = "percorsi.json"
GIORNI_CACHE = 7

# Cache breve degli elenchi mostrati: tornando indietro o riaprendo una voce l'elenco e' immediato
FILE_ELENCHI = "elenchi.json"
FILE_SQUADRA = "squadra.json"
URL_VOCI = "https://raw.githubusercontent.com/NANZIOW/NANZIOWTV/main/voci.txt"
FILE_VOCI = "voci.json"        # ultimo voci.txt scaricato
FILE_WARP = "warp.json"
SECONDI_WARP = 60   # se WireGuard e' acceso, non si ricontrolla per un minuto
SECONDI_ELENCHI = 120
MAX_ELENCHI = 15


# --- UTILITA' --------------------------------------------------------------

def build_url(**params):
    return "{}?{}".format(BASE_URL, urlencode(params))


def avviso(testo, errore=False, durata=5000):
    icona = xbmcgui.NOTIFICATION_ERROR if errore else xbmcgui.NOTIFICATION_INFO
    xbmcgui.Dialog().notification(TITOLO, testo, icona, durata)


def messaggio(testo):
    FERMATI.set()
    xbmcgui.Dialog().ok(TITOLO, testo)


def pulisci(testo):
    senza_tag = re.sub(r"\[/?[A-Za-z]+[^\]]*\]", "", testo or "")
    return re.sub(r"[\W_]+", "", senza_tag).lower()


def file_profilo(nome):
    cartella = xbmcvfs.translatePath(ADDON.getAddonInfo("profile"))
    if not os.path.isdir(cartella):
        os.makedirs(cartella)
    return os.path.join(cartella, nome)


def leggi_json(nome):
    try:
        with open(file_profilo(nome), "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def scrivi_json(nome, dati):
    try:
        with open(file_profilo(nome), "w", encoding="utf-8") as f:
            json.dump(dati, f)
    except Exception:
        xbmc.log("[nanziowtv] scrittura {}:\n{}".format(nome, traceback.format_exc()), xbmc.LOGERROR)


# --- NAVIGAZIONE IN MANDRAKODI ---------------------------------------------

_MEMO = {}  # percorso -> elenco, valido solo durante questa esecuzione


def leggi_directory(percorso, stop_event=None):
    # Non iniziare nuove letture dopo la cancellazione della ricerca.
    if stop_event is not None and stop_event.is_set():
        return None
    # durante una ricerca la stessa cartella veniva riletta piu' volte
    if percorso in _MEMO:
        return _MEMO[percorso]
    richiesta = {
        "jsonrpc": "2.0", "id": 1, "method": "Files.GetDirectory",
        "params": {"directory": percorso, "media": "video",
                   "properties": ["title", "plot", "art", "thumbnail"]},
    }
    risposta = json.loads(xbmc.executeJSONRPC(json.dumps(richiesta)))
    if "error" in risposta:
        xbmc.log("[nanziowtv] errore su {}: {}".format(percorso, risposta["error"]), xbmc.LOGERROR)
        return None
    elementi = risposta.get("result", {}).get("files", []) or []
    _MEMO[percorso] = elementi
    return elementi


def alleggerisci(el):
    # tiene solo i campi che servono, cosi' il file di cache resta piccolo
    thumb = (el.get("art") or {}).get("thumb")
    leggero = {k: el[k] for k in ("label", "title", "file", "filetype", "plot", "thumbnail") if el.get(k)}
    if thumb:
        leggero["art"] = {"thumb": thumb}
    return leggero


def elenco(percorso):
    # elenco della cartella: prima dalla cache breve, altrimenti da MandraKodi
    adesso = time.time()
    cache = leggi_json(FILE_ELENCHI)
    voce = cache.get(percorso)
    if voce and adesso - voce.get("t", 0) < SECONDI_ELENCHI:
        return voce["files"]
    elementi = leggi_directory(percorso)
    if elementi:
        cache = {k: v for k, v in cache.items() if adesso - v.get("t", 0) < SECONDI_ELENCHI}
        cache[percorso] = {"t": adesso, "files": [alleggerisci(el) for el in elementi]}
        if len(cache) > MAX_ELENCHI:
            for k in sorted(cache, key=lambda k: cache[k]["t"])[:len(cache) - MAX_ELENCHI]:
                del cache[k]
        scrivi_json(FILE_ELENCHI, cache)
    return elementi


def leggi_nomi_alternativi(testo):
    # voci.txt: "nome nel codice | nome nuovo 1 ; nome nuovo 2" (le righe con # sono commenti)
    mappa = {}
    for riga in (testo or "").splitlines():
        riga = riga.strip()
        if not riga or riga.startswith("#") or "|" not in riga:
            continue
        chiave, _, resto = riga.partition("|")
        nomi = [n.strip() for n in resto.split(";") if n.strip()]
        if pulisci(chiave) and nomi:
            mappa[pulisci(chiave)] = nomi
    return mappa


def scarica_nomi():
    # voci.txt dalla repo, con una piccola cache come gli avvisi; senza rete si usa l'ultimo noto
    adesso = time.time()
    cache = leggi_json(FILE_VOCI)
    if cache and adesso - cache.get("t", 0) < MINUTI_AVVISO * 60:
        return cache.get("testo", "")
    import urllib.request
    try:
        req = urllib.request.Request("{}?t={}".format(URL_VOCI, int(adesso)), headers=USER_AGENT)
        testo = urllib.request.urlopen(req, timeout=4).read().decode("utf-8")
    except Exception:
        scrivi_json(FILE_VOCI, {"t": adesso - (MINUTI_AVVISO - 1) * 60, "testo": cache.get("testo", "")})
        return cache.get("testo", "")
    scrivi_json(FILE_VOCI, {"t": adesso, "testo": testo})
    return testo


def nomi_possibili(nome):
    # prima i nomi indicati in voci.txt (i piu' nuovi), l'ultimo tentativo e' il nome scritto nel codice
    elenco, visti = [], set()
    for n in leggi_nomi_alternativi(scarica_nomi()).get(pulisci(nome), []) + [nome]:
        if pulisci(n) not in visti:
            visti.add(pulisci(n))
            elenco.append(n)
    return elenco


def trova_cartella_nomi(radice, nome, max_letture=25, stop_event=None):
    for n in nomi_possibili(nome):
        if stop_event is not None and stop_event.is_set():
            return None
        trovata = trova_cartella(radice, n, max_letture, stop_event=stop_event)
        if trovata:
            return trovata
    return None


# Azioni di servizio di MandraKodi (non cartelle): la ricerca non deve mai aprirle.
# Si blocca solo cio' che e' noto come servizio: un elenco di azioni "ammesse" scartava
# anche cartelle valide, se MandraKodi usa un valore diverso da quelli previsti.
AZIONI_DI_SERVIZIO = ("telegram", "setup", "setting", "impostazion", "playercore",
                      "input", "help", "update", "install")


def _cartella_navigabile(percorso):
    """Consente solo URL di navigazione MandraKodi, mai URL di azioni/servizi."""
    if not isinstance(percorso, str):
        return False
    if percorso.startswith("plugin://") and not percorso.startswith(SORGENTE):
        return False
    query = percorso.split("?", 1)[1].split("#", 1)[0] if "?" in percorso else ""
    parametri = {k.lower(): v.lower() for k, v in parse_qsl(query, keep_blank_values=True)}
    azione = parametri.get("action", "")
    return not any(parola in azione for parola in AZIONI_DI_SERVIZIO)


def trova_cartella(radice, nome, max_letture=25, stop_event=None):
    cercato = pulisci(nome)
    coda = [radice]
    viste = set()
    while coda and len(viste) < max_letture:
        if stop_event is not None and stop_event.is_set():
            return None
        percorso = coda.pop(0)
        if percorso in viste or not _cartella_navigabile(percorso):
            continue
        viste.add(percorso)
        elementi = leggi_directory(percorso, stop_event=stop_event) or []
        if stop_event is not None and stop_event.is_set():
            return None
        cartelle = [el for el in elementi
                    if el.get("filetype") == "directory" and el.get("file")
                    and _cartella_navigabile(el.get("file"))]
        scartate = [el.get("label") or el.get("title") for el in elementi
                    if el.get("filetype") == "directory" and el.get("file")
                    and not _cartella_navigabile(el.get("file"))]
        if scartate:
            xbmc.log("[nanziowtv] ricerca: cartelle di servizio saltate: {}".format(scartate[:6]), xbmc.LOGDEBUG)
        for el in cartelle:
            if cercato in pulisci(el.get("label") or el.get("title")):
                return el["file"]
        coda.extend(el["file"] for el in cartelle if not cartella_di_servizio(el))
    return None


# Voci di servizio di MandraKodi: aprirle (anche solo per leggerne l'elenco) fa comparire
# i suoi messaggi e la sua tastiera ("Cerca il gruppo su Telegram", playercorefactory,
# "Inserisci Valore"). La ricerca non ci deve mai entrare. Si aggiunge al controllo
# sull'indirizzo (_cartella_navigabile), che da solo non basta se la voce non usa "action".
CARTELLE_DI_SERVIZIO = ("helpme", "telegram", "impostazioni", "settings", "playercore")


def cartella_di_servizio(el):
    nome = pulisci(el.get("label") or el.get("title") or "")
    return any(parola in nome for parola in CARTELLE_DI_SERVIZIO)


def cerca_voce(nome, dentro="", stop_event=None):
    # prima cerca dentro il percorso indicato, poi in tutto MandraKodi
    if stop_event is not None and stop_event.is_set():
        return None
    if dentro:
        cartella = SORGENTE
        for passo in dentro.split("/"):
            if stop_event is not None and stop_event.is_set():
                return None
            cartella = trova_cartella_nomi(cartella, passo, 40, stop_event=stop_event)
            if not cartella:
                break
        if cartella:
            trovata = trova_cartella_nomi(cartella, nome, 40, stop_event=stop_event)
            if trovata:
                return trovata
    if stop_event is not None and stop_event.is_set():
        return None
    return trova_cartella_nomi(SORGENTE, nome, 90, stop_event=stop_event)


def mostra(percorso, elementi=None):
    if elementi is None:
        elementi = elenco(percorso)
    if elementi is None:
        avviso("Impossibile leggere MandraKodi", True)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        return
    xbmcplugin.setContent(HANDLE, "videos")
    imposta_sfondo()
    sfondo = fanart()
    for el in elementi:
        try:
            nome = el.get("label") or el.get("title") or "?"
            item = xbmcgui.ListItem(label=nome)
            thumb = (el.get("art") or {}).get("thumb") or el.get("thumbnail")
            item.setArt({"thumb": str(thumb), "fanart": sfondo} if thumb else {"fanart": sfondo})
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


def wireguard_acceso(timeout=3):
    # True se WireGuard/WARP e' acceso, False se e' spento, None se non si riesce a controllare.
    # Solo "acceso" viene ricordato: se e' spento si ricontrolla subito, cosi' appena lo accendi
    # l'avviso sparisce.
    adesso = time.time()
    ricordo = leggi_json(FILE_WARP)
    if ricordo.get("acceso") and adesso - ricordo.get("t", 0) < SECONDI_WARP:
        return True
    controllo = controlla_warp(timeout=timeout)
    if controllo is None:
        return None
    if controllo[0]:
        scrivi_json(FILE_WARP, {"t": adesso, "acceso": True})
    return controllo[0]


def mostra_squadra_cuore():
    """Mostra gli eventi della squadra salvata, senza bloccare Kodi se MandraKodi non risponde."""
    squadra = leggi_json(FILE_SQUADRA).get("nome", "").strip()
    if not squadra:
        squadra = scegli_squadra()
    if not squadra:
        avviso("Seleziona prima la tua squadra del cuore.")
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        return

    # Le chiamate JSON-RPC di Kodi sono sincrone: eseguiamo la ricerca in un
    # thread separato e imponiamo un limite, così la schermata non resta in
    # caricamento all'infinito se la sorgente non risponde.
    risultato_ricerca = []
    errore_ricerca = []
    annulla_ricerca = threading.Event()

    def carica_eventi():
        try:
            percorso = cerca_voce(
                "All Soccer Events Italy",
                "SPORT/LISTE EVENTI/LISTA 1 (Daddy)",
                stop_event=annulla_ricerca)
            if not percorso:
                risultato_ricerca.append((None, None))
                return
            risultato_ricerca.append((percorso, elenco(percorso)))
        except Exception as exc:
            errore_ricerca.append(exc)

    thread = threading.Thread(target=carica_eventi, daemon=True)
    thread.start()
    thread.join(20)

    if thread.is_alive():
        # Il timeout deve cancellare anche il lavoro in background, non solo
        # smettere di attenderlo dalla schermata di Kodi.
        annulla_ricerca.set()
        xbmc.log("[nanziowtv] timeout ricerca Squadra del cuore: scansione annullata", xbmc.LOGWARNING)
        avviso("Caricamento eventi non riuscito: riprova tra poco.", True)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        return
    if errore_ricerca:
        xbmc.log("[nanziowtv] ricerca Squadra del cuore:\\n" + repr(errore_ricerca[0]), xbmc.LOGERROR)
        avviso("Impossibile caricare gli eventi. Riprova tra poco.", True)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        return

    cartella, elementi = risultato_ricerca[0]
    if not cartella:
        avviso("'All Soccer Events Italy' non trovata in LISTA EVENTI 1", True)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        return
    if elementi is None:
        avviso("Impossibile leggere All Soccer Events Italy", True)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        return

    chiave = pulisci(squadra)
    filtrati = []
    for elemento in elementi:
        testo = " ".join(str(elemento.get(campo, "")) for campo in ("label", "title", "plot", "file"))
        if chiave and chiave in pulisci(testo):
            filtrati.append(elemento)

    if not filtrati:
        # Notifica temporanea: non aprire una schermata vuota quando oggi non ci sono partite.
        avviso("OGGI LA TUA SQUADRA DEL CUORE NON GIOCA", durata=8000)
        # Chiude correttamente la directory vuota: succeeded=False provoca un errore Kodi.
        xbmcplugin.endOfDirectory(HANDLE, succeeded=True)
        return
    mostra(cartella, filtrati)


def scegli_squadra():
    """Chiede il nome del club e lo salva nel profilo Kodi dell'utente."""
    attuale = leggi_json(FILE_SQUADRA).get("nome", "")
    valore = xbmcgui.Dialog().input(
        "Scegli la tua squadra del cuore",
        defaultt=attuale,
        type=xbmcgui.INPUT_ALPHANUM)
    valore = (valore or "").strip()
    if valore:
        squadra = valore.upper()
        scrivi_json(FILE_SQUADRA, {"nome": squadra})
        avviso("Squadra del cuore impostata: {}".format(squadra))
        return squadra
    return attuale


def mandrakodi_presente():
    try:
        return bool(xbmc.getCondVisibility("System.HasAddon(plugin.video.mandrakodi)"))
    except Exception:
        return True  # se non si riesce a controllare, si prova comunque


def mostra_voce(nome, dentro=""):
    if not mandrakodi_presente():
        avviso("MandraKodi non risulta installato: installalo e riprova.", True)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        return
    # l'avviso compare solo se WireGuard non risulta acceso (o non si riesce a controllare)
    if nome in AVVISI_VOCE and wireguard_acceso() is not True:
        avviso(AVVISI_VOCE[nome], durata=7000)
    ricorda_ultima(nome, dentro)
    chiave = "{}|{}".format(nome, dentro)
    percorsi = leggi_json(FILE_PERCORSI)

    # 1) percorso gia' trovato in precedenza e ancora valido
    voce = percorsi.get(chiave)
    if voce and time.time() - voce.get("t", 0) < GIORNI_CACHE * 86400:
        elementi = elenco(voce["path"])
        if elementi:
            mostra(voce["path"], elementi)
            return
    percorsi.pop(chiave, None)  # scaduto o non piu' valido: si cerca di nuovo

    # 2) ricerca vera e propria, poi si salva il risultato
    trovata = cerca_voce(nome, dentro)
    if not trovata:
        scrivi_json(FILE_PERCORSI, percorsi)
        avviso("'{}' non trovata in MandraKodi".format(nome), True)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        return
    percorsi[chiave] = {"path": trovata, "t": time.time()}
    scrivi_json(FILE_PERCORSI, percorsi)
    mostra(trovata)


# --- MENU ------------------------------------------------------------------

# Stile delle voci come nel menu di MandraKodi: pallino blu e testo bianco
PALLINO = "[COLOR FF1E90FF]\u2022[/COLOR] "


def etichetta_voce(testo):
    return PALLINO + testo


# --- ULTIMA VOCE E PREFERITE ----------------------------------------------

FILE_USO = "uso.json"   # {"ultima": {...}, "preferite": ["SALA 1", ...]}


def voci_conosciute():
    # (etichetta, nome cercato, cartella) di tutte le voci del menu che si possono ricordare
    return list(VOCI_FISSE) + list(VOCI_ON_DEMAND)


def etichetta_di(nome):
    for etichetta, cerca, _ in voci_conosciute():
        if cerca == nome:
            return etichetta
    return nome


def ricorda_ultima(nome, dentro):
    try:
        uso = leggi_json(FILE_USO)
        uso["ultima"] = {"nome": nome, "dentro": dentro, "t": time.time()}
        scrivi_json(FILE_USO, uso)
    except Exception:
        pass   # ricordare l'ultima voce non deve mai impedire di aprirla


def preferite():
    elenco = leggi_json(FILE_USO).get("preferite", [])
    return [n for n in elenco if any(n == c for _, c, _ in voci_conosciute())]


def alterna_preferita(nome):
    # aggiunge la voce ai preferiti NANZIOW TV, o la toglie se c'e' gia'
    uso = leggi_json(FILE_USO)
    elenco = [n for n in uso.get("preferite", []) if n != nome]
    aggiunta = nome not in uso.get("preferite", [])
    if aggiunta:
        elenco.append(nome)
    uso["preferite"] = elenco
    scrivi_json(FILE_USO, uso)
    avviso("{} {} i preferiti".format(etichetta_di(nome), "aggiunta ai" if aggiunta else "tolta dai"))
    xbmc.executebuiltin("Container.Refresh")


def riprendi():
    ultima = leggi_json(FILE_USO).get("ultima")
    if not ultima or not ultima.get("nome"):
        avviso("Non hai ancora aperto nessuna voce.")
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        return
    mostra_voce(ultima["nome"], ultima.get("dentro", ""))


# Pallini verde-bianco-rosso ai lati dei titoli di sezione
TRICOLORE = ("[COLOR FF2ECC40]\u2022[/COLOR] [COLOR FFFFFFFF]\u2022[/COLOR] "
             "[COLOR FFFF2D2D]\u2022[/COLOR]")


def separatore(testo, azione="nulla"):
    item = xbmcgui.ListItem(label="{0}  [B]{1}[/B]  {0}".format(TRICOLORE, testo))
    immagine = icona(ICONE_SEZIONI.get(testo))
    item.setArt({"icon": immagine, "thumb": immagine, "fanart": fanart()} if immagine else {"fanart": fanart()})
    xbmcplugin.addDirectoryItem(HANDLE, build_url(action=azione), item, True)


def fanart():
    # sfondo dietro le liste: il logo di NANZIOW TV attenuato
    return os.path.join(xbmcvfs.translatePath(ADDON.getAddonInfo("path")), "resources", "fanart.jpg")


def imposta_sfondo():
    try:
        xbmcplugin.setPluginFanart(HANDLE, fanart())
    except Exception:
        pass  # su alcune versioni di Kodi non esiste: lo sfondo arriva dai singoli elementi


def icona(nome):
    if not nome:
        return None
    return os.path.join(xbmcvfs.translatePath(ADDON.getAddonInfo("path")), "resources", "media", nome)


def voci_sezione(voci):
    segnate = preferite()   # una sola lettura del file per tutta la sezione
    for etichetta, cerca, dentro in voci:
        url = build_url(action="voce", nome=cerca, dentro=dentro)
        item = xbmcgui.ListItem(label=etichetta_voce(etichetta))
        immagine = icona(ICONE.get(cerca))
        item.setArt({"icon": immagine, "thumb": immagine, "fanart": fanart()} if immagine else {"fanart": fanart()})
        item.addContextMenuItems([(
            "Togli dai preferiti NANZIOW TV" if cerca in segnate else "Aggiungi ai preferiti NANZIOW TV",
            "RunPlugin({})".format(build_url(action="pref", nome=cerca)))])
        xbmcplugin.addDirectoryItem(HANDLE, url, item, True)


def stream4me_installato():
    # Prima usa il controllo nativo di Kodi; il fallback copre le versioni
    # che non espongono correttamente System.HasAddon.
    try:
        if xbmc.getCondVisibility("System.HasAddon(plugin.video.s4me)"):
            return True
    except Exception:
        pass
    try:
        xbmcaddon.Addon("plugin.video.s4me")
        return True
    except Exception:
        return False


def aggiungi_voci_stream4me(voci):
    icone_stream4me = {
        "NOVITÀ": "novità.PNG",
        "RICERCA GLOBALE": "ricercaglobale.PNG",
        "PREFERITI": "preferiti.PNG",
    }
    for etichetta, url in voci:
        item = xbmcgui.ListItem(label=etichetta_voce(etichetta))
        immagine = icona(icone_stream4me.get(etichetta))
        item.setArt({"icon": immagine, "thumb": immagine, "fanart": fanart()} if immagine else {"fanart": fanart()})
        xbmcplugin.addDirectoryItem(HANDLE, url, item, True)


def voci_novita_ricerca():
    aggiungi_voci_stream4me([
        ("NOVITÀ", "plugin://plugin.video.s4me/?channel=news&action=mainlist"),
        # Apre direttamente la Ricerca Globale originale di Stream4Me.
        ("RICERCA GLOBALE", "plugin://plugin.video.s4me/?channel=globalsearch&action=Search&mode=all"),
    ])


def voci_stream4me():
    # I Preferiti restano nella sezione Stream4Me.
    aggiungi_voci_stream4me([
        ("PREFERITI", "plugin://plugin.video.s4me/?channel=favorites&action=mainlist"),
    ])


def menu():
    imposta_sfondo()
    uso = leggi_json(FILE_USO)
    ultima = uso.get("ultima")
    if ultima and ultima.get("nome"):
        item = xbmcgui.ListItem(label="[COLOR FF6FB1FF]\u25B6[/COLOR] RIPRENDI: {}".format(etichetta_di(ultima["nome"])))
        item.setArt({"fanart": fanart()})
        xbmcplugin.addDirectoryItem(HANDLE, build_url(action="riprendi"), item, True)
    segnate = preferite()
    fisse = [v for v in voci_conosciute() if v[1] in segnate]
    if fisse:
        separatore("PREFERITE")
        voci_sezione(sorted(fisse, key=lambda v: segnate.index(v[1])))
    separatore("LIVE")
    voci_sezione(VOCI_FISSE)
    # La cartella personalizzata resta subito sotto CANALI ITA MISTI.
    item = xbmcgui.ListItem(label=etichetta_voce("SQUADRA DEL CUORE"))
    immagine = icona("squadra_del_cuore.png")
    item.setArt({"icon": immagine, "thumb": immagine, "fanart": fanart()} if immagine else {"fanart": fanart()})
    xbmcplugin.addDirectoryItem(HANDLE, build_url(action="squadra"), item, True)
    separatore("ON DEMAND")
    voci_sezione(VOCI_ON_DEMAND)
    # Queste due schede seguono VOD, come richiesto; sono visibili se Stream4Me è installato.
    if stream4me_installato():
        voci_novita_ricerca()
        separatore("STREAM4ME")
        voci_stream4me()
    separatore("TOOLS", azione="tools")  # si apre e mostra tutti gli strumenti
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)


def stato_wireguard_colorato():
    # "ACCESO" in verde o "SPENTO" in rosso accanto alla voce; niente se non si riesce a controllare
    acceso = wireguard_acceso(timeout=2)
    if acceso is None:
        return ""
    if acceso:
        return "  [COLOR FF2ECC40]ACCESO[/COLOR]"
    return "  [COLOR FFFF2D2D]SPENTO[/COLOR]"


SOLO_AMMINISTRATORE = ("update_code",)   # strumenti che solo l'utente ADMIN vede e puo' usare


def e_amministratore():
    return leggi_json(FILE_ACCESSO).get("utente") == ADMIN


def menu_tools():
    imposta_sfondo()
    for etichetta, azione in TOOLS_VOCI:
        if azione in SOLO_AMMINISTRATORE and not e_amministratore():
            continue
        if azione == "wireguard":
            etichetta += stato_wireguard_colorato()
        item = xbmcgui.ListItem(label=etichetta_voce(etichetta))
        immagine = icona(ICONE_TOOLS.get(azione))
        item.setArt({"icon": immagine, "thumb": immagine, "fanart": fanart()} if immagine else {"fanart": fanart()})
        xbmcplugin.addDirectoryItem(HANDLE, build_url(action=azione), item, False)  # azione, non cartella
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)


# --- TOOLS -----------------------------------------------------------------

def risultato(titolo, testo):
    FERMATI.set()
    xbmcgui.Dialog().ok(titolo, testo)


def mostra_ip():
    import urllib.request
    locale = xbmc.getInfoLabel("Network.IPAddress") or "non disponibile"
    righe = []
    try:
        req = urllib.request.Request("https://ipinfo.io/json", headers=USER_AGENT)
        dati = json.loads(urllib.request.urlopen(req, timeout=10).read().decode("utf-8"))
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


def righe_dns():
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
    return righe


def mostra_dns():
    risultato("MOSTRA DNS", "\n".join(righe_dns()))


def controlla_warp(timeout=8):
    # la pagina di controllo di Cloudflare dice se il traffico passa da WARP
    # restituisce (acceso, dati) oppure None se non riesce a controllare
    import urllib.request
    try:
        req = urllib.request.Request("https://www.cloudflare.com/cdn-cgi/trace", headers=USER_AGENT)
        testo = urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8")
        dati = dict(r.split("=", 1) for r in testo.splitlines() if "=" in r)
    except Exception:
        xbmc.log("[nanziowtv] wireguard:\n" + traceback.format_exc(), xbmc.LOGERROR)
        return None
    return dati.get("warp", "off") in ("on", "plus"), dati


def stato_wireguard():
    controllo = controlla_warp()
    if controllo is None:
        risultato("STATO WIREGUARD", "Non riesco a controllare.\nVerifica la connessione a internet.")
        return
    acceso, dati = controllo
    righe = ["WireGuard / WARP: {}".format("ACCESO" if acceso else "SPENTO"),
             "IP pubblico: {}".format(dati.get("ip", "?")),
             "Paese: {}".format(dati.get("loc", "?"))]
    if not acceso:
        righe.append("Attiva WireGuard prima di vedere DAZN.")
    risultato("STATO WIREGUARD", "\n".join(righe))


def ultimo_aggiornamento_canali():
    # i percorsi salvati portano l'ora in cui MandraKodi e' stato controllato l'ultima volta
    orari = [v.get("t", 0) for v in leggi_json(FILE_PERCORSI).values() if isinstance(v, dict)]
    if not orari or max(orari) <= 0:
        return "mai"
    return time.strftime("%d/%m/%Y %H:%M", time.localtime(max(orari)))


ADMIN = "nanziow"            # l'utente che vede il dettaglio tecnico degli errori
FILE_ERRORE = "ultimo_errore.json"


def salva_ultimo_errore(errore):
    try:
        scrivi_json(FILE_ERRORE, {"t": time.time(), "errore": errore[-1500:]})
    except Exception:
        pass


def descrivi_ultimo_errore():
    dati = leggi_json(FILE_ERRORE)
    if not dati.get("errore"):
        return "nessuno"
    righe = [r for r in dati["errore"].strip().splitlines() if r.strip()]
    return "{} - {}".format(time.strftime("%d/%m %H:%M", time.localtime(dati.get("t", 0))),
                            righe[-1][:90] if righe else "?")


def info_diagnosi():
    def si_no(condizione):
        return "si" if xbmc.getCondVisibility(condizione) else "NO"
    t0 = time.time()
    try:
        import urllib.request
        urllib.request.urlopen(urllib.request.Request(URL_AVVISO, headers=USER_AGENT), timeout=6).read(1)
        github = "raggiungibile ({} ms)".format(int((time.time() - t0) * 1000))
    except Exception:
        github = "NON raggiungibile"
    warp = controlla_warp(timeout=5)
    if warp is None:
        wireguard = "non verificabile"
    else:
        wireguard = "ACCESO" if warp[0] else "SPENTO"
    righe = [
        "NANZIOW TV: {}".format(ADDON.getAddonInfo("version")),
        "Kodi: {}".format(xbmc.getInfoLabel("System.BuildVersion") or "?"),
        "Utente: {}".format(leggi_json(FILE_ACCESSO).get("utente") or "-"),
        "MandraKodi installato: {}".format(si_no("System.HasAddon(plugin.video.mandrakodi)")),
        "Stream4Me installato: {}".format(si_no("System.HasAddon(plugin.video.s4me)")),
        "NANZIOW Manager installato: {}".format(si_no("System.HasAddon(service.nanziow.manager)")),
        "GitHub: {}".format(github),
        "WireGuard / WARP: {}".format(wireguard),
        "Data e ora del dispositivo: {}".format(time.strftime("%d/%m/%Y %H:%M")),
        "Ultimo aggiornamento canali: {}".format(ultimo_aggiornamento_canali()),
        "Ultimo errore: {}".format(descrivi_ultimo_errore()),
    ] + righe_dns()
    FERMATI.set()
    # finestra scorrevole: la finestra OK taglia le righe oltre la quarta
    xbmcgui.Dialog().textviewer("INFO / DIAGNOSI", "\n".join(righe))


def cerca_aggiornamenti():
    xbmc.executebuiltin("UpdateAddonRepos")
    avviso("Controllo aggiornamenti avviato. Se c'e' una versione nuova Kodi la installa da solo. "
           "Versione attuale: {}".format(ADDON.getAddonInfo("version")), durata=7000)


def rivedi_avvisi():
    # dimentica gli avvisi gia' visti e riscarica avviso.txt
    for nome in (FILE_VISTI, FILE_AVVISI):
        try:
            os.remove(file_profilo(nome))
        except OSError:
            pass
    utente = leggi_json(FILE_ACCESSO).get("utente", "")
    if not avvisi_validi(scarica_avviso(), utente, time.time()):
        avviso("Nessun avviso attivo in questo momento.")
        return
    mostra_avvisi()


def aggiorna_canali():
    # butta via la memoria dei percorsi e rifa' subito la ricerca in MandraKodi
    voci = VOCI_FISSE + VOCI_ON_DEMAND
    vecchi = leggi_json(FILE_PERCORSI)
    nuovi = dict(vecchi)
    try:
        os.remove(file_profilo(FILE_ELENCHI))
    except OSError:
        pass
    _MEMO.clear()
    barra = xbmcgui.DialogProgress()
    barra.create("AGGIORNA CANALI", "Controllo MandraKodi...")
    mancanti = []
    for n, (etichetta, cerca, dentro) in enumerate(voci):
        barra.update(int(n * 100 / len(voci)), "Controllo {}...".format(etichetta))
        if barra.iscanceled():
            break
        chiave = "{}|{}".format(cerca, dentro)
        trovata = cerca_voce(cerca, dentro)
        if not trovata:
            mancanti.append(etichetta)  # si tiene il percorso vecchio, se c'era
            continue
        nuovi[chiave] = {"path": trovata, "t": time.time()}
    scrivi_json(FILE_PERCORSI, nuovi)
    barra.close()
    if mancanti:
        avviso("FONTE NON RAGGIUNGIBILE", True)
    else:
        avviso("Canali aggiornati")


def update_code():
    # Aggiorna i due moduli dell'add-on MandraKodi, non quelli di Nanziow TV.
    addon_id_mandrakodi = "plugin.video.mandrakodi"
    try:
        percorso_addon = xbmcvfs.translatePath(
            xbmcaddon.Addon(id=addon_id_mandrakodi).getAddonInfo("path"))
    except Exception:
        risultato("UPDATE CODE", "MandraKodi non risulta installato.")
        return

    import urllib.request
    import tempfile

    files = ("launcher.py", "myResolver.py")
    esiti = []
    for nome in files:
        percorso = os.path.join(percorso_addon, nome)
        if not os.path.isfile(percorso):
            esiti.append("{}: file locale non trovato.".format(nome))
            continue
        try:
            with open(percorso, "r", encoding="utf-8") as f:
                contenuto_locale = f.read()
            versione_locale = re.search(
                r"""(?m)^versione=['"]([^'"]+)['"]""",
                contenuto_locale)
            if not versione_locale:
                esiti.append("{}: versione locale non leggibile; file lasciato invariato.".format(nome))
                continue

            url = "https://raw.githubusercontent.com/mandrakodi/mandrakodi.github.io/main/{}".format(nome)
            richiesta = urllib.request.Request(url, headers=USER_AGENT)
            with urllib.request.urlopen(richiesta, timeout=30) as risposta:
                contenuto_remoto = risposta.read().decode("utf-8")
            versione_remota = re.search(
                r"""(?m)^versione=['"]([^'"]+)['"]""",
                contenuto_remoto)
            if not versione_remota:
                esiti.append("{}: versione remota non leggibile; file lasciato invariato.".format(nome))
                continue
            if versione_locale.group(1) == versione_remota.group(1):
                esiti.append("{}: gia' aggiornato ({})".format(nome, versione_locale.group(1)))
                continue

            # Scrittura atomica: in caso di errore il file originale resta intatto.
            fd, temporaneo = tempfile.mkstemp(prefix=nome + ".", suffix=".tmp", dir=percorso_addon)
            try:
                with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                    f.write(contenuto_remoto.replace("\r\n", "\n").replace("\r", "\n"))
                os.replace(temporaneo, percorso)
            except Exception:
                try:
                    os.remove(temporaneo)
                except OSError:
                    pass
                raise
            esiti.append("{}: aggiornato {} → {}".format(
                nome, versione_locale.group(1), versione_remota.group(1)))
        except Exception as errore:
            xbmc.log("[nanziowtv] UPDATE CODE {}: {}".format(nome, traceback.format_exc()), xbmc.LOGERROR)
            esiti.append("{}: errore durante il controllo/aggiornamento ({}).".format(nome, errore))
    risultato("UPDATE CODE", "\\n".join(esiti))


def pulisci_cache():
    if not xbmcgui.Dialog().yesno(
            "PULISCI CACHE",
            "Cancello le miniature salvate e i vecchi pacchetti scaricati.\n"
            "Le immagini si riscaricano da sole. Continuare?"):
        return
    file_tolti = 0
    byte_tolti = 0
    for cartella in ("special://thumbnails/", "special://home/addons/packages/"):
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
    # svuota anche la cache dei percorsi di MandraKodi: verranno cercati di nuovo
    for nome in (FILE_PERCORSI, FILE_ELENCHI, FILE_AVVISI, FILE_VOCI):
        try:
            os.remove(file_profilo(nome))
        except OSError:
            pass
    risultato("PULISCI CACHE", "Fatto.\nFile eliminati: {}\nSpazio liberato: {:.1f} MB\n"
              "Se le immagini non tornano, riavvia Kodi.".format(file_tolti, byte_tolti / 1048576.0))


def speedtest():
    import urllib.request
    FERMATI.set()
    cf = {"User-Agent": "Mozilla/5.0", "Referer": "https://speed.cloudflare.com/",
          "Origin": "https://speed.cloudflare.com"}
    barra = xbmcgui.DialogProgress()
    barra.create("SPEED TEST", "Misuro la latenza...")
    ping = download = upload = None
    errori = []

    # latenza: tempo per ricevere i primi byte di una richiesta minuscola
    try:
        tempi = []
        for _ in range(3):
            t0 = time.time()
            urllib.request.urlopen(urllib.request.Request(
                "https://speed.cloudflare.com/__down?bytes=1", headers=cf), timeout=10).read()
            tempi.append((time.time() - t0) * 1000)
        ping = min(tempi)
    except Exception as e:
        errori.append("ping: {}".format(e))

    # download: legge per al massimo 8 secondi
    barra.update(25, "Misuro il download...")
    try:
        t0 = time.time()
        letti = 0
        risposta = urllib.request.urlopen(urllib.request.Request(
            "https://speed.cloudflare.com/__down?bytes=25000000", headers=cf), timeout=15)
        while time.time() - t0 < 8 and not barra.iscanceled():
            blocco = risposta.read(65536)
            if not blocco:
                break
            letti += len(blocco)
        risposta.close()
        if letti > 0:
            download = letti * 8 / max(time.time() - t0, 0.001) / 1e6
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
    righe = [
        "Latenza: {:.0f} ms".format(ping) if ping is not None else "Latenza: non disponibile",
        "Download: {:.1f} Mbps".format(download) if download is not None else "Download: non disponibile",
        "Upload: {:.1f} Mbps".format(upload) if upload is not None else "Upload: non disponibile",
    ]
    if errori and (download is None or upload is None):
        righe.append("Dettaglio: " + errori[-1][:70])
    risultato("SPEED TEST", "\n".join(righe))


# --- ACCESSO CON USERNAME E PASSWORD ---------------------------------------
# L'elenco degli utenti autorizzati e' nel file utenti.txt del repository GitHub.
# Per togliere l'accesso a una persona basta cancellare la sua riga da quel file.
URL_UTENTI = "https://raw.githubusercontent.com/NANZIOW/NANZIOWTV/main/utenti.txt"
FILE_ACCESSO = "accesso.json"
SALE = "NZW-8f3a1c7e"
MINUTI_CONTROLLO = 10      # ogni quanto riverifica online che l'utente sia ancora abilitato
ORE_SENZA_RETE = 24        # per quanto tempo funziona se internet o GitHub non rispondono


def calcola_hash(utente, password):
    import hashlib
    testo = "{}:{}:{}".format(SALE, utente.strip().lower(), password)
    return hashlib.sha256(testo.encode("utf-8")).hexdigest()


def scarica_utenti():
    # restituisce {utente: hash}, oppure None se non riesce a scaricare l'elenco
    import urllib.request
    try:
        req = urllib.request.Request("{}?t={}".format(URL_UTENTI, int(time.time())), headers=USER_AGENT)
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


def login():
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
            scrivi_json(FILE_ACCESSO, {"utente": utente, "codice": codice, "ultimo_ok": time.time()})
            return True
        messaggio("Username o password non corretti.")
    return False


def accesso_ok():
    stato = leggi_json(FILE_ACCESSO)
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
        scrivi_json(FILE_ACCESSO, stato)
        return True
    scrivi_json(FILE_ACCESSO, {})
    messaggio("Accesso non piu' valido. Contatta chi ti ha dato l'addon.")
    return False


# --- AVVISI DA REMOTO ------------------------------------------------------
# Il file avviso.txt del repository GitHub contiene i messaggi da mostrare.
# Una riga = un messaggio:  id | utenti | da | a | livello | modo | testo
URL_AVVISO = "https://raw.githubusercontent.com/NANZIOW/NANZIOWTV/main/avviso.txt"
FILE_AVVISI = "avvisi.json"          # ultimo avviso.txt scaricato
FILE_VISTI = "avvisi_visti.json"     # messaggi gia' mostrati ("una_volta")
MINUTI_AVVISO = 5                    # ogni quanto riscarica avviso.txt
MAX_AVVISI = 3                       # quanti messaggi al massimo per apertura


def leggi_data(valore, fine=False):
    # "AAAA-MM-GG" oppure "AAAA-MM-GG HH:MM"; vuoto = nessun limite. Non valida -> ValueError
    valore = valore.strip()
    if not valore:
        return None
    for formato, solo_data in (("%Y-%m-%d %H:%M", False), ("%Y-%m-%d", True)):
        try:
            t = time.mktime(time.strptime(valore, formato))
        except ValueError:
            continue
        return t + 86399 if (solo_data and fine) else t
    raise ValueError(valore)


def avvisi_validi(testo, utente, adesso):
    # restituisce i messaggi del file che valgono adesso per questo utente
    risultato_avvisi = []
    for riga in (testo or "").splitlines():
        riga = riga.strip()
        if not riga or riga.startswith("#"):
            continue
        campi = [c.strip() for c in riga.split("|", 6)]
        if len(campi) < 7 or not campi[0] or not campi[6]:
            continue
        ident, utenti, da, a, livello, modo, messaggio_testo = campi
        try:
            inizio = leggi_data(da)
            fine = leggi_data(a, fine=True)
        except ValueError:
            continue  # data scritta male: meglio non mostrare niente
        if inizio is not None and adesso < inizio:
            continue
        if fine is not None and adesso > fine:
            continue
        elenco_utenti = {u.strip().lower() for u in utenti.split(",") if u.strip()}
        if elenco_utenti and "*" not in elenco_utenti and utente.lower() not in elenco_utenti:
            continue
        risultato_avvisi.append({
            "id": ident,
            "urgente": livello.lower() == "urgente",
            "sempre": modo.lower() == "sempre",
            "testo": messaggio_testo.replace("\\n", "\n"),
        })
    return risultato_avvisi


def scarica_avviso():
    adesso = time.time()
    cache = leggi_json(FILE_AVVISI)
    if cache and adesso - cache.get("t", 0) < MINUTI_AVVISO * 60:
        return cache.get("testo", "")
    import urllib.request
    try:
        req = urllib.request.Request("{}?t={}".format(URL_AVVISO, int(adesso)), headers=USER_AGENT)
        testo = urllib.request.urlopen(req, timeout=4).read().decode("utf-8")
    except Exception:
        # niente rete: riprova tra un minuto e intanto usa l'ultimo file noto
        scrivi_json(FILE_AVVISI, {"t": adesso - (MINUTI_AVVISO - 1) * 60, "testo": cache.get("testo", "")})
        return cache.get("testo", "")
    scrivi_json(FILE_AVVISI, {"t": adesso, "testo": testo})
    return testo


def mostra_avvisi():
    try:
        utente = leggi_json(FILE_ACCESSO).get("utente", "")
        avvisi = avvisi_validi(scarica_avviso(), utente, time.time())
        visti = set(leggi_json(FILE_VISTI).get("ids", []))
        nuovi = set(visti)
        mostrati = 0
        for a in avvisi:
            if mostrati >= MAX_AVVISI:
                break
            if not a["sempre"] and a["id"] in visti:
                continue
            if a["urgente"]:
                messaggio(a["testo"])      # finestra: va chiusa con OK
            else:
                avviso(a["testo"], durata=8000)  # notifica che sparisce da sola
            mostrati += 1
            if not a["sempre"]:
                nuovi.add(a["id"])
        if nuovi != visti:
            scrivi_json(FILE_VISTI, {"ids": sorted(nuovi)[-200:]})
    except Exception:
        xbmc.log("[nanziowtv] avvisi:\n" + traceback.format_exc(), xbmc.LOGERROR)


# --- AVVIO -----------------------------------------------------------------

def chiudi_dialoghi(fermati):
    # chiude da solo i messaggi OK di MandraKodi (es. "Cerca il gruppo su Telegram")
    while not fermati.is_set():
        try:
            if xbmc.getCondVisibility("Window.IsActive(okdialog)"):
                xbmc.executebuiltin("Dialog.Close(okdialog,true)")
        except Exception:
            pass
        xbmc.sleep(100)


AZIONI_TOOLS = {
    "speedtest": speedtest,
    "ip": mostra_ip,
    "dns": mostra_dns,
    "cache": pulisci_cache,
    "wireguard": stato_wireguard,
    "canali": aggiorna_canali,
    "info": info_diagnosi,
    "aggiorna": cerca_aggiornamenti,
    "avvisi": rivedi_avvisi,
    "update_code": update_code,
    "scegli_squadra": scegli_squadra,
}


def router(paramstring):
    threading.Thread(target=chiudi_dialoghi, args=(FERMATI,), daemon=True).start()
    try:
        esegui(paramstring)
        if dict(parse_qsl(paramstring)).get("action") == "play":
            attendi_avvio_video()
    finally:
        FERMATI.set()


def attendi_avvio_video(secondi=12):
    # Kodi apre il flusso di MandraKodi DOPO che l'azione "play" e' finita: la finestra
    # "Cerca il gruppo su Telegram" compare allora. Il chiudi-messaggi resta attivo
    # finche' il video non parte (o per al massimo qualche secondo).
    giocatore = xbmc.Player()
    for _ in range(int(secondi * 5)):
        try:
            if giocatore.isPlaying():
                xbmc.sleep(1500)  # un ultimo giro, per le finestre che arrivano a video partito
                return
        except Exception:
            pass
        xbmc.sleep(200)


def esegui(paramstring):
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
            xbmcplugin.setResolvedUrl(HANDLE, True, listitem=xbmcgui.ListItem(path=params["path"]))
        elif action == "dir":
            mostra(params["path"])
        elif action == "voce":
            mostra_voce(params["nome"], params.get("dentro", ""))
        elif action == "riprendi":
            riprendi()
        elif action == "pref":
            alterna_preferita(params.get("nome", ""))
            if HANDLE >= 0:
                xbmcplugin.endOfDirectory(HANDLE, succeeded=False, cacheToDisc=False)
        elif action == "squadra":
            mostra_squadra_cuore()
        elif action == "tools":
            menu_tools()
        elif action in AZIONI_TOOLS:
            if action in SOLO_AMMINISTRATORE and not e_amministratore():
                avviso("Funzione riservata all'amministratore.", True)  # anche se l'indirizzo viene richiamato a mano
            else:
                AZIONI_TOOLS[action]()
            # chiude l'azione: Kodi resta sul menu, sulla voce usata
            # (lanciata dalla Home con RunPlugin non c'e' nessun elenco da chiudere)
            if HANDLE >= 0:
                xbmcplugin.endOfDirectory(HANDLE, succeeded=False, cacheToDisc=False)
        else:
            menu()
            mostra_avvisi()  # dopo il menu, cosi' non rallenta l'apertura
    except Exception:
        errore = traceback.format_exc()
        xbmc.log("[nanziowtv] ERRORE:\n" + errore, xbmc.LOGERROR)
        salva_ultimo_errore(errore)
        if leggi_json(FILE_ACCESSO).get("utente") == ADMIN:
            xbmcgui.Dialog().textviewer(TITOLO + " - errore", errore)  # dettaglio solo per l'amministratore
        else:
            avviso("Qualcosa non ha funzionato. Riprova tra poco; se continua, avvisa chi ti ha dato l'addon.", True)
        try:
            xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        except Exception:
            pass


if __name__ == "__main__":
    router(sys.argv[2][1:])
