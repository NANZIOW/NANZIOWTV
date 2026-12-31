import os
import sys
import time
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kodi_stub import ADDON_DIR, RADICE, carica_main  # noqa: E402


def ts(testo):
    return time.mktime(time.strptime(testo, "%Y-%m-%d %H:%M"))


class TestAvvisi(unittest.TestCase):
    TESTO = """# commento
a|*|2026-12-19|2026-12-20|info|una_volta|Primo\\nsecondo
b|mario||2026-12-25 23:59|urgente|una_volta|Per Mario
c|*||2026-12-19|info|sempre|Scaduto
d|*|2027-01-01||info|sempre|Futuro
e|*|data-sbagliata||info|sempre|Data rotta
f|luca,anna||||info|sempre|Per luca o anna
riga rotta
"""

    def setUp(self):
        self.main, self.reg = carica_main()

    def ids(self, utente, quando="2026-12-20 12:00"):
        return [a["id"] for a in self.main.avvisi_validi(self.TESTO, utente, ts(quando))]

    def test_validi_per_utente_e_data(self):
        self.assertEqual(self.ids(""), ["a"])
        self.assertEqual(self.ids("mario"), ["a", "b"])
        self.assertEqual(self.ids("LUCA"), ["a", "f"])

    def test_solo_data_vale_fino_a_fine_giornata(self):
        self.assertEqual(self.ids("", "2026-12-20 23:59"), ["a"])
        self.assertEqual(self.ids("", "2026-12-21 00:01"), [])

    def test_a_capo_nel_testo(self):
        self.assertEqual(self.main.avvisi_validi(self.TESTO, "", ts("2026-12-20 12:00"))[0]["testo"], "Primo\nsecondo")

    def test_una_volta_compare_una_sola_volta(self):
        self.main.scarica_avviso = lambda: "x|*|||info|una_volta|Una volta\ny|*|||urgente|sempre|Sempre\n"
        self.main.mostra_avvisi()
        self.assertEqual(self.reg.notifiche, ["Una volta"])
        self.assertEqual(self.reg.dialoghi_ok, ["Sempre"])
        self.reg.notifiche.clear()
        self.reg.dialoghi_ok.clear()
        self.main.mostra_avvisi()
        self.assertEqual(self.reg.notifiche, [])
        self.assertEqual(self.reg.dialoghi_ok, ["Sempre"])

    def test_avviso_txt_del_repo_si_legge(self):
        with open(os.path.join(RADICE, "avviso.txt"), encoding="utf-8") as f:
            self.main.avvisi_validi(f.read(), "x", time.time())  # non deve dare errori


