import json
import sqlite3 as sql
from decimal import Decimal


def euro_in_centesimi(testo):
    return int(Decimal(testo) * 100)


def importa_pratica(conn, dati):
    pratica_id = dati["practice_id"]

    # Uso la connessione ricevuta come parametro (non ne apro una nuova)
    cursor = conn.cursor()

    # 1. Controlla se la pratica esiste già → se sì, raise ValueError
    pratica_esistente = cursor.execute(
        "SELECT 1 FROM Pratica WHERE pratica_id = ?", (pratica_id,)).fetchone()
    if pratica_esistente:
        raise ValueError(f"La pratica con ID '{pratica_id}' esiste già nel database.")

    try:
        # 2. INSERT in Pratica
        cursor.execute("""
            INSERT INTO Pratica (
                pratica_id,
                iban_virtuale,
                destinazione,
                data_inizio,
                data_fine
            )
            VALUES (?, ?, ?, ?, ?)
        """, (pratica_id, dati["virtual_iban"], dati["destination"],
              dati["turn"]["start_date"], dati["turn"]["end_date"])
        )

        # 3. Ciclo su dati["installments"] → INSERT in Rata
        for rata in dati["installments"]:
            cursor.execute("""
                INSERT INTO Rata (
                    pratica_id,
                    numero_rata,
                    percentuale,
                    data_scadenza
                )
                VALUES (?, ?, ?, ?)
            """, (pratica_id, rata["number"], rata["percent"], rata["due_date"])
            )

        # 4. Ciclo sui partecipanti
        for partecipante in dati["participants"]:
            partecipante_id = partecipante["participant_id"]

            cursor.execute("""
                INSERT INTO Partecipante (
                    partecipante_id,
                    pratica_id,
                    nome,
                    cognome
                )
                VALUES (?, ?, ?, ?)
            """, (partecipante_id, pratica_id, partecipante["first_name"], partecipante["last_name"])
            )

            # Quota del partecipante = somma dei suoi servizi
            prezzo_tot = sum([euro_in_centesimi(s["amount_eur"]) for s in partecipante["services"]])

            # 4a. Primo ciclo: solo i servizi
            for servizio in partecipante["services"]:
                prezzo = euro_in_centesimi(servizio["amount_eur"])

                cursor.execute("""
                    INSERT INTO Servizio (
                        partecipante_id,
                        codice_servizio,
                        nome_servizio,
                        prezzo_cent
                    )
                    VALUES (?, ?, ?, ?)
                """, (partecipante_id, servizio["code"], servizio["name"], prezzo)
                )

            # 4b. Secondo ciclo (DOPO quello dei servizi): le rate del partecipante
            gia_assegnato = 0
            for rata in dati["installments"]:
                if rata == dati["installments"][-1]:
                    # ultima rata: quello che resta della quota
                    rata_cent = prezzo_tot - gia_assegnato
                else:
                    # quota × percentuale, arrotondata al centesimo
                    rata_cent = (prezzo_tot * rata["percent"] + 50) // 100

                gia_assegnato += rata_cent

                cursor.execute("""
                    INSERT INTO RataPartecipante (
                        partecipante_id,
                        pratica_id,
                        numero_rata,
                        rata_cent
                    )
                    VALUES (?, ?, ?, ?)
                """, (partecipante_id, pratica_id, rata["number"], rata_cent)
                )

        conn.commit()
    except Exception:
        conn.rollback()
        raise          # ripassa l'errore a chi ha chiamato la funzione

    return pratica_id




