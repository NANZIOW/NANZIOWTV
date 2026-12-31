# Salvaschermo NANZIOW TV: logo su sfondo nero che cambia posizione ogni tanto.
import os
import random

import xbmc
import xbmcaddon
import xbmcgui

SECONDI_TRA_SPOSTAMENTI = 12
LARGHEZZA, ALTEZZA, LOGO = 1920, 1080, 400


def posizione_casuale(rng=random):
    # l'angolo in alto a sinistra del logo, sempre dentro lo schermo
    return rng.randint(0, LARGHEZZA - LOGO), rng.randint(0, ALTEZZA - LOGO)


class Salvaschermo(xbmcgui.WindowXMLDialog):
    class Monitor(xbmc.Monitor):
        def __init__(self, esci):
            super().__init__()
            self._esci = esci

        def onScreensaverDeactivated(self):
            self._esci()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.attivo = True

    def onInit(self):
        self.monitor = self.Monitor(self.chiudi)
        self.logo = self.getControl(100)
        while self.attivo and not self.monitor.abortRequested():
            x, y = posizione_casuale()
            self.logo.setPosition(x, y)
            if self.monitor.waitForAbort(SECONDI_TRA_SPOSTAMENTI):
                break
        self.chiudi()

    def chiudi(self):
        if self.attivo:
            self.attivo = False
            self.close()

    def onAction(self, azione):
        self.chiudi()


if __name__ == "__main__":
    percorso = xbmcaddon.Addon().getAddonInfo("path")
    finestra = Salvaschermo("screensaver-nanziowtv.xml", percorso, "default", "1080i")
    finestra.doModal()
    del finestra
