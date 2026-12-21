import csv
import json
import sqlite3 as sql
from datetime import date

from flask import Flask, request, redirect, render_template_string

from init_db import crea_tabelle
from importazione import importa_pratica, importa_movimenti
from report import situazione_pratica, format_euro

app = Flask(__name__)


def data_it(data_iso):
    """'2026-12-15' -> '15/12/2026'"""
    anno, mese, giorno = data_iso.split("-")
    return f"{giorno}/{mese}/{anno}"


def oggi():
    """Data di oggi in formato AAAA-MM-GG, per riconoscere le rate scadute."""
    return date.today().isoformat()


# Funzioni utilizzabili dentro l'HTML: {{ euro(45000) }}, {{ data_it(r.scadenza) }}
app.jinja_env.globals["euro"] = format_euro
app.jinja_env.globals["data_it"] = data_it
app.jinja_env.globals["oggi"] = oggi


def apri_db():
    """Apre una connessione nuova per ogni richiesta, con le chiavi esterne attive."""
    conn = sql.connect("invibe.db")
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


# ---------------------------------------------------------------------------
# HTML
# Ogni pagina = TESTA + contenuto + CODA (intestazione e stile in comune)
# ---------------------------------------------------------------------------

TESTA = """<!DOCTYPE html>
<html lang="it">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>InVibe · Gestionale pratiche</title>
<style>
  :root {
    --bg: #f5f6f8;
    --card: #ffffff;
    --text: #1d2430;
    --muted: #6b7380;
    --line: #e4e7ec;
    --accent: #0e7c86;
    --accent-soft: #e3f3f4;
    --ok: #1f8a4c;      --ok-soft: #e4f5ea;
    --warn: #b7791f;    --warn-soft: #fcf1dc;
    --err: #c0392b;     --err-soft: #fbe6e3;
    --idle: #5b6472;    --idle-soft: #eef0f3;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; background: var(--bg); color: var(--text);
    font: 15px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  }
  a { color: var(--accent); text-decoration: none; }
  a:hover { text-decoration: underline; }

  /* Intestazione */
  .topbar { background: var(--text); color: #fff; }
  .topbar .wrap { display: flex; align-items: baseline; gap: 12px; padding-top: 14px; padding-bottom: 14px; }
  .brand { font-weight: 700; font-size: 20px; letter-spacing: .3px; color: #fff; }
  .brand span { color: #5fd3dc; }
  .topbar .sub { color: #aab2bf; font-size: 14px; }
  .wrap { max-width: 1040px; margin: 0 auto; padding: 0 20px; }
  main.wrap { padding-top: 28px; padding-bottom: 60px; }

  /* Titoli */
  h1 { font-size: 26px; margin: 0 0 4px; }
  h2 { font-size: 18px; margin: 0; }
  h3 { font-size: 15px; margin: 0 0 10px; }
  .muted { color: var(--muted); }
  .section-title { font-size: 13px; text-transform: uppercase; letter-spacing: .6px;
                   color: var(--muted); margin: 34px 0 12px; font-weight: 600; }

  /* Card e griglie */
  .card { background: var(--card); border: 1px solid var(--line); border-radius: 10px; padding: 20px; }
  .card + .card { margin-top: 16px; }
  .grid > .card, .kpis > .card { margin-top: 0; }   /* nelle griglie lo spazio lo dà il gap */
  .table-wrap { overflow-x: auto; }                   /* su schermi stretti la tabella scorre */
  .grid { display: grid; gap: 16px; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); }

  /* Form di caricamento */
  .step { display: inline-flex; align-items: center; justify-content: center; width: 24px; height: 24px;
          border-radius: 50%; background: var(--accent-soft); color: var(--accent);
          font-size: 13px; font-weight: 700; margin-right: 8px; }
  .upload p { margin: 0 0 14px; font-size: 14px; }
  .upload form { display: flex; flex-direction: column; gap: 10px; }
  input[type=file] { font-size: 14px; padding: 10px; border: 1px dashed #c5cbd4; border-radius: 8px;
                     background: #fafbfc; width: 100%; }
  button { background: var(--accent); color: #fff; border: 0; border-radius: 8px; padding: 10px 16px;
           font-size: 14px; font-weight: 600; cursor: pointer; }
  button:hover { filter: brightness(1.08); }

  /* Elenco pratiche */
  .list { list-style: none; margin: 0; padding: 0; }
  .list li { display: flex; justify-content: space-between; align-items: center;
             padding: 12px 0; border-bottom: 1px solid var(--line); }
  .list li:last-child { border-bottom: 0; }

  /* Esiti */
  .alert { border-radius: 8px; padding: 12px 16px; margin-bottom: 16px; font-weight: 500; }
  .alert.ok  { background: var(--ok-soft);  color: var(--ok); }
  .alert.err { background: var(--err-soft); color: var(--err); }

  /* Riepilogo numerico */
  .kpis { display: grid; gap: 16px; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); margin-top: 22px; }
  .kpi .label { font-size: 13px; color: var(--muted); }
  .kpi .value { font-size: 24px; font-weight: 700; margin-top: 2px; font-variant-numeric: tabular-nums; }
  .kpi.ok .value  { color: var(--ok); }
  .kpi.err .value { color: var(--err); }

  /* Barra di avanzamento */
  .bar { height: 8px; background: var(--idle-soft); border-radius: 99px; overflow: hidden; margin-top: 8px; }
  .bar > div { height: 100%; background: var(--ok); border-radius: 99px; }

  /* Chip e badge */
  .chip { display: inline-block; background: var(--accent-soft); color: var(--accent);
          border-radius: 6px; padding: 2px 8px; font-size: 13px; font-weight: 600;
          font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
  .badge { display: inline-block; white-space: nowrap; border-radius: 99px; padding: 2px 10px; font-size: 12px; font-weight: 600; }
  .badge.ok   { background: var(--ok-soft);   color: var(--ok); }
  .badge.warn { background: var(--warn-soft); color: var(--warn); }
  .badge.err  { background: var(--err-soft);  color: var(--err); }
  .badge.idle { background: var(--idle-soft); color: var(--idle); }

  /* Partecipante */
  .p-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; flex-wrap: wrap; }
  .p-sum { text-align: right; font-size: 14px; min-width: 220px; }
  .p-sum strong { font-variant-numeric: tabular-nums; }
  .services { margin: 6px 0 0; font-size: 14px; }

  /* Tabelle */
  table { width: 100%; border-collapse: collapse; margin-top: 16px; font-size: 14px; }
  th { text-align: left; font-weight: 600; color: var(--muted); font-size: 12px; text-transform: uppercase;
       letter-spacing: .4px; padding: 8px 10px; border-bottom: 1px solid var(--line); }
  td { padding: 10px; border-bottom: 1px solid var(--line); }
  td.num, th.num { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
  tr.total td { font-weight: 700; border-bottom: 0; background: #fafbfc; }
  .sub-title { margin: 20px 0 0; font-size: 13px; font-weight: 600; color: var(--muted); }
  .empty { font-size: 14px; color: var(--muted); margin: 8px 0 0; }
</style>
</head>
<body>
<header class="topbar">
  <div class="wrap">
    <a class="brand" href="/">In<span>Vibe</span></a>
    <span class="sub">Gestionale pratiche</span>
  </div>
</header>
<main class="wrap">
"""

