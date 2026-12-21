import sqlite3 as sql


def format_euro(cent: int) -> str:
    """45000 -> '450,00 €'"""
    return f"{cent // 100},{cent % 100:02d} €"


def situazione_pratica(conn, pratica_id):
    """Legge dal database la situazione completa di una pratica.
    Restituisce un dizionario (importi in centesimi). Non stampa niente."""

    cursor = conn.cursor()
    # Con sql.Row le righe si leggono per nome di colonna: riga["nome"]
    cursor.row_factory = sql.Row

    # 1. Dati della pratica
    pratica = cursor.execute("""
        SELECT pratica_id, iban_virtuale, destinazione
        FROM Pratica
        WHERE pratica_id = ?
    """, (pratica_id,)).fetchone()

    if pratica is None:
        raise ValueError(f"Pratica {pratica_id} non trovata")

    # 2. Partecipanti della pratica
    partecipanti_db = cursor.execute("""
        SELECT partecipante_id, nome, cognome
        FROM Partecipante
        WHERE pratica_id = ?
        ORDER BY partecipante_id
    """, (pratica_id,)).fetchall()

    partecipanti = []   # lista NUOVA per i risultati (non si modifica quella che si sta scorrendo)

    for partecipante in partecipanti_db:
        partecipante_id = partecipante["partecipante_id"]

        # 3. Servizi del partecipante e quota
        servizi = cursor.execute("""
            SELECT nome_servizio, prezzo_cent
            FROM Servizio
            WHERE partecipante_id = ?
        """, (partecipante_id,)).fetchall()

        quota = sum(servizio["prezzo_cent"] for servizio in servizi)

        # 4. Rate del partecipante con scadenza e incassato
        rate_db = cursor.execute("""
            SELECT rp.numero_rata,
                   rp.rata_cent,
                   r.data_scadenza,
                   COALESCE(SUM(i.importo_cent), 0) AS incassato
            FROM RataPartecipante rp
            JOIN Rata r
                 ON r.pratica_id = rp.pratica_id AND r.numero_rata = rp.numero_rata
            LEFT JOIN Imputazione i
                 ON i.partecipante_id = rp.partecipante_id AND i.numero_rata = rp.numero_rata
            WHERE rp.partecipante_id = ?
            GROUP BY rp.numero_rata
            ORDER BY rp.numero_rata
        """, (partecipante_id,)).fetchall()

        rate = []
        for r in rate_db:
            rate.append({
                "numero": r["numero_rata"],
                "scadenza": r["data_scadenza"],
                "importo": r["rata_cent"],
                "incassato": r["incassato"],
                "residuo": r["rata_cent"] - r["incassato"],
            })

        # 5. Movimenti del partecipante
        movimenti = cursor.execute("""
            SELECT movimento_id, data_movimento, importo_cent
            FROM Movimento
            WHERE partecipante_id = ?
            ORDER BY data_movimento
        """, (partecipante_id,)).fetchall()

        incassato_tot = sum(rata["incassato"] for rata in rate)

        partecipanti.append({
            "partecipante_id": partecipante_id,
            "nome": f"{partecipante['nome']} {partecipante['cognome']}",
            "servizi": [(s["nome_servizio"], s["prezzo_cent"]) for s in servizi],
            "quota": quota,
            "rate": rate,
            "incassato": incassato_tot,
            "residuo": quota - incassato_tot,
            "movimenti": [(m["movimento_id"], m["data_movimento"], m["importo_cent"]) for m in movimenti],
        })

    # 6. Totali della pratica (per somma)
    totali = {
        "quota": sum(p["quota"] for p in partecipanti),
        "incassato": sum(p["incassato"] for p in partecipanti),
        "residuo": sum(p["residuo"] for p in partecipanti),
        "rate": [],
    }

    # 7. Rate complessive: per ogni numero di rata, somma tra tutti i partecipanti
    if partecipanti:
        for i, rata in enumerate(partecipanti[0]["rate"]):
            totali["rate"].append({
                "numero": rata["numero"],
                "scadenza": rata["scadenza"],
                "importo": sum(p["rate"][i]["importo"] for p in partecipanti),
                "incassato": sum(p["rate"][i]["incassato"] for p in partecipanti),
                "residuo": sum(p["rate"][i]["residuo"] for p in partecipanti),
            })

    return {
        "pratica_id": pratica["pratica_id"],
        "iban_virtuale": pratica["iban_virtuale"],
        "destinazione": pratica["destinazione"],
        "partecipanti": partecipanti,
        "totali": totali,
    }


def stampa_rate(rate):
    for r in rate:
        print(f"    Rata {r['numero']}  scad. {r['scadenza']}  "
              f"importo {format_euro(r['importo']):>10}  "
              f"incassato {format_euro(r['incassato']):>10}  "
              f"residuo {format_euro(r['residuo']):>10}")

