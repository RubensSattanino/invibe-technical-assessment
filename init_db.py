import sqlite3 as sql

query = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS Pratica (
    pratica_id TEXT PRIMARY KEY,
    iban_virtuale TEXT NOT NULL UNIQUE,
    destinazione TEXT NOT NULL,
    data_inizio TEXT NOT NULL,
    data_fine TEXT NOT NULL,
    CHECK (data_fine >= data_inizio)
);

CREATE TABLE IF NOT EXISTS Rata (
    pratica_id TEXT NOT NULL,
    numero_rata INTEGER NOT NULL CHECK (numero_rata > 0),
    percentuale INTEGER NOT NULL CHECK (percentuale BETWEEN 1 AND 100),
    data_scadenza TEXT NOT NULL,
    PRIMARY KEY (pratica_id, numero_rata),
    FOREIGN KEY (pratica_id) REFERENCES Pratica(pratica_id)
);

CREATE TABLE IF NOT EXISTS Partecipante (
    partecipante_id TEXT PRIMARY KEY,
    pratica_id TEXT NOT NULL,
    nome TEXT NOT NULL,
    cognome TEXT NOT NULL,
    FOREIGN KEY (pratica_id) REFERENCES Pratica(pratica_id)
);

CREATE TABLE IF NOT EXISTS Servizio (
    partecipante_id TEXT NOT NULL,
    codice_servizio TEXT NOT NULL,
    nome_servizio TEXT NOT NULL,
    prezzo_cent INTEGER NOT NULL CHECK (prezzo_cent >= 0),
    PRIMARY KEY (partecipante_id, codice_servizio),
    FOREIGN KEY (partecipante_id) REFERENCES Partecipante(partecipante_id)
);

CREATE TABLE IF NOT EXISTS RataPartecipante (
    partecipante_id TEXT NOT NULL,
    pratica_id TEXT NOT NULL,
    numero_rata INTEGER NOT NULL,
    rata_cent INTEGER NOT NULL CHECK (rata_cent >= 0),
    PRIMARY KEY (partecipante_id, numero_rata),
    FOREIGN KEY (partecipante_id) REFERENCES Partecipante(partecipante_id),
    FOREIGN KEY (pratica_id, numero_rata) REFERENCES Rata(pratica_id, numero_rata)
);

CREATE TABLE IF NOT EXISTS Movimento (
    movimento_id TEXT PRIMARY KEY,
    data_movimento TEXT NOT NULL,
    iban_virtuale TEXT NOT NULL,
    importo_cent INTEGER NOT NULL CHECK (importo_cent > 0),
    causale TEXT NOT NULL,
    partecipante_id TEXT NOT NULL,
    FOREIGN KEY (partecipante_id) REFERENCES Partecipante(partecipante_id),
    FOREIGN KEY (iban_virtuale) REFERENCES Pratica(iban_virtuale)
);

CREATE TABLE IF NOT EXISTS Imputazione (
    movimento_id TEXT NOT NULL,
    partecipante_id TEXT NOT NULL,
    numero_rata INTEGER NOT NULL,
    importo_cent INTEGER NOT NULL CHECK (importo_cent > 0),
    PRIMARY KEY (movimento_id, partecipante_id, numero_rata),
    FOREIGN KEY (movimento_id) REFERENCES Movimento(movimento_id),
    FOREIGN KEY (partecipante_id, numero_rata) REFERENCES RataPartecipante(partecipante_id, numero_rata)
);

CREATE TABLE IF NOT EXISTS Utente (
    utente_id INTEGER PRIMARY KEY,
    nome TEXT NOT NULL,
    cognome TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    ruolo TEXT NOT NULL CHECK (ruolo IN ('admin', 'operatore'))
);
"""


def crea_tabelle():
    """Crea il database e le tabelle, se non esistono già."""
    conn = sql.connect('invibe.db')
    conn.executescript(query)
    conn.commit()
    conn.close()

