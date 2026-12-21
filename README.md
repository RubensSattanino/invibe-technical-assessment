# InVibe – Mini gestionale pratiche

Questo è il prototipo che ho sviluppato per la prova. Legge la prenotazione di un viaggio di gruppo, calcola la quota e le tre rate di ogni partecipante, registra i bonifici arrivati sull'IBAN virtuale della pratica e mostra in una pagina web quanto è stato pagato e quanto manca.

L'ho scritto in Python, con SQLite come database e Flask per la parte web. Usa solo i dati fittizi forniti con la prova.

## Come avviarlo

Serve Python 3.9 o successivo.

```bash
cd invibe
python3 -m pip install -r requirements.txt
python3 app.py
```

Poi si apre http://127.0.0.1:5000 nel browser e:

1. si carica `data/prenotazione_demo.json` dal primo riquadro: si apre subito la pagina della pratica con quote e rate;
2. si torna alla pagina iniziale e si carica `data/movimenti_bancari_demo.csv` dal secondo riquadro;
3. si apre la pratica CASE-1001 per vedere incassato e residuo aggiornati.

Il database (`invibe.db`) si crea da solo al primo avvio e i dati restano anche dopo aver chiuso e riaperto l'app. Per ripartire da zero basta cancellare quel file.

Su Mac la porta 5000 a volte è occupata da AirPlay e il browser risponde con un errore 403: in quel caso basta cambiare l'ultima riga di `app.py` in `app.run(debug=True, port=5001)` e aprire http://127.0.0.1:5001.

I file del progetto sono pochi:

- `init_db.py` – lo schema del database (le `CREATE TABLE`)
- `importazione.py` – l'importazione della prenotazione e dei bonifici
- `report.py` – il calcolo della situazione della pratica (si può lanciare anche da solo con `python3 report.py` per vederla nel terminale)
- `app.py` – la web app
- `data/` – i due file di esempio

## Funzionalità completate

- **Creazione della pratica.** Il JSON viene salvato con il suo numero di pratica e un solo IBAN virtuale per tutta la pratica. Ogni partecipante è collegato ai servizi che ha scelto e la sua quota è la somma dei servizi. Le tre rate seguono percentuali e scadenze del file: la prima e la seconda sono arrotondate al centesimo, la terza è la differenza, così la somma delle rate è sempre uguale alla quota.
- **Registrazione dei bonifici.** Dal CSV, l'IBAN individua la pratica e la causale (numero pratica + nome e cognome) individua il partecipante. Ogni bonifico viene imputato alle rate in ordine di scadenza: prima la rata 1, l'eventuale eccedenza passa alla 2 e poi alla 3.
- **Consultazione.** Una pagina mostra la pratica, i partecipanti con servizi e quote, le tre rate di ognuno con scadenza, incassato e residuo, i movimenti attribuiti e i totali della pratica. Accanto a ogni rata c'è anche uno stato (pagata, parziale, da pagare, scaduta).
- **Controlli di base.** Se si carica due volte la stessa pratica o lo stesso bonifico, non vengono duplicati. Ogni importazione è "tutto o niente": se qualcosa va storto a metà, non resta salvato nulla.

Sui dati di esempio ottengo esattamente i risultati attesi della consegna: Mario 450 € di quota con rate 180/135/135, 150 € incassati e 300 € residui; Giulia 350 € con rate 140/105/105, 100 € incassati e 250 € residui; la pratica 800 € in totale, 250 € incassati e 550 € residui (70 € sulla rata 1 e 480 € sulle rate 2 e 3).

## Struttura dei dati

Gli importi sono salvati in centesimi (350,00 € diventa 35000), così le somme sono sempre esatte e non ci sono errori di arrotondamento. Incassati, residui e totali invece non li salvo: li calcolo ogni volta per somma, così sono sempre coerenti con i dati.

| Entità | Tabella | Cosa contiene e come si collega |
|---|---|---|
| Pratica | `Pratica` | Numero pratica, IBAN virtuale (unico), destinazione e date del viaggio. Ha più partecipanti. |
| Partecipante | `Partecipante` | Codice, nome e cognome. Appartiene a una pratica e ha i suoi servizi, le sue rate e i suoi pagamenti. |
| Servizio | `Servizio` | Codice, nome e prezzo di ciò che il partecipante ha acquistato (pacchetto, navetta…). |
| Rata | `Rata` e `RataPartecipante` | `Rata` è il piano della pratica (numero, percentuale, scadenza), uguale per tutti. `RataPartecipante` contiene l'importo della rata per ogni singola persona e prende la scadenza dal piano. |
| Pagamento | `Movimento` e `Imputazione` | `Movimento` è il bonifico ricevuto (id, data, importo, causale), attribuito a un partecipante. `Imputazione` registra quanta parte del bonifico è andata su ciascuna rata: un bonifico può coprire più rate. |
| Utente | `Utente` | Chi lavora nel gestionale (nome, email, ruolo). La tabella c'è, ma non viene usata perché login e permessi non erano richiesti. |

