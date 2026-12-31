# NANZIOW TV

Add-on per Kodi con un menu semplice e veloce, e repository per installarlo e tenerlo aggiornato.

Per funzionare richiede l'add-on **MandraKodi**, da cui prende le liste. In Kodi va installato prima (o deve essere gia' disponibile da un repository).

## Installazione

1. In Kodi apri **Impostazioni → Sistema → Add-on** e attiva *Origini sconosciute*.
2. Aggiungi la sorgente `https://nanziow.github.io/NANZIOWTV/repo/repository.nanziow/` in *Gestione file*, poi **Add-on → Installa da file zip** e scegli `repository.nanziow-1.0.1.zip`.
   In alternativa scarica `repository.zip` da questa repo e installalo da file.
3. Vai in **Add-on → Installa da repository → NANZIOW TV Repository → Add-on video → NANZIOW TV**.

L'add-on installa anche **NANZIOW Manager** (servizio per la gestione da remoto) come dipendenza.

## Cosa c'e' nel menu

- **LIVE**: LAST MINUTE, LISTA EVENTI 1, CANALI SPORT, CANALI ITA MISTI e **SQUADRA DEL CUORE**. La prima apertura chiede il nome della squadra; vengono mostrati solo gli eventi di *All Soccer Events Italy* che la contengono. La squadra si può cambiare da **TOOLS → SCEGLI SQUADRA DEL CUORE**.
  Aprendo LAST MINUTE o CANALI SPORT compare l'avviso "ATTIVARE WIREGUARD PRIMA DI VEDERE DAZN", ma **solo se WireGuard risulta spento** (o non si riesce a controllare).