class TestMenu(unittest.TestCase):
    def setUp(self):
        self.main, self.reg = carica_main()

    def test_menu_si_costruisce(self):
        self.main.menu()
        etichette = [v[0] for v in self.reg.voci]
        self.assertTrue(any("LAST MINUTE" in e for e in etichette))
        self.assertTrue(any("SQUADRA DEL CUORE" in e for e in etichette))
        # i tools non sono nel menu principale: c'e' solo la voce TOOLS, che si apre
        self.assertFalse(any("SPEED TEST" in e for e in etichette))
        voce = next(v for v in self.reg.voci if "TOOLS" in v[0])
        self.assertIn("action=tools", voce[2])
        self.assertTrue(self.reg.cartelle[voce[0]])

    def test_dentro_tools_ci_sono_tutte_le_voci(self):
        self.main.scrivi_json(self.main.FILE_ACCESSO, {"utente": self.main.ADMIN, "codice": "x", "ultimo_ok": time.time()})
        self.main.accesso_ok = lambda: True
        self.main.controlla_warp = lambda timeout=8: None
        self.main.esegui("action=tools")
        etichette = [v[0] for v in self.reg.voci]
        for etichetta, _ in self.main.TOOLS_VOCI:
            self.assertTrue(any(etichetta in e for e in etichette), etichetta)
        for label, art, _ in self.reg.voci:
            self.assertIn("fanart", art, label)
            self.assertTrue(label.startswith(self.main.PALLINO), label)  # stesso pallino blu
        voce = next(v for v in self.reg.voci if "UPDATE CODE" in v[0])
        self.assertEqual(voce[1]["thumb"], self.main.icona(self.main.ICONE_TOOLS["update_code"]))

    def test_ordine_dei_tools(self):
        self.main.scrivi_json(self.main.FILE_ACCESSO, {"utente": self.main.ADMIN, "codice": "x", "ultimo_ok": time.time()})
        self.main.accesso_ok = lambda: True
        self.main.controlla_warp = lambda timeout=8: None
        self.main.esegui("action=tools")
        etichette = [v[0].replace(self.main.PALLINO, "") for v in self.reg.voci]
        self.assertEqual(etichette, [
            "SPEED TEST", "MOSTRA IP", "MOSTRA DNS", "STATO WIREGUARD", "AGGIORNA NANZIOW TV",
            "AGGIORNA CANALI", "UPDATE CODE", "PULISCI CACHE", "RIVEDI AVVISI", "SCEGLI SQUADRA DEL CUORE", "INFO / DIAGNOSI"])

    def test_tools_sono_azioni_e_non_cartelle(self):
        self.main.scrivi_json(self.main.FILE_ACCESSO, {"utente": self.main.ADMIN, "codice": "x", "ultimo_ok": time.time()})
        self.main.menu_tools()
        for etichetta, _ in self.main.TOOLS_VOCI:
            chiave = [l for l in self.reg.cartelle if etichetta in l]
            self.assertTrue(chiave, etichetta)
            self.assertFalse(self.reg.cartelle[chiave[0]], etichetta)

    def test_tool_chiude_l_azione(self):
        self.main.accesso_ok = lambda: True
        self.main.AZIONI_TOOLS["ip"] = lambda: None
        self.reg.fine.clear()
        self.main.esegui("action=ip")
        self.assertEqual(self.reg.fine, [{"succeeded": False, "cacheToDisc": False}])

    def test_ogni_tool_ha_la_sua_funzione(self):
        for _, azione in self.main.TOOLS_VOCI:
            self.assertIn(azione, self.main.AZIONI_TOOLS, azione)
            self.assertIn(azione, self.main.ICONE_TOOLS, azione)

    def test_i_tools_non_ricostruiscono_il_menu(self):
        self.main.risultato("T", "x")
        self.assertEqual(self.reg.voci, [])

    def test_ogni_voce_ha_lo_sfondo(self):
        self.main.menu()
        for label, art, _ in self.reg.voci:
            self.assertIn("fanart", art, label)

    def test_icone_indicate_nel_codice_esistono(self):
        cartella = os.path.join(ADDON_DIR, "resources", "media")
        for tabella in (self.main.ICONE, self.main.ICONE_SEZIONI, self.main.ICONE_TOOLS):
            for nome in tabella.values():
                self.assertTrue(os.path.isfile(os.path.join(cartella, nome)), nome)

    def test_fanart_esiste(self):
        self.assertTrue(os.path.isfile(self.main.fanart()))


class TestPerGliAmici(unittest.TestCase):
    def setUp(self):
        self.main, self.reg = carica_main()

        def rompi(*_):
            raise RuntimeError("guasto di prova")
        self.main.menu = rompi   # il gestore degli errori e' dentro esegui()

    def test_errore_per_un_amico_e_comprensibile_senza_dettagli_tecnici(self):
        self.main.scrivi_json(self.main.FILE_ACCESSO, {"utente": "mario", "codice": "x", "ultimo_ok": time.time()})
        self.main.router("")
        self.assertEqual(self.reg.testi, [])                      # niente traceback a schermo
        self.assertTrue(any("Qualcosa non ha funzionato" in n for n in self.reg.notifiche))
        self.assertIn("guasto di prova", self.main.descrivi_ultimo_errore())  # ma resta in diagnosi

    def test_l_amministratore_vede_il_dettaglio(self):
        self.main.scrivi_json(self.main.FILE_ACCESSO, {"utente": self.main.ADMIN, "codice": "x", "ultimo_ok": time.time()})
        self.main.router("")
        self.assertEqual(len(self.reg.testi), 1)

    def test_senza_errori_la_diagnosi_dice_nessuno(self):
        self.assertEqual(self.main.descrivi_ultimo_errore(), "nessuno")

    def test_mandrakodi_assente_da_un_messaggio_chiaro(self):
        self.main.xbmc.getCondVisibility = lambda x: False
        self.main.mostra_voce("LAST MINUTE", "")
        self.assertTrue(any("MandraKodi non risulta installato" in n for n in self.reg.notifiche))