CODA = """
</main>
</body>
</html>
"""

# Badge di stato di una rata (usato nelle tabelle delle rate)
BADGE_RATA = """
{% if r.residuo == 0 %}<span class="badge ok">Pagata</span>
{% elif r.scadenza < oggi() %}<span class="badge err">Scaduta</span>
{% elif r.incassato > 0 %}<span class="badge warn">Parziale</span>
{% else %}<span class="badge idle">Da pagare</span>{% endif %}
"""

HOME_HTML = TESTA + """
<h1>Pratiche</h1>
<p class="muted">Importa una prenotazione, poi i bonifici ricevuti sull'IBAN virtuale della pratica.</p>

<div class="grid" style="margin-top: 22px;">
  <div class="card upload">
    <h3><span class="step">1</span>Importa prenotazione</h3>
    <p class="muted">File JSON con pratica, partecipanti, servizi e piano rate.</p>
    <form action="/importa-pratica" method="post" enctype="multipart/form-data">
      <input type="file" name="file" accept=".json" required>
      <button type="submit">Importa prenotazione</button>
    </form>
  </div>

  <div class="card upload">
    <h3><span class="step">2</span>Importa movimenti bancari</h3>
    <p class="muted">File CSV dei bonifici: vengono attribuiti e imputati alle rate.</p>
    <form action="/importa-movimenti" method="post" enctype="multipart/form-data">
      <input type="file" name="file" accept=".csv" required>
      <button type="submit">Importa movimenti</button>
    </form>
  </div>
</div>

<div class="section-title">Pratiche salvate</div>
<div class="card">
  {% if pratiche %}
    <ul class="list">
    {% for pratica_id, destinazione in pratiche %}
      <li>
        <span><a href="/pratica/{{ pratica_id }}"><strong>{{ pratica_id }}</strong></a>
              <span class="muted">· {{ destinazione }}</span></span>
        <a href="/pratica/{{ pratica_id }}">Apri →</a>
      </li>
    {% endfor %}
    </ul>
  {% else %}
    <p class="empty" style="margin: 0;">Nessuna pratica ancora importata.</p>
  {% endif %}
</div>
""" + CODA