- **ON DEMAND**: CERCA FILM-SERIE, SALA 1 e VOD.
- Le voci aprono le cartelle giuste di MandraKodi: il percorso trovato viene ricordato per 7 giorni, gli elenchi per 2 minuti. Aprire il menu non legge niente da MandraKodi, cosi' resta veloce. Con **TOOLS → AGGIORNA CANALI** si rifa subito la ricerca.
- **TOOLS**: una voce che si apre e raccoglie, in quest'ordine:
  SPEED TEST, MOSTRA IP, MOSTRA DNS, STATO WIREGUARD, AGGIORNA NANZIOW TV, AGGIORNA CANALI, UPDATE CODE (solo per l'utente `nanziow`), PULISCI CACHE, RIVEDI AVVISI, SCEGLI SQUADRA DEL CUORE e INFO / DIAGNOSI.
  - *STATO WIREGUARD* dice se WireGuard/WARP e' acceso.
  - *AGGIORNA NANZIOW TV* chiede a Kodi di controllare subito se c'e' una versione nuova.
  - *INFO / DIAGNOSI* mostra versioni, utente, stato dei servizi, WireGuard, DNS e l'ultimo aggiornamento dei canali: utile quando qualcosa non va.
- **Avvisi da remoto**: messaggi scritti nel file `avviso.txt` e mostrati sulle TV (vedi sotto).

L'accesso richiede username e password. L'elenco degli utenti e' in `utenti.txt`.

## Per chi lo da' agli amici

**Aggiungere un amico**
1. Apri `https://nanziow.github.io/NANZIOWTV/hash.html` (la pagina `hash.html` della repo) dal telefono.
2. Scrivi username e password della persona e copia la riga che compare.
3. Incollala in [`utenti.txt`](utenti.txt) su GitHub e salva. Funziona entro 10 minuti.
4. Dai all'amico username e password, e questa guida per installare.

Usa password **lunghe e diverse per ogni persona** (almeno 12 caratteri): gli hash in `utenti.txt` sono pubblici, quindi una password corta si puo' indovinare.

**Togliere l'accesso**: cancella la riga della persona da `utenti.txt`. Alla prossima verifica (entro 10 minuti, o 24 ore senza internet) l'add-on si blocca.

**Se un amico ha un problema**: gli fai aprire **TOOLS → INFO / DIAGNOSI** e ti manda una foto. Mostra versioni, stato di MandraKodi, GitHub, WireGuard e l'ultimo errore. Agli amici gli errori compaiono come messaggio semplice; il dettaglio tecnico lo vede solo l'utente `nanziow`.

**Prima di pubblicare una versione nuova**, provala sulla tua TV: gli amici si aggiornano da soli e non c'e' un modo rapido per tornare indietro.

## Avvisi da remoto

Il file [`avviso.txt`](avviso.txt) contiene i messaggi da mostrare, uno per riga:

```
id | utenti | da | a | livello | modo | testo
```

| Campo | Valori |
|---|---|
| `utenti` | `*` per tutti, oppure uno o piu' username separati da virgola |
| `da`, `a` | `AAAA-MM-GG` o `AAAA-MM-GG HH:MM`, vuoti = nessun limite |
| `livello` | `info` (notifica) o `urgente` (finestra con OK) |
| `modo` | `una_volta` (una sola volta per persona) o `sempre` |

Il file e' pubblico: non scriverci dati personali. I messaggi arrivano entro 5-10 minuti.

## Se MandraKodi cambia il nome di una cartella

Le voci trovano le cartelle di MandraKodi cercando il nome. Se un nome cambia, la voce smette di funzionare.
Il file [`voci.txt`](voci.txt) permette di correggerlo **senza pubblicare una nuova versione**: basta una riga

```
nome cercato nel codice | nome nuovo 1 ; nome nuovo 2
```

I nomi scritti li' si provano per primi; per ultimo resta il nome del codice. Maiuscole, spazi e simboli non contano.
Il file e' pubblico (niente dati personali) e i TV lo leggono entro 5-10 minuti. Funziona per i cambi di nome, non se MandraKodi sposta o riorganizza le cartelle.

## Come si pubblica una nuova versione

1. Modifica il codice in `plugin.video.nanziowtv/`.
2. Alza `version` in `plugin.video.nanziowtv/addon.xml` (senza questo Kodi non propone l'aggiornamento).
   Se dimentichi, la build di GitHub te lo segnala con un avviso giallo (`controlla_versione.py`): non blocca la pubblicazione, ma senza la versione nuova i TV non si aggiornano.
3. Fai push su `main`.

La build di GitHub (`.github/workflows/build.yml`) esegue i controlli, rigenera la cartella `repo/` e `repository.zip` e fa il commit "Aggiorna repo". **Non modificare a mano i file in `repo/`**: vengono sovrascritti.

Se i controlli falliscono, la build si ferma e non viene pubblicato niente.

## Sviluppo e test

```
python3 -m unittest discover -s tests -v
python3 generate_repo.py      # genera repo/ e repository.zip in locale
```

I test usano un Kodi simulato (`tests/kodi_stub.py`), quindi girano senza Kodi.

## Licenza

GPL-3.0-or-later. Vedi il file [LICENSE](LICENSE).

## NANZIOW TV Skin (facoltativa)

Skin per Kodi 21 basata su Estuary (licenza CC BY-SA 4.0 / GPL 2.0): menu in alto, sfondo NANZIOW TV e una fila con le voci dell'add-on.

Installazione: Add-on → Installa da repository → NANZIOW TV Repository → Aspetto → Skin → NANZIOW TV Skin.
Poi Impostazioni → Interfaccia → Aspetto → Skin. Per tornare indietro: scegli di nuovo Estuary.

### Salvaschermo e ordine delle tessere

- **Salvaschermo NANZIOW TV:** Impostazioni → Sistema → Salvaschermo → Modalità salvaschermo → NANZIOW TV Salvaschermo (si installa da Add-on → Installa da repository → Salvaschermo).
- **Tessera in prima posizione:** Impostazioni → Interfaccia → Aspetto → Skin → Impostazioni → Tessera in prima posizione.