class TestUltimaEPreferite(unittest.TestCase):
    def setUp(self):
        self.main, self.reg = carica_main()
        self.main.scrivi_json(self.main.FILE_ACCESSO, {"utente": "mario", "codice": "x", "ultimo_ok": time.time()})

    def test_nessuna_ultima_voce_da_un_avviso(self):
        self.main.riprendi()
        self.assertTrue(any("nessuna voce" in n for n in self.reg.notifiche))

    def test_ricorda_l_ultima_voce(self):
        self.main.ricorda_ultima("SALA 1", "ON DEMAND/MOVIE CLUB")
        ultima = self.main.leggi_json(self.main.FILE_USO)["ultima"]
        self.assertEqual((ultima["nome"], ultima["dentro"]), ("SALA 1", "ON DEMAND/MOVIE CLUB"))

    def test_riprendi_riapre_l_ultima(self):
        aperte = []
        self.main.mostra_voce = lambda n, d="": aperte.append((n, d))
        self.main.ricorda_ultima("LAST MINUTE", "")
        self.main.riprendi()
        self.assertEqual(aperte, [("LAST MINUTE", "")])

    def test_preferite_si_aggiungono_e_si_tolgono(self):
        self.main.alterna_preferita("SALA 1")
        self.main.alterna_preferita("VOD IPTV 1")
        self.assertEqual(self.main.preferite(), ["SALA 1", "VOD IPTV 1"])
        self.main.alterna_preferita("SALA 1")
        self.assertEqual(self.main.preferite(), ["VOD IPTV 1"])

    def test_preferite_sconosciute_sono_ignorate(self):
        self.main.scrivi_json(self.main.FILE_USO, {"preferite": ["NON ESISTE", "SALA 1"]})
        self.assertEqual(self.main.preferite(), ["SALA 1"])

    def test_azione_pref_dal_menu_contestuale_non_rompe_con_handle_negativo(self):
        self.main.HANDLE = -1
        self.main.router("action=pref&nome=SALA+1")
        self.assertEqual(self.main.preferite(), ["SALA 1"])


class TestSoloAmministratore(unittest.TestCase):
    def setUp(self):
        self.main, self.reg = carica_main()
        self.chiamato = []
        self.main.AZIONI_TOOLS["update_code"] = lambda: self.chiamato.append(1)

    def entra(self, utente):
        self.main.scrivi_json(self.main.FILE_ACCESSO, {"utente": utente, "codice": "x", "ultimo_ok": time.time()})

    def etichette_tools(self):
        self.main.menu_tools()
        return " ".join(v[0] for v in self.reg.voci)

    def test_l_amico_non_vede_update_code(self):
        self.entra("mario")
        self.assertNotIn("UPDATE CODE", self.etichette_tools())

    def test_l_amministratore_lo_vede(self):
        self.entra(self.main.ADMIN)
        self.assertIn("UPDATE CODE", self.etichette_tools())

    def test_l_amico_non_puo_lanciarlo_nemmeno_a_mano(self):
        self.entra("mario")
        self.main.router("action=update_code")
        self.assertEqual(self.chiamato, [])
        self.assertTrue(any("riservata" in n for n in self.reg.notifiche))

    def test_l_amministratore_puo_lanciarlo(self):
        self.entra(self.main.ADMIN)
        self.main.router("action=update_code")
        self.assertEqual(self.chiamato, [1])


class TestPlay(unittest.TestCase):
    def setUp(self):
        self.main, self.reg = carica_main()

    def test_dopo_play_il_chiudi_messaggi_resta_attivo_fino_all_avvio(self):
        self.main.FERMATI.clear()
        self.main.router("action=play&path=plugin%3A%2F%2Fplugin.video.mandrakodi%2F%3Fx")
        self.assertEqual(self.reg.controlli_player, 3)   # ha aspettato che il video partisse
        self.assertTrue(self.main.FERMATI.is_set())      # e poi si e' fermato

    def test_senza_avvio_smette_comunque(self):
        self.reg.parte_dopo = 10 ** 9                    # il video non parte mai
        self.main.router("action=play&path=x")
        self.assertEqual(self.reg.controlli_player, 60)  # al massimo 12 secondi
        self.assertTrue(self.main.FERMATI.is_set())

    def test_le_altre_azioni_non_aspettano(self):
        self.main.router("action=nulla")
        self.assertEqual(self.reg.controlli_player, 0)