def imputa_alle_rate(cursor, movimento_id, partecipante_id, importo_cent):
    """Distribuisce un bonifico sulle rate del partecipante, in ordine di scadenza.
    Scrive le righe in Imputazione.
    Restituisce i centesimi avanzati (0 se il bonifico è stato distribuito tutto)."""

    residuo_bonifico = importo_cent

    # 1. Prendi le rate del partecipante ordinate per numero_rata
    #    (ti servono numero_rata e rata_cent)
    rate = cursor.execute("""
        SELECT numero_rata, rata_cent FROM RataPartecipante
        WHERE partecipante_id = ?
        ORDER BY numero_rata
    """, (partecipante_id,)).fetchall()

    for numero_rata, rata_cent in rate:
        if residuo_bonifico == 0:
            break

        # 2. Quanto è già stato incassato su questa rata?
        #    → SUM di importo_cent in Imputazione per questo partecipante e questa rata
        #    (attenzione: se non ci sono righe, SUM restituisce None)
        incassato = cursor.execute("""
            SELECT SUM(importo_cent) FROM Imputazione
            WHERE partecipante_id = ? AND numero_rata = ?
        """, (partecipante_id, numero_rata)).fetchone()[0]

        # 3. Quanto manca su questa rata?
        mancante = rata_cent - (incassato if incassato else 0)

        if mancante <= 0:
            continue          # rata già pagata, passa alla successiva

        # 4. Quanto imputo? Il minimo tra quanto manca e quanto resta del bonifico
        da_imputare = min(residuo_bonifico, mancante)

        # 5. INSERT in Imputazione
        cursor.execute("""
            INSERT INTO Imputazione (
                movimento_id,
                partecipante_id,
                numero_rata,
                importo_cent
            )
            VALUES (?, ?, ?, ?)
        """, (movimento_id, partecipante_id, numero_rata, da_imputare))

        # 6. Aggiorna quanto resta del bonifico
        residuo_bonifico -= da_imputare

    return residuo_bonifico


def importa_movimenti(conn, righe):
    """Importa i bonifici letti dal CSV (lista di dizionari).
    Restituisce {"importati": [...], "scartati": [...], "avvisi": [...]}.
    Gli avvisi segnalano i bonifici che superano quanto dovuto dal partecipante."""

    cursor = conn.cursor()
    importati = []
    scartati = []
    avvisi = []

    try:
        for riga in righe:
            movimento_id = riga["id_movimento"]

            # 1. Il movimento esiste già? → se sì, aggiungilo a scartati e continue
            if cursor.execute("SELECT 1 FROM Movimento WHERE movimento_id = ?", (movimento_id,)).fetchone():
                scartati.append(movimento_id)
                continue

            # 2. Trova la pratica dall'IBAN → se non c'è, scartati e continue
            iban_virtuale = riga["iban_virtuale"]
            pratica = cursor.execute("SELECT pratica_id FROM Pratica WHERE iban_virtuale = ?", (iban_virtuale,)).fetchone()
            if pratica is None:
                scartati.append(movimento_id)
                continue

            # 3. Leggi la causale: deve iniziare con il pratica_id
            #    → togli il pratica_id e tieni il nome (usa .strip())
            #    → se non inizia con il pratica_id, scartati e continue
            causale = riga["causale"]
            if not causale.startswith(str(pratica[0])):
                scartati.append(movimento_id)
                continue
            nome_partecipante = causale[len(str(pratica[0])):].strip()

            # 4. Trova il partecipante di QUELLA pratica con quel nome e cognome
            #    (confronto in minuscolo con .lower())
            #    → se ne trovi 0 o più di 1, scartati e continue
            #    Il confronto è in Python perché LOWER di SQLite ignora le lettere accentate
            iscritti = cursor.execute("""
                SELECT partecipante_id, nome, cognome FROM Partecipante
                WHERE pratica_id = ?
            """, (pratica[0],)).fetchall()
            trovati = [
                p_id for p_id, nome, cognome in iscritti
                if f"{nome} {cognome}".lower() == nome_partecipante.lower()
            ]
            if len(trovati) != 1:
                scartati.append(movimento_id)
                continue

            # 5. INSERT in Movimento (importo convertito con euro_in_centesimi)
            importo_cent = euro_in_centesimi(riga["importo"])
            partecipante_id = trovati[0]
            cursor.execute("""
                INSERT INTO Movimento (
                    movimento_id,
                    data_movimento,
                    iban_virtuale,
                    importo_cent,
                    causale,
                    partecipante_id
                )
                VALUES (?, ?, ?, ?, ?, ?)
            """, (movimento_id, riga["data"], iban_virtuale, importo_cent, causale, partecipante_id)
            )

            # 6. Distribuisci sulle rate
            avanzo = imputa_alle_rate(cursor, movimento_id, partecipante_id, importo_cent)
            if avanzo > 0:
                avvisi.append(
                    f"Movimento {movimento_id}: {avanzo / 100:.2f} € oltre il dovuto, non imputati"
                )

            importati.append(movimento_id)

        conn.commit()
    except Exception:
        conn.rollback()
        raise

    return {"importati": importati, "scartati": scartati, "avvisi": avvisi}
