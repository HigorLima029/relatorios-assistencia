"""Banco local (SQLite). Guarda o mínimo: do cliente, só empresa e CNPJ; das mensagens, só a hora e o
lado (cliente ou equipe). Texto de conversa, telefone, nome de contato e de atendente não são gravados."""
from __future__ import annotations

import json
import re
import sqlite3
import threading

ESQUEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    id TEXT PRIMARY KEY, numero INTEGER, pai INTEGER, cliente TEXT, status TEXT, fila TEXT,
    chegou TEXT, assumiu TEXT, fechou TEXT, etiquetas TEXT
);
CREATE TABLE IF NOT EXISTS clientes (id TEXT PRIMARY KEY, empresa TEXT, cnpj TEXT);
CREATE TABLE IF NOT EXISTS mensagens (cliente TEXT, id TEXT, hora TEXT, lado TEXT, PRIMARY KEY (cliente, id));
CREATE TABLE IF NOT EXISTS mensagens_lidas (ticket TEXT PRIMARY KEY, estado TEXT);
CREATE TABLE IF NOT EXISTS servicos (
    id INTEGER PRIMARY KEY, data TEXT, tipo TEXT, tecnico TEXT, cliente_id INTEGER, cliente TEXT,
    orientacao TEXT, relato TEXT, pendencia TEXT, concluido INTEGER, link TEXT
);
CREATE INDEX IF NOT EXISTS ix_servicos_data ON servicos(data);
CREATE TABLE IF NOT EXISTS auvo_clientes (id INTEGER PRIMARY KEY, cnpj TEXT);
CREATE TABLE IF NOT EXISTS meta (chave TEXT PRIMARY KEY, valor TEXT);
"""


def so_cnpj(valor) -> str:
    """Os 14 números do CNPJ, ou '' se não for um."""
    numeros = re.sub(r"\D", "", str(valor or ""))
    return numeros if len(numeros) == 14 and len(set(numeros)) > 1 else ""


class Store:
    def __init__(self, caminho: str):
        self.db = sqlite3.connect(caminho, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        with self.lock, self.db:
            self.db.executescript(ESQUEMA)

    def rodar(self, sql: str, linhas) -> None:
        with self.lock, self.db:
            self.db.executemany(sql, linhas)

    def ler(self, sql: str, args=()) -> list[dict]:
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, args)]

    def meta(self, chave: str) -> str:
        r = self.ler("SELECT valor FROM meta WHERE chave=?", (chave,))
        return r[0]["valor"] or "" if r else ""

    def gravar_meta(self, chave: str, valor: str) -> None:
        self.rodar("INSERT OR REPLACE INTO meta VALUES (?,?)", [(chave, valor)])

    def gravar_tickets(self, itens: list[dict]) -> None:
        def linha(t):
            etiquetas = t.get("tags")
            fechou = t.get("closeDate")
            if not fechou and str(t.get("status") or "").startswith(("Closed", "Transferred")):
                fechou = t.get("statusDate") or t["storageDate"]  # encerrado sem a hora: não pode parecer aberto
            return (t["id"], t.get("sequentialId"), t.get("parentSequentialId"), t.get("customerIdentity"),
                    t.get("status"), t.get("team"), t.get("storageDate"), t.get("openDate"), fechou,
                    json.dumps(etiquetas, ensure_ascii=False) if etiquetas else None)
        cols = ("numero", "pai", "cliente", "status", "fila", "chegou", "assumiu", "fechou", "etiquetas")
        # uma lista pode trazer menos campos que a outra: vazio não apaga o que já se sabia
        self.rodar(f"INSERT INTO tickets (id,{','.join(cols)}) VALUES ({','.join('?' * 10)}) ON CONFLICT(id) DO UPDATE SET "
                   + ",".join(f"{c}=COALESCE(excluded.{c},{c})" for c in cols),
                   [linha(t) for t in itens if t.get("id") and t.get("storageDate")])

    def close(self) -> None:
        self.db.close()