class TestRicercaSicura(unittest.TestCase):
    def setUp(self):
        self.main, self.reg = carica_main()

    def test_la_ricerca_non_entra_nelle_voci_di_servizio(self):
        letti = []
        albero = {
            "radice": [{"filetype": "directory", "file": "help", "label": "[COLOR red]HELP ME[/COLOR]"},
                       {"filetype": "directory", "file": "tg", "label": "Telegram"},
                       {"filetype": "directory", "file": "sport", "label": "SPORT"}],
            "sport": [{"filetype": "directory", "file": "dazn", "label": "DAZN"}],
            "help": [{"filetype": "directory", "file": "pc", "label": "playercorefactory"}],
        }
        def finto(percorso, stop_event=None):
            letti.append(percorso)
            return albero.get(percorso, [])
        self.main.leggi_directory = finto
        self.assertEqual(self.main.trova_cartella("radice", "DAZN", 50), "dazn")
        for vietata in ("help", "tg", "pc"):
            self.assertNotIn(vietata, letti)

    def test_riconosce_le_voci_di_servizio(self):
        for nome in ("HELP ME", "[B]Help Me[/B]", "Telegram", "Impostazioni", "playercorefactory"):
            self.assertTrue(self.main.cartella_di_servizio({"label": nome}), nome)
        for nome in ("SPORT", "LISTA EVENTI 1", "CANALI ITA"):
            self.assertFalse(self.main.cartella_di_servizio({"label": nome}), nome)


class TestServizio(unittest.TestCase):
    def setUp(self):
        import importlib.util
        carica_main()  # installa i moduli xbmc finti
        spec = importlib.util.spec_from_file_location("servizio_nanziowtv", os.path.join(ADDON_DIR, "service.py"))
        self.s = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.s)

    def test_chiude_il_messaggio_di_mandrakodi(self):
        self.assertTrue(self.s.e_messaggio_mandrakodi("MandraKodi", "Cerca il gruppo su Telegram"))

    def test_non_chiude_i_nostri_messaggi(self):
        self.assertFalse(self.s.e_messaggio_mandrakodi("NANZIOW TV", "Telegram: fatto"))
        self.assertFalse(self.s.e_messaggio_mandrakodi("NANZIOW TV", "Ultimo aggiornamento"))

    def test_non_chiude_altri_messaggi_di_kodi(self):
        self.assertFalse(self.s.e_messaggio_mandrakodi("Kodi", "Impossibile riprodurre"))

    def test_senza_finestra_non_fa_nulla(self):
        self.assertFalse(self.s.controlla())  # nello stub nessuna finestra e' attiva

    def test_leggi_warp(self):
        self.assertEqual(self.s.leggi_warp("ip=1.2.3.4\nwarp=on\nloc=IT"), "on")
        self.assertEqual(self.s.leggi_warp("warp=plus"), "on")
        self.assertEqual(self.s.leggi_warp("ip=1.2.3.4\nwarp=off"), "off")
        self.assertEqual(self.s.leggi_warp(""), "off")

    def _rpc(self, attuale, scritture):
        import json

        def rpc(testo):
            q = json.loads(testo)
            if q["method"] == "Settings.GetSettingValue":
                return json.dumps({"result": {"value": attuale}})
            scritture.append(q["params"]["value"])
            return "{}"
        return rpc

    def test_salvaschermo_predefinito_si_imposta_una_volta(self):
        scritture, fatto = [], []
        r = self.s.imposta_salvaschermo_predefinito(
            self._rpc("screensaver.xbmc.builtin.dim", scritture), lambda c: True,
            lambda: bool(fatto), lambda: fatto.append(1))
        self.assertTrue(r)
        self.assertEqual(scritture, ["screensaver.nanziowtv"])
        r = self.s.imposta_salvaschermo_predefinito(
            self._rpc("screensaver.xbmc.builtin.dim", scritture), lambda c: True,
            lambda: bool(fatto), lambda: fatto.append(1))
        self.assertFalse(r)                 # la seconda volta non fa niente
        self.assertEqual(len(scritture), 1)

    def test_salvaschermo_scelto_dall_utente_non_si_tocca(self):
        scritture, fatto = [], []
        r = self.s.imposta_salvaschermo_predefinito(
            self._rpc("screensaver.altro", scritture), lambda c: True,
            lambda: bool(fatto), lambda: fatto.append(1))
        self.assertFalse(r)
        self.assertEqual(scritture, [])
        self.assertTrue(fatto)              # e non ci riprova piu'

    def test_salvaschermo_senza_skin_o_non_installato_riprova_dopo(self):
        scritture, fatto = [], []
        r = self.s.imposta_salvaschermo_predefinito(
            self._rpc("", scritture), lambda c: False, lambda: bool(fatto), lambda: fatto.append(1))
        self.assertFalse(r)
        self.assertFalse(fatto)             # non segnato: si riprova

    def test_controllo_warp_non_parte_senza_la_skin(self):
        self.s._stato.update(t=0.0, attivo=False)
        self.s.controlla_warp_se_serve()   # nello stub la skin non e' attiva
        self.assertFalse(self.s._stato["attivo"])


