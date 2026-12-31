"""Kodi simulato: permette di importare main.py e provarlo fuori da Kodi."""
import importlib.util
import os
import sys
import tempfile
import types

RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADDON_DIR = os.path.join(RADICE, "plugin.video.nanziowtv")


class Registro:
    def __init__(self):
        self.voci = []        # (label, art, url)
        self.cartelle = {}    # label -> e' una cartella?
        self.testi = []       # finestre scorrevoli mostrate
        self.fine = []        # chiamate a endOfDirectory
        self.notifiche = []
        self.dialoghi_ok = []
        self.rpc = {}         # percorso -> elenco di file restituiti da "MandraKodi"
        self.letture = 0
        self.controlli_player = 0
        self.parte_dopo = 3   # il video "parte" al terzo controllo


def carica_main(profilo=None):
    """Importa main.py con Kodi finto. Restituisce (modulo, registro)."""
    profilo = profilo or tempfile.mkdtemp()
    reg = Registro()
    sys.argv = ["plugin://plugin.video.nanziowtv/", "1", ""]

    def modulo(nome, **attr):
        m = types.ModuleType(nome)
        m.__dict__.update(attr)
        sys.modules[nome] = m

    class Addon:
        def getAddonInfo(self, chiave):
            return ADDON_DIR if chiave == "path" else profilo

    class ListItem:
        def __init__(self, label="", **k):
            self.label, self.art = label, {}

        def addContextMenuItems(self, voci, replaceItems=False):
            self.menu_contestuale = list(voci)

        def setArt(self, a):
            self.art = a

        def setInfo(self, *a):
            pass

        def setProperty(self, *a):
            pass

    class Dialog:
        def notification(self, titolo, testo, icona=None, durata=0):
            reg.notifiche.append(testo)

        def ok(self, titolo, testo):
            reg.dialoghi_ok.append(testo)

        def yesno(self, *a):
            return True

        def textviewer(self, *a):
            reg.testi.append(a)

        def input(self, *a, **k):
            return k.get("defaultt", "")

    class Progresso:
        def create(self, *a): pass
        def update(self, *a): pass
        def close(self): pass
        def iscanceled(self): return False

    class Giocatore:
        def isPlaying(self):
            reg.controlli_player += 1
            return reg.controlli_player >= reg.parte_dopo

    def rpc(richiesta):
        import json
        reg.letture += 1
        d = json.loads(richiesta)["params"]["directory"]
        return json.dumps({"result": {"files": reg.rpc.get(d, [])}})

    modulo("xbmc", log=lambda *a: None, LOGERROR=0, LOGDEBUG=0, LOGINFO=0, LOGWARNING=0, executeJSONRPC=rpc,
           getInfoLabel=lambda x: "", getCondVisibility=lambda x: "HasAddon(plugin.video.mandrakodi)" in x,
           executebuiltin=lambda x: None, sleep=lambda x: None, Player=Giocatore)
    modulo("xbmcaddon", Addon=Addon)
    modulo("xbmcgui", ListItem=ListItem, Dialog=Dialog, NOTIFICATION_ERROR=1,
           NOTIFICATION_INFO=0, INPUT_ALPHANUM=0, DialogProgress=Progresso)
    modulo("xbmcplugin",
           addDirectoryItem=lambda h, url, item, cartella: (reg.voci.append((item.label, item.art, url)), reg.cartelle.update({item.label: cartella})),
           endOfDirectory=lambda *a, **k: reg.fine.append(k), setContent=lambda *a: None,
           setPluginFanart=lambda *a: None, setResolvedUrl=lambda *a, **k: None)
    modulo("xbmcvfs", translatePath=lambda p: p)

    spec = importlib.util.spec_from_file_location("main_nanziowtv", os.path.join(ADDON_DIR, "main.py"))
    main = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(main)
    # i test non usano la rete: voci.txt scaricato = vuoto (quello vero resta in scarica_nomi_vera)
    main.scarica_nomi_vera = main.scarica_nomi
    main.scarica_nomi = lambda: ""
    return main, reg