ESITO_HTML = TESTA + """
<p><a href="/">← Pratiche</a></p>
<h1>{{ titolo }}</h1>

<div style="margin-top: 20px;">
  {% if errore %}
    <div class="alert err">{{ errore }}</div>
  {% endif %}

  {% if importati is not none %}
    {% if importati %}
      <div class="alert ok">{{ importati|length }} moviment{{ 'o importato' if importati|length == 1 else 'i importati' }}</div>
    {% endif %}
    {% if scartati %}
      <div class="alert err">{{ scartati|length }} moviment{{ 'o scartato' if scartati|length == 1 else 'i scartati' }}</div>
    {% endif %}

    <div class="grid">
      <div class="card">
        <h3>Importati</h3>
        {% if importati %}
          <ul class="list">{% for m in importati %}<li><span class="chip">{{ m }}</span><span class="badge ok">Registrato</span></li>{% endfor %}</ul>
        {% else %}<p class="empty">Nessuno.</p>{% endif %}
      </div>
      <div class="card">
        <h3>Scartati</h3>
        {% if scartati %}
          <ul class="list">
          {% for s in scartati %}
            {# lo scarto può essere solo l'id, oppure (id, motivo) #}
            {% if s is string %}
              <li><span class="chip">{{ s }}</span><span class="badge err">Scartato</span></li>
            {% else %}
              <li><span class="chip">{{ s[0] }}</span><span class="muted">{{ s[1] }}</span></li>
            {% endif %}
          {% endfor %}
          </ul>
        {% else %}<p class="empty">Nessuno.</p>{% endif %}
      </div>
    </div>
  {% endif %}

  {% if pratiche_coinvolte %}
    <p style="margin-top: 20px;">
    {% for pratica_id in pratiche_coinvolte %}
      <a href="/pratica/{{ pratica_id }}"><strong>Apri la pratica {{ pratica_id }} →</strong></a><br>
    {% endfor %}
    </p>
  {% endif %}
</div>
""" + CODA

