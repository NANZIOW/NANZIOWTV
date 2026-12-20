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

- **LIVE**, **ON DEMAND**: voci che aprono le cartelle giuste di MandraKodi (il percorso trovato viene ricordato per 7 giorni, gli elenchi per 2 minuti).
- **TOOLS**: una voce che si apre e raccoglie speed test, IP, DNS, stato WireGuard, diagnosi, aggiornamento dei canali e pulizia della cache.
- **Avvisi da remoto**: messaggi scritti nel file `avviso.txt` e mostrati sulle TV (vedi sotto).

L'accesso richiede username e password. L'elenco degli utenti e' in `utenti.txt`.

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

## Come si pubblica una nuova versione

1. Modifica il codice in `plugin.video.nanziowtv/`.
2. Alza `version` in `plugin.video.nanziowtv/addon.xml` (senza questo Kodi non propone l'aggiornamento).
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