class TestStruttura(unittest.TestCase):
    def test_il_servizio_dichiarato_esiste(self):
        radice = ET.parse(os.path.join(ADDON_DIR, "addon.xml")).getroot()
        for ext in radice.findall("extension"):
            if ext.get("point") == "xbmc.service":
                self.assertTrue(os.path.exists(os.path.join(ADDON_DIR, ext.get("library"))))

    def test_ogni_cartella_addon_ha_addon_xml(self):
        # evita cartelle copiate o con il nome sbagliato (es. plugin.video.nanziow.tv)
        for nome in os.listdir(RADICE):
            if nome.startswith(("plugin.", "service.", "repository.", "skin.", "screensaver.")) and os.path.isdir(os.path.join(RADICE, nome)):
                self.assertTrue(os.path.isfile(os.path.join(RADICE, nome, "addon.xml")), nome)


class TestInfo(unittest.TestCase):
    def test_info_mostra_tutte_le_righe_in_finestra_scorrevole(self):
        main, reg = carica_main()
        main.accesso_ok = lambda: True
        main.esegui("action=info")
        self.assertEqual(len(reg.testi), 1)
        testo = reg.testi[0][1]
        for parola in ("NANZIOW TV", "Kodi", "Utente", "MandraKodi", "Stream4Me", "Manager", "GitHub", "WireGuard", "DNS", "Data e ora", "Ultimo aggiornamento canali"):
            self.assertIn(parola, testo)


class TestUltimoAggiornamento(unittest.TestCase):
    def test_mai_poi_data_dopo_aggiorna_canali(self):
        main, reg = carica_main()
        main.accesso_ok = lambda: True
        self.assertEqual(main.ultimo_aggiornamento_canali(), "mai")
        reg.rpc[main.SORGENTE] = [{"filetype": "directory", "file": "p://lm", "label": "LAST MINUTE"}]
        main.esegui("action=canali")
        self.assertEqual(main.ultimo_aggiornamento_canali(), time.strftime("%d/%m/%Y %H:%M"))


class TestAvvisoWireguard(unittest.TestCase):
    def setUp(self):
        self.main, self.reg = carica_main()
        self.avvisi, self.controlli = [], []
        # si contano solo gli avvisi su WireGuard (gli altri, come "non trovata", non c'entrano)
        self.main.avviso = lambda testo, *a, **k: self.avvisi.append(testo) if "WIREGUARD" in testo else None

    def imposta(self, risultato):
        def finto(timeout=8):
            self.controlli.append(timeout)
            return risultato
        self.main.controlla_warp = finto

    def test_acceso_niente_avviso(self):
        self.imposta((True, {}))
        self.main.mostra_voce("LAST MINUTE")
        self.assertEqual(self.avvisi, [])

    def test_spento_avviso(self):
        self.imposta((False, {}))
        self.main.mostra_voce("LAST MINUTE")
        self.assertEqual(len(self.avvisi), 1)
        self.assertIn("WIREGUARD", self.avvisi[0])

    def test_controllo_impossibile_avviso_per_sicurezza(self):
        self.imposta(None)
        self.main.mostra_voce("SKY (M3U8)")
        self.assertEqual(len(self.avvisi), 1)

    def test_acceso_viene_ricordato_un_minuto_spento_no(self):
        self.imposta((True, {}))
        self.main.mostra_voce("LAST MINUTE")
        self.main.mostra_voce("SKY (M3U8)")
        self.assertEqual(len(self.controlli), 1, "da acceso, il secondo controllo e' dalla memoria")
        self.imposta((False, {}))
        self.main.leggi_json("warp.json")  # esiste
        os.remove(self.main.file_profilo("warp.json"))
        self.controlli.clear()
        self.main.mostra_voce("LAST MINUTE")
        self.main.mostra_voce("LAST MINUTE")
        self.assertEqual(len(self.controlli), 2, "da spento si ricontrolla sempre")

    def test_le_altre_voci_non_controllano_niente(self):
        self.imposta((False, {}))
        self.main.mostra_voce("SALA 1")
        self.assertEqual((self.avvisi, self.controlli), ([], []))