PRATICA_HTML = TESTA + """
<p><a href="/">← Pratiche</a></p>
<h1>Pratica {{ s.pratica_id }}</h1>
<p class="muted">
  {{ s.destinazione }} · IBAN virtuale <span class="chip">{{ s.iban_virtuale }}</span>
  · {{ s.partecipanti|length }} partecipant{{ 'e' if s.partecipanti|length == 1 else 'i' }}
</p>

{% set t = s.totali %}
<div class="kpis">
  <div class="card kpi"><div class="label">Totale pratica</div><div class="value">{{ euro(t.quota) }}</div></div>
  <div class="card kpi ok"><div class="label">Incassato</div><div class="value">{{ euro(t.incassato) }}</div></div>
  <div class="card kpi err"><div class="label">Residuo</div><div class="value">{{ euro(t.residuo) }}</div></div>
  <div class="card kpi">
    <div class="label">Avanzamento pagamenti</div>
    {% set perc = (t.incassato * 100 // t.quota) if t.quota else 0 %}
    <div class="value">{{ perc }}%</div>
    <div class="bar"><div style="width: {{ perc }}%"></div></div>
  </div>
</div>

<div class="section-title">Partecipanti</div>
{% for p in s.partecipanti %}
  <div class="card">
    <div class="p-head">
      <div>
        <h2>{{ p.nome }} <span class="muted" style="font-weight: 400;">· {{ p.partecipante_id }}</span></h2>
        <p class="services muted">
          {% for nome_servizio, prezzo in p.servizi %}{{ nome_servizio }} {{ euro(prezzo) }}{% if not loop.last %} + {% endif %}{% endfor %}
        </p>
      </div>
      <div class="p-sum">
        Quota <strong>{{ euro(p.quota) }}</strong><br>
        <span style="color: var(--ok);">Incassato <strong>{{ euro(p.incassato) }}</strong></span> ·
        <span style="color: var(--err);">Residuo <strong>{{ euro(p.residuo) }}</strong></span>
        {% set perc = (p.incassato * 100 // p.quota) if p.quota else 0 %}
        <div class="bar"><div style="width: {{ perc }}%"></div></div>
      </div>
    </div>

    <div class="table-wrap"><table>
      <tr><th>Rata</th><th>Scadenza</th><th class="num">Importo</th><th class="num">Incassato</th><th class="num">Residuo</th><th>Stato</th></tr>
      {% for r in p.rate %}
        <tr>
          <td>{{ r.numero }}</td>
          <td>{{ data_it(r.scadenza) }}</td>
          <td class="num">{{ euro(r.importo) }}</td>
          <td class="num">{{ euro(r.incassato) }}</td>
          <td class="num">{{ euro(r.residuo) }}</td>
          <td>""" + BADGE_RATA + """</td>
        </tr>
      {% endfor %}
      <tr class="total">
        <td colspan="2">Totale</td>
        <td class="num">{{ euro(p.quota) }}</td>
        <td class="num">{{ euro(p.incassato) }}</td>
        <td class="num">{{ euro(p.residuo) }}</td>
        <td></td>
      </tr>
    </table></div>

    <p class="sub-title">Movimenti attribuiti</p>
    {% if p.movimenti %}
      <div class="table-wrap"><table>
        <tr><th>ID movimento</th><th>Data</th><th class="num">Importo</th></tr>
        {% for movimento_id, data, importo in p.movimenti %}
          <tr><td><span class="chip">{{ movimento_id }}</span></td><td>{{ data_it(data) }}</td><td class="num">{{ euro(importo) }}</td></tr>
        {% endfor %}
      </table></div>
    {% else %}
      <p class="empty">Nessun movimento ricevuto.</p>
    {% endif %}
  </div>
{% endfor %}

<div class="section-title">Rate complessive della pratica</div>
<div class="card">
  <div class="table-wrap"><table style="margin-top: 0;">
    <tr><th>Rata</th><th>Scadenza</th><th class="num">Importo</th><th class="num">Incassato</th><th class="num">Residuo</th><th>Stato</th></tr>
    {% for r in t.rate %}
      <tr>
        <td>{{ r.numero }}</td>
        <td>{{ data_it(r.scadenza) }}</td>
        <td class="num">{{ euro(r.importo) }}</td>
        <td class="num">{{ euro(r.incassato) }}</td>
        <td class="num">{{ euro(r.residuo) }}</td>
        <td>""" + BADGE_RATA + """</td>
      </tr>
    {% endfor %}
    <tr class="total">
      <td colspan="2">Totale pratica</td>
      <td class="num">{{ euro(t.quota) }}</td>
      <td class="num">{{ euro(t.incassato) }}</td>
      <td class="num">{{ euro(t.residuo) }}</td>
      <td></td>
    </tr>
  </table></div>
</div>
""" + CODA


