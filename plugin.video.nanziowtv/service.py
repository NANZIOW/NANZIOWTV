# Guardiano in background: chiude i messaggi OK di MandraKodi anche quando compaiono
# a script gia' finito (ricerche rimaste in sospeso, video avviati da Kodi, ecc.).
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


def main():
    monitor = xbmc.Monitor()
    while not monitor.abortRequested():
        try:
            controlla()
        except Exception:
            pass
        if monitor.waitForAbort(0.25):
            break


if __name__ == "__main__":
    main()