class TestStatoWireguardInTools(unittest.TestCase):
    def etichetta_wireguard(self, risultato):
        main, reg = carica_main()
        main.accesso_ok = lambda: True
        main.controlla_warp = lambda timeout=8: risultato
        main.menu_tools()
        return next(v[0] for v in reg.voci if "STATO WIREGUARD" in v[0])

    def test_acceso_verde(self):
        e = self.etichetta_wireguard((True, {}))
        self.assertIn("ACCESO", e)
        self.assertIn("FF2ECC40", e)

    def test_spento_rosso(self):
        e = self.etichetta_wireguard((False, {}))
        self.assertIn("SPENTO", e)
        self.assertIn("FFFF2D2D", e)

    def test_controllo_impossibile_nessuna_scritta(self):
        e = self.etichetta_wireguard(None)
        self.assertNotIn("ACCESO", e)
        self.assertNotIn("SPENTO", e)

    def test_ogni_icona_dei_tools_e_diversa_e_esiste(self):
        main, reg = carica_main()
        usate = [main.ICONE_TOOLS[a] for _, a in main.TOOLS_VOCI
                 if a not in ("update_code", "squadra", "scegli_squadra")]
        self.assertEqual(len(usate), len(set(usate)), "le altre icone dei tools restano distinte")
        self.assertEqual(main.ICONE_TOOLS["squadra"], main.ICONE_TOOLS["scegli_squadra"])
        self.assertEqual(main.ICONE_TOOLS["squadra"], "squadra_del_cuore.png")


class TestRicercaSicuraMandraKodi(unittest.TestCase):
    def setUp(self):
        self.main, self.reg = carica_main()

    def test_non_apre_voci_di_servizio(self):
        self.assertTrue(self.main._cartella_navigabile("plugin://plugin.video.mandrakodi/?action=dir&path=x"))
        self.assertFalse(self.main._cartella_navigabile("plugin://plugin.video.mandrakodi/?action=telegram"))
        self.assertFalse(self.main._cartella_navigabile("plugin://plugin.video.mandrakodi/?action=setup"))
        self.assertFalse(self.main._cartella_navigabile("plugin://plugin.video.mandrakodi/?action=inputValue"))

    def test_non_scarta_cartelle_con_azioni_non_previste(self):
        for azione in ("getFolder", "openMenu", "sections", "liste", "x"):
            self.assertTrue(self.main._cartella_navigabile(
                "plugin://plugin.video.mandrakodi/?action={}&id=1".format(azione)), azione)
        self.assertTrue(self.main._cartella_navigabile("plugin://plugin.video.mandrakodi/?mode=5&url=abc"))
        self.assertTrue(self.main._cartella_navigabile("plugin://plugin.video.mandrakodi/"))

    def test_ricerca_annullata_non_legge_altre_cartelle(self):
        stop = self.main.threading.Event()
        stop.set()
        self.reg.rpc[self.main.SORGENTE] = [
            {"filetype": "directory", "file": "p://cartella", "label": "Cartella"}]
        self.assertIsNone(self.main.trova_cartella(self.main.SORGENTE, "voce", stop_event=stop))
        self.assertEqual(self.reg.letture, 0)


class TestNomiAlternativi(unittest.TestCase):
    def setUp(self):
        self.main, self.reg = carica_main()
        self.reg.rpc[self.main.SORGENTE] = [
            {"filetype": "directory", "file": "p://nuovo", "label": "SKY HD"},
            {"filetype": "directory", "file": "p://altro", "label": "ALTRO"}]

    def test_lettura_del_file(self):
        mappa = self.main.leggi_nomi_alternativi(
            "# commento\n\n  Sky (M3U8) | SKY HD ; CANALI SKY \nriga senza barra\nVUOTA |  ; \n")
        self.assertEqual(mappa, {self.main.pulisci("SKY (M3U8)"): ["SKY HD", "CANALI SKY"]})

    def test_senza_voci_txt_si_usa_il_nome_del_codice(self):
        self.assertEqual(self.main.nomi_possibili("SKY (M3U8)"), ["SKY (M3U8)"])
        self.assertIsNone(self.main.cerca_voce("SKY (M3U8)"))   # il nome vecchio non c'e' piu'

    def test_nome_nuovo_da_voci_txt_fa_ritrovare_la_cartella(self):
        self.main.scarica_nomi = lambda: "SKY (M3U8) | SKY HD ; CANALI SKY"
        self.assertEqual(self.main.nomi_possibili("SKY (M3U8)"), ["SKY HD", "CANALI SKY", "SKY (M3U8)"])
        self.assertEqual(self.main.cerca_voce("SKY (M3U8)"), "p://nuovo")

    def test_pulisci_cache_dimentica_anche_voci_txt(self):
        self.main.scrivi_json(self.main.FILE_VOCI, {"t": 1, "testo": "x | y"})
        self.main.xbmcgui.Dialog.yesno = lambda s, *a, **k: True
        self.main.pulisci_cache()
        self.assertEqual(self.main.leggi_json(self.main.FILE_VOCI), {})

    def test_nome_del_codice_resta_come_ultimo_tentativo(self):
        self.main.scarica_nomi = lambda: "ALTRO | NON ESISTE"
        self.assertEqual(self.main.cerca_voce("ALTRO"), "p://altro")

    def test_download_con_cache_e_senza_rete(self):
        import urllib.request
        chiamate = []

        class Risposta:
            def read(self):
                return "A | B".encode()
        originale = urllib.request.urlopen
        urllib.request.urlopen = lambda req, timeout=0: (chiamate.append(req.full_url), Risposta())[1]
        try:
            self.assertEqual(self.main.scarica_nomi_vera(), "A | B")
            self.assertEqual(self.main.scarica_nomi_vera(), "A | B")
            self.assertEqual(len(chiamate), 1, "la seconda volta usa la cache")
            def guasto(req, timeout=0):
                raise OSError("niente rete")
            urllib.request.urlopen = guasto
            self.main.scrivi_json(self.main.FILE_VOCI, {"t": 0, "testo": "A | B"})   # cache scaduta
            self.assertEqual(self.main.scarica_nomi_vera(), "A | B", "senza rete si usa l'ultimo noto")
        finally:
            urllib.request.urlopen = originale