Ho tenuto separato il piano rate della pratica dalle rate dei singoli perché percentuali e scadenze sono di tutta la pratica, mentre gli importi dipendono dalla quota di ognuno.

## Semplificazioni e limiti noti

- Non c'è login: chiunque apra l'app vede tutti i dati.
- Il codice del partecipante (es. P-001) è unico in tutto il database, non solo nella sua pratica: una seconda pratica con un altro P-001 non verrebbe importata.
- Il nome nella causale deve corrispondere a nome e cognome del partecipante (sono tollerati solo maiuscole/minuscole e spazi all'inizio o alla fine). Se il bonifico non è attribuibile a una sola persona viene scartato e non salvato; nella pagina compare tra gli scartati, ma senza il motivo.
- Se un bonifico supera quanto resta da pagare, la parte in più non viene registrata né segnalata.
- Dopo l'importazione non si può modificare la pratica (cambiare servizi, togliere un partecipante) né annullare un bonifico dall'app.
- Se una rata è scaduta e pagata solo in parte, lo stato mostrato è "Scaduta", perché è l'informazione più urgente; quanto è già stato pagato si legge nella colonna accanto.
- SQLite va bene per un prototipo con un solo utente, ma non c'è nessun backup automatico.

## Analisi dei rischi

| Rischio | Conseguenza concreta per InVibe | Probabilità | Impatto | Contromisura proposta |
|---|---|---|---|---|
| **Pagamenti:** un bonifico non viene attribuito, o finisce sulla persona sbagliata, perché la causale è incompleta, scritta male o ci sono omonimi nella stessa pratica | Un cliente che ha pagato risulta in ritardo e riceve solleciti, oppure il pagamento di una persona viene registrato su un'altra e i saldi di entrambi sono sbagliati | alto | medio | Non scartare i bonifici dubbi ma metterli in una lista "da verificare" con il motivo, da attribuire a mano da un operatore. Chiedere ai clienti di usare in causale il codice del partecipante (es. `CASE-1001 P-001`) invece del nome |
| **Accesso ai dati dei partecipanti:** oggi non c'è nessun login, chiunque raggiunga l'app vede nomi e pagamenti di tutti | Dati personali ed economici dei clienti esposti, problemi con il GDPR, possibili sanzioni e danno di immagine | alto | alto | Login obbligatorio con ruoli diversi (operatore, amministratore); un'area riservata in cui il partecipante vede solo i suoi dati; connessione HTTPS; registro di chi accede e di chi modifica |
| **Modifiche alla pratica dopo l'inizio dei pagamenti:** un partecipante cambia un servizio (es. toglie la navetta) o si ritira dopo aver già pagato | Le rate non corrispondono più alla nuova quota, gli incassi restano su rate che cambiano, e i rimborsi dovuti non vengono calcolati: rischio di chiedere troppo o di perdere soldi | medio | alto | Una funzione di "variazione pratica" che tiene fermi gli incassi già registrati, ricalcola solo le rate ancora da pagare e crea un credito o un rimborso da approvare. Tenere lo storico delle versioni della pratica |
| **Bonifico superiore al dovuto o duplicato** (il cliente paga due volte, oppure la banca esporta lo stesso movimento con un id diverso) | Soldi incassati ma non registrati su nessuna rata: i conti della pratica non tornano con l'estratto conto e il cliente non viene rimborsato | medio | medio | Segnalare sempre l'eccedenza e tenerla come credito del partecipante; avvisare quando arrivano bonifici con stessa data, importo e causale; confrontare periodicamente gli incassi registrati con l'estratto conto |
| **Perdita dei dati:** tutto è in un unico file SQLite, senza backup | Se il file si danneggia o viene cancellato si perdono pratiche e pagamenti, e bisogna ricostruire tutto a mano dagli estratti conto | basso | alto | Backup automatico giornaliero, con una prova di ripristino ogni tanto; in produzione un database vero e proprio (es. PostgreSQL) che regga più utenti insieme |

## Come ho usato l'AI

Ho usato Claude come supporto per capire la consegna, ragionare sullo schema del database e revisionare il codice.

Ho scritto io `init_db.py`, `importazione.py` e `report.py`, correggendo gli errori emersi in revisione; il calcolo delle rate con arrotondamento l'ho scritto io ed è stato corretto con l'AI. La web app `app.py`, con le pagine HTML, è stata generata con l'AI.

Problemi risolti: chiavi del JSON e del CSV diverse da quelle dei file, il calcolo delle rate nel ciclo sbagliato, `fetchone()` confuso con `fetchall()`.

Ho verificato confrontando i numeri con i risultati attesi, ricaricando gli stessi file (nessun duplicato), riavviando l'app (i dati restano), provando un bonifico più grande di una rata e un JSON non valido. I limiti sono quelli elencati sopra. Tempo impiegato: circa 6 ore in due giorni.