# ---------------------------------------------------------------------------
# Route
# ---------------------------------------------------------------------------

@app.route("/")
def home():
    conn = apri_db()
    try:
        pratiche = conn.execute(
            "SELECT pratica_id, destinazione FROM Pratica ORDER BY pratica_id"
        ).fetchall()
    finally:
        conn.close()
    return render_template_string(HOME_HTML, pratiche=pratiche)


@app.route("/importa-pratica", methods=["POST"])
def route_importa_pratica():
    file = request.files.get("file")
    if file is None or file.filename == "":
        return mostra_errore("Importazione prenotazione", "Nessun file selezionato.")

    try:
        dati = json.load(file)
    except ValueError:
        return mostra_errore("Importazione prenotazione", "Il file non è un JSON valido.")

    conn = apri_db()
    try:
        pratica_id = importa_pratica(conn, dati)
    except ValueError as errore:                 # es. pratica già importata
        return mostra_errore("Importazione prenotazione", str(errore),
                             pratiche_coinvolte=[dati.get("practice_id")])
    except (KeyError, sql.Error) as errore:      # JSON con struttura sbagliata o dati non validi
        return mostra_errore("Importazione prenotazione",
                             f"Dati non validi, nessuna modifica salvata ({errore}).")
    finally:
        conn.close()

    return redirect(f"/pratica/{pratica_id}")


@app.route("/importa-movimenti", methods=["POST"])
def route_importa_movimenti():
    file = request.files.get("file")
    if file is None or file.filename == "":
        return mostra_errore("Importazione movimenti", "Nessun file selezionato.")

    # Il file arriva come byte: lo trasformo in testo e poi in righe per il CSV
    # ("utf-8-sig" gestisce anche i CSV salvati da Excel)
    testo = file.read().decode("utf-8-sig")
    righe = list(csv.DictReader(testo.splitlines()))

    conn = apri_db()
    try:
        risultato = importa_movimenti(conn, righe)

        # Pratiche toccate dai movimenti importati, per mostrare il link
        pratiche_coinvolte = []
        for movimento_id in risultato["importati"]:
            riga = conn.execute("""
                SELECT p.pratica_id
                FROM Movimento m JOIN Partecipante p ON p.partecipante_id = m.partecipante_id
                WHERE m.movimento_id = ?
            """, (movimento_id,)).fetchone()
            if riga and riga[0] not in pratiche_coinvolte:
                pratiche_coinvolte.append(riga[0])
    except (KeyError, sql.Error) as errore:
        return mostra_errore("Importazione movimenti",
                             f"Dati non validi, nessuna modifica salvata ({errore}).")
    finally:
        conn.close()

    return render_template_string(
        ESITO_HTML,
        titolo="Importazione movimenti",
        errore=None,
        importati=risultato["importati"],
        scartati=risultato["scartati"],
        pratiche_coinvolte=pratiche_coinvolte,
    )


@app.route("/pratica/<pratica_id>")
def pagina_pratica(pratica_id):
    conn = apri_db()
    try:
        situazione = situazione_pratica(conn, pratica_id)
    except ValueError as errore:                 # pratica non trovata
        return mostra_errore("Pratica non trovata", str(errore)), 404
    finally:
        conn.close()

    return render_template_string(PRATICA_HTML, s=situazione)


def mostra_errore(titolo, messaggio, pratiche_coinvolte=None):
    return render_template_string(
        ESITO_HTML,
        titolo=titolo,
        errore=messaggio,
        importati=None,
        scartati=None,
        pratiche_coinvolte=[p for p in (pratiche_coinvolte or []) if p],
    )


if __name__ == "__main__":
    crea_tabelle()          # crea le tabelle se non esistono (i dati restano tra un riavvio e l'altro)
    app.run(debug=True)