class TestVelocitaMenu(unittest.TestCase):
    def test_lista_eventi_1_ha_la_sua_icona(self):
        main, reg = carica_main()
        main.menu()
        voce = next(v for v in reg.voci if "LISTA EVENTI 1" in v[0])
        self.assertTrue(voce[1]["thumb"].endswith("lista_eventi_1.png"))

    def test_il_menu_non_legge_mandrakodi(self):
        main, reg = carica_main()
        for _ in range(3):
            main._MEMO.clear()
            main.menu()
        self.assertEqual(reg.letture, 0, "aprire il menu non deve toccare MandraKodi")
        self.assertTrue(any("LISTA EVENTI 1" in v[0] for v in reg.voci))


class TestAggiornaCanali(unittest.TestCase):
    def setUp(self):
        self.main, self.reg = carica_main()
        self.main.accesso_ok = lambda: True
        self.mostrati = []
        self.main.xbmcgui.Dialog.ok = lambda s, t, x: self.mostrati.append(x)
        self.reg.rpc[self.main.SORGENTE] = [
            {"filetype": "directory", "file": "p://lm", "label": "LAST MINUTE"}]

    def test_voci_mancanti_non_aprono_finestre(self):
        self.main.esegui("action=canali")
        self.assertEqual(self.mostrati, [])  # niente finestra: solo la notifica
        self.assertIn("LAST MINUTE|", self.main.leggi_json("percorsi.json"))

    def test_percorso_cambiato_viene_salvato(self):
        self.main.esegui("action=canali")
        self.reg.rpc[self.main.SORGENTE][0]["file"] = "p://nuovo"
        self.main.esegui("action=canali")
        self.assertEqual(self.main.leggi_json("percorsi.json")["LAST MINUTE|"]["path"], "p://nuovo")


class TestCache(unittest.TestCase):
    def test_elenco_dalla_cache_la_seconda_volta(self):
        main, reg = carica_main()
        reg.rpc["plugin://x/"] = [{"filetype": "file", "file": "p://1", "label": "a"}]
        main.elenco("plugin://x/")
        self.assertEqual(reg.letture, 1)
        main._MEMO.clear()
        main.elenco("plugin://x/")
        self.assertEqual(reg.letture, 1)  # arriva dalla cache su disco

    def test_voce_trovata_e_ricordata(self):
        main, reg = carica_main()
        reg.rpc[main.SORGENTE] = [{"filetype": "directory", "file": "plugin://m/a", "label": "LAST MINUTE"}]
        reg.rpc["plugin://m/a"] = [{"filetype": "file", "file": "p://v", "label": "video"}]
        main.mostra_voce("LAST MINUTE", "")
        prime = reg.letture
        main._MEMO.clear()
        main.mostra_voce("LAST MINUTE", "")
        self.assertLessEqual(reg.letture - prime, 1)


class TestPacchetto(unittest.TestCase):
    def test_addon_xml_valido(self):
        radice = ET.parse(os.path.join(ADDON_DIR, "addon.xml")).getroot()
        self.assertEqual(radice.get("id"), "plugin.video.nanziowtv")
        self.assertTrue(radice.get("version"))

    def test_file_referenziati_in_addon_xml_esistono(self):
        radice = ET.parse(os.path.join(ADDON_DIR, "addon.xml")).getroot()
        for tag in ("icon", "fanart"):
            for el in radice.iter(tag):
                self.assertTrue(os.path.isfile(os.path.join(ADDON_DIR, el.text.strip())), el.text)


if __name__ == "__main__":
    unittest.main()


