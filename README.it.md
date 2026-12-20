# Omarchy Proton Mail

[English](README.md) | [Español](README.es.md) | [Français](README.fr.md) | [Deutsch](README.de.md) | **Italiano** | [中文](README.zh.md)

Un plugin per la shell di [Omarchy](https://omarchy.org) che mostra nella
barra il **numero di messaggi Proton Mail non letti**, invia una **notifica
desktop** quando arriva nuova posta e, se lo attivi, elenca i tuoi **messaggi
più recenti** in un pannello.

Nessuna estensione del browser, nessun Proton Mail Bridge. Funziona con
account Proton gratuiti e a pagamento. Provato su Omarchy 4.6.

![Pannello con i messaggi recenti](preview.png)

![Notifica di nuova posta](docs/notification.png)

## Installazione

```bash
omarchy plugin add https://github.com/686f6c61/Omarchy-Proton-Mail --enable
```

Tutto qui: il plugin sta interamente nella sua cartella
(`~/.config/omarchy/plugins/io.github.686f6c61.proton-mail/`), nulla viene
copiato altrove e nessun'altra configurazione viene toccata. Non servono
permessi di amministratore.

Fai clic sul widget e scegli **Apri Proton Mail**. Si apre come finestra di
applicazione web con un proprio profilo del browser, quindi accedi una sola
volta, separatamente dal browser principale.

### Dipendenze

Tutto, tranne il browser, è già incluso in Omarchy:

- Un browser basato su Chromium (Brave, Chrome, Chromium, Edge, Vivaldi, Opera
  o Helium) per aprire l'applicazione web. Viene usato il browser predefinito
  se è uno di questi.
- `python3` (solo libreria standard), `jq` e `hyprctl`.

### Facoltativo: una voce nel lanciatore di applicazioni

Il widget basta per aprire Proton Mail. Se lo vuoi anche nel lanciatore
(SUPER + SPAZIO), crea tu la voce:

```bash
P=~/.config/omarchy/plugins/io.github.686f6c61.proton-mail
omarchy webapp install "Proton Mail" https://mail.proton.me \
  "$P/assets/proton-mail.png" "$P/bin/omarchy-protonmail-focus-or-launch"
```

Aggiungi ` --messages` all'interno dell'ultimo argomento tra virgolette se usi
l'elenco dei messaggi (vedi sotto).

## Uso

- **Clic sinistro o destro**: apre il pannello. Mostra lo stato, una riga che
  apre o porta in primo piano Proton Mail e i due interruttori.
- **Clic centrale**: apre o porta in primo piano Proton Mail direttamente. Una
  finestra esistente viene riutilizzata, mai duplicata.
- **Tastiera**, a pannello aperto: Su/Giù per muoversi, Invio per attivare,
  Esc per chiudere.
- Anche il clic su una notifica porta Proton Mail in primo piano.

![Stati del widget: chiuso, aperto, non letti, più di 99](docs/states.png)

| Widget               | Significato                      |
|----------------------|----------------------------------|
| 󰇯 attenuato          | Proton Mail non è aperto         |
| 󰇯 normale            | Aperto, nulla da leggere         |
| 󰇮 N (evidenziato)    | N messaggi non letti             |
| 󰇮 99+ (evidenziato)  | Più di 99 non letti              |

Su una barra verticale il widget mostra solo l'icona; l'evidenziazione e il
tooltip indicano il numero.

Il widget segue in tempo reale la lingua di Omarchy (Setup > Region >
Language). Include English, Español, Français, Deutsch, Italiano e 简体中文;
le altre lingue ricadono sull'inglese. Le traduzioni sono semplici file JSON
in `i18n/`, e ne sono gradite di nuove.

## Come funziona

**Contatore dei non letti.** Proton Mail lo mette nel titolo della pagina —
`(3) Inbox | tu@example.org | Proton Mail` — e il compositor comunica già i
titoli delle finestre alla shell. Il widget li legge da lì: nessun polling,
nessun timer e nessun processo ausiliario mentre sta nella barra. Vale
qualsiasi finestra: l'applicazione web, una normale scheda del browser con
Proton Mail o l'app desktop di Proton, se il suo titolo riporta il contatore.

**Notifiche.** Quando il contatore sale viene inviata una notifica. Aprire
Proton Mail con posta già in attesa non viene annunciato.

**Messaggi recenti (facoltativo, disattivato per impostazione predefinita).**
Attiva *Mostra i messaggi recenti* nel pannello, poi chiudi Proton Mail e
riaprilo dal widget. In questa modalità l'applicazione web viene avviata da
`bin/omarchy-protonmail-broker` con `--remote-debugging-pipe`: il browser
parla il protocollo DevTools su due pipe ereditate dal broker, quindi **non
esiste alcuna porta di debug**, né fissa né casuale, a cui qualcos'altro possa
collegarsi. Il broker:

- risponde a un'unica richiesta in sola lettura su un socket unix nella tua
  directory di runtime (`$XDG_RUNTIME_DIR/omarchy-protonmail/broker.sock`,
  modo 0600 in una directory 0700, peer verificato con `SO_PEERCRED`):
  mittente, oggetto, ora e indicatore di non letto delle ultime righe,
  troncati. Nessun corpo dei messaggi, nessun cookie, nessun modo di eseguire
  qualcosa nella pagina;
- riceve quella richiesta da `bin/omarchy-protonmail-recent`, che il widget
  esegue solo quando il pannello si apre o il contatore cambia;
- inoltra al browser predefinito i link su cui fai clic in un messaggio, così
  si aprono nel tuo profilo principale. Lo fa solo quando è il browser stesso
  a segnalare che il link è stato aperto da un clic, una volta per scheda e
  al massimo cinque volte in dieci secondi. Le schede aperte da altro (uno
  script, un'estensione) restano dove sono, e le finestre che navigano non
  vengono mai toccate, quindi l'accesso tramite un provider di identità
  funziona.

Ogni processo eseguito con il tuo utente si trova dentro questo confine — è
così che funziona un desktop Linux — ed è per questo che la funzione va
attivata esplicitamente e non è quella predefinita. Con l'interruttore spento
nulla di tutto ciò viene eseguito: Proton Mail è una normale finestra di
applicazione web e il plugin ne legge soltanto il titolo.

Il contenuto della posta è scritto da chi la invia. Viene limitato in
lunghezza a tre livelli (broker, client, widget) e disegnato sempre e solo
come testo semplice.

## Impostazioni

I due interruttori del pannello vengono salvati al clic. Tutto si può
impostare anche dal terminale, in tempo reale:

```bash
omarchy bar set io.github.686f6c61.proton-mail notify false
omarchy bar set io.github.686f6c61.proton-mail showMessages true
omarchy bar set io.github.686f6c61.proton-mail recentCount 7
omarchy bar set io.github.686f6c61.proton-mail nickname "La mia posta"
```

- `notify` (predefinito `true`): notifica quando il contatore sale.
- `showMessages` (predefinito `false`): elenco dei messaggi recenti, come
  descritto sopra.
- `recentCount` (1–20, predefinito 5): quanti messaggi elencare.
- `nickname` (predefinito vuoto): testo dell'intestazione del pannello quando
  non c'è nulla da leggere, al posto di «Posta in regola».

## Risoluzione dei problemi

- **Il pannello chiede di chiudere Proton Mail e aprirlo da qui**: la finestra
  aperta non è stata avviata in modalità elenco. Chiudila e usa il widget.
- **Il pannello chiede di accedere**: accedi nella finestra di Proton Mail; il
  suo profilo ha una sessione propria.
- **Il contatore resta a zero**: viene letto dal `(N)` all'inizio del titolo
  della finestra. Controllalo con `hyprctl clients -j | jq '.[].title'`.
- **L'elenco è vuoto anche dopo l'accesso**: Proton ha cambiato la sua pagina.
  Apri una segnalazione; i selettori sono in `bin/omarchy-protonmail-broker`.
- **Il pannello sembra invariato dopo `omarchy plugin update`**: la shell può
  mantenere caricata la versione precedente di un plugin. Esegui
  `omarchy restart shell`.
- **Non si apre nulla**: non è stato trovato alcun browser basato su Chromium.
  Installane uno con `omarchy install browser chromium`.

## Aggiornamento dalla 1.x

La versione 2 ha un nuovo ID del plugin e non usa più `install.sh`. Rimuovi
prima la vecchia copia; la tua sessione di Proton Mail viene conservata.

```bash
omarchy plugin remove 686f6c61.proton-mail --yes
rm -f ~/.local/share/omarchy-protonmail/omarchy-protonmail-* ~/.local/share/omarchy-protonmail/proton-mail.*
omarchy webapp remove "Proton Mail"
```

Poi installa come indicato sopra. Le impostazioni `language` e `intervalSec`
non esistono più: il widget segue la lingua di Omarchy e non fa più polling.

## Rimozione

```bash
omarchy plugin remove io.github.686f6c61.proton-mail --yes
```

Per eliminare anche il profilo del browser di Proton Mail (la tua sessione) e
la voce facoltativa del lanciatore:

```bash
rm -rf ~/.local/share/omarchy-protonmail
omarchy webapp remove "Proton Mail"
```

## Sviluppo

```bash
node --test tests/*.test.mjs
python3 -m unittest discover -s tests
omarchy plugin validate .
omarchy agent look plugin . --set unread=3 --set mailOpen=true
```

## Licenza

[MIT](LICENSE) © 686f6c61 <github@00b.tech>. Proton Mail è un marchio di
Proton AG; questo progetto non è affiliato a Proton né da essa approvato.
