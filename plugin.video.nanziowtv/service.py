# Guardiano in background: chiude i messaggi OK di MandraKodi anche quando compaiono
# a script gia' finito (ricerche rimaste in sospeso, video avviati da Kodi, ecc.).
import threading
import time

import xbmc

PAROLE = ("mandrakodi", "telegram")


def e_messaggio_mandrakodi(titolo, testo):
    # chiude solo i messaggi di MandraKodi; i nostri (titolo NANZIOW TV) e quelli di Kodi restano
    insieme = "{} {}".format(titolo or "", testo or "").lower()
    if "nanziow" in (titolo or "").lower():
        return False
    return any(p in insieme for p in PAROLE)


def controlla():
    if not xbmc.getCondVisibility("Window.IsActive(okdialog)"):
        return False
    titolo = xbmc.getInfoLabel("Control.GetLabel(1)")
    testo = xbmc.getInfoLabel("Control.GetLabel(2)")
    if not (titolo or testo):
        # non riesco a leggere la finestra (skin diversa): lo scrivo nel log e la lascio stare
        xbmc.log("[nanziowtv] finestra OK non leggibile: non la chiudo", xbmc.LOGDEBUG)
        return False
    if e_messaggio_mandrakodi(titolo, testo):
        xbmc.executebuiltin("Dialog.Close(okdialog,true)")
        xbmc.log("[nanziowtv] servizio: chiuso messaggio '{}' / '{}'".format(titolo, testo), xbmc.LOGINFO)
        return True
    return False


SECONDI_CONTROLLO_WARP = 60
_stato = {"t": 0.0, "attivo": False}


def leggi_warp(testo):
    # dalla pagina di controllo di Cloudflare: "on" se il traffico passa da WARP, altrimenti "off"
    dati = dict(r.split("=", 1) for r in (testo or "").splitlines() if "=" in r)
    return "on" if dati.get("warp", "off") in ("on", "plus") else "off"


def aggiorna_warp():
    # scrive lo stato in una proprieta' della Home: la skin NANZIOW TV lo mostra in alto
    stato = ""
    try:
        import urllib.request
        req = urllib.request.Request("https://www.cloudflare.com/cdn-cgi/trace",
                                     headers={"User-Agent": "Mozilla/5.0"})
        stato = leggi_warp(urllib.request.urlopen(req, timeout=4).read().decode("utf-8"))
    except Exception:
        stato = ""
    try:
        import xbmcgui
        xbmcgui.Window(10000).setProperty("nanziow_wg", stato)
    except Exception:
        pass
    _stato["attivo"] = False


def controlla_warp_se_serve():
    # solo se si usa la skin NANZIOW TV e si e' sulla Home; in un thread per non rallentare il resto
    if _stato["attivo"] or time.time() - _stato["t"] < SECONDI_CONTROLLO_WARP:
        return
    if not xbmc.getCondVisibility("String.IsEqual(System.CurrentSkin,skin.nanziowtv) + Window.IsActive(home)"):
        return
    _stato["t"] = time.time()
    _stato["attivo"] = True
    threading.Thread(target=aggiorna_warp, daemon=True).start()


def main():
    monitor = xbmc.Monitor()
    while not monitor.abortRequested():
        try:
            controlla()
            controlla_warp_se_serve()
        except Exception:
            pass
        if monitor.waitForAbort(0.25):
            break


if __name__ == "__main__":
    main()