class TestSquadraDelCuore(unittest.TestCase):
    def setUp(self):
        self.main, self.reg = carica_main()

    def test_squadra_usa_il_percorso_reale_di_lista_eventi_1(self):
        chiamate = []
        self.main.cerca_voce = lambda nome, dentro="", **kw: chiamate.append((nome, dentro)) or "p://italy"
        self.main.scrivi_json(self.main.FILE_SQUADRA, {"nome": "NAPOLI"})
        self.main.elenco = lambda p: []
        self.main.mostra_squadra_cuore()
        self.assertEqual(chiamate[0], ("All Soccer Events Italy", "SPORT/LISTE EVENTI/LISTA 1 (Daddy)"))

    def test_squadra_in_menu_subito_dopo_canali_ita_misti(self):
        self.main.menu()
        etichette = [v[0] for v in self.reg.voci]
        misti = next(i for i, e in enumerate(etichette) if "CANALI ITA MISTI" in e)
        cuore = next(i for i, e in enumerate(etichette) if "SQUADRA DEL CUORE" in e)
        self.assertEqual(cuore, misti + 1)

    def test_salva_squadra_scelta(self):
        self.main.xbmcgui.Dialog.input = lambda *a, **k: "Napoli"
        self.assertEqual(self.main.scegli_squadra(), "NAPOLI")
        self.assertEqual(self.main.leggi_json(self.main.FILE_SQUADRA)["nome"], "NAPOLI")

    def test_avvisa_quando_la_squadra_non_gioca(self):
        self.main.scrivi_json(self.main.FILE_SQUADRA, {"nome": "NAPOLI"})
        self.main.cerca_voce = lambda *a, **k: "p://italy"
        self.main.elenco = lambda p: [
            {"filetype": "file", "file": "p://1", "label": "Inter - Milan"}]
        self.main.mostra = lambda p, elementi=None: None
        self.main.mostra_squadra_cuore()
        self.assertIn("OGGI LA TUA SQUADRA DEL CUORE NON GIOCA", self.reg.notifiche)

    def test_filtra_solo_eventi_della_squadra(self):
        self.main.scrivi_json(self.main.FILE_SQUADRA, {"nome": "NAPOLI"})
        self.main.cerca_voce = lambda *a, **k: "p://italy"
        self.main.elenco = lambda p: [
            {"filetype": "file", "file": "p://1", "label": "Napoli - Roma"},
            {"filetype": "file", "file": "p://2", "label": "Inter - Milan"},
            {"filetype": "file", "file": "p://3", "label": "Juventus - Napoli"}]
        mostrati = []
        self.main.mostra = lambda p, elementi=None: mostrati.extend(elementi or [])
        self.main.mostra_squadra_cuore()
        self.assertEqual([e["label"] for e in mostrati], ["Napoli - Roma", "Juventus - Napoli"])


class TestSalvaschermo(unittest.TestCase):
    DIR = os.path.join(RADICE, "screensaver.nanziowtv")

    def test_addon_xml_e_file_presenti(self):
        r = ET.parse(os.path.join(self.DIR, "addon.xml")).getroot()
        self.assertEqual(r.get("id"), "screensaver.nanziowtv")
        punti = [e.get("point") for e in r.findall("extension")]
        self.assertIn("xbmc.ui.screensaver", punti)
        for f in ("screensaver.py", "resources/icon.png", "resources/skins/default/media/logo.png",
                  "resources/skins/default/media/nero.png", "resources/skins/default/1080i/screensaver-nanziowtv.xml"):
            self.assertTrue(os.path.isfile(os.path.join(self.DIR, f)), f)

    def test_la_finestra_ha_il_logo_con_id_100(self):
        r = ET.parse(os.path.join(self.DIR, "resources/skins/default/1080i/screensaver-nanziowtv.xml")).getroot()
        self.assertIn("100", [c.get("id") for c in r.iter("control")])

    def test_il_logo_resta_dentro_lo_schermo(self):
        import ast
        sorgente = open(os.path.join(self.DIR, "screensaver.py"), encoding="utf-8").read()
        ast.parse(sorgente)
        ns = {"random": __import__("random")}
        for riga in sorgente.splitlines():
            if riga.startswith("LARGHEZZA"):
                exec(riga, ns)
        corpo = sorgente[sorgente.index("def posizione_casuale"):sorgente.index("class Salvaschermo")]
        exec(corpo, ns)
        for _ in range(200):
            x, y = ns["posizione_casuale"]()
            self.assertTrue(0 <= x <= 1920 - 400 and 0 <= y <= 1080 - 400)
