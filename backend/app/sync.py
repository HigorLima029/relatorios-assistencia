"""Traz os dados do Blip e do Auvo para o banco local. Um sistema fora do ar não atrapalha o outro.

O Blip só entrega as mensagens de um atendimento até um mês depois de ele ser criado. Por isso a
sincronização precisa rodar com frequência: mensagem que não foi lida a tempo não volta mais.
"""
from __future__ import annotations

import datetime as dt
import logging
import threading

from .auvo import AuvoError
from .blip import quando
from .relogio import BRASILIA, CLIENTE, EQUIPE
from .store import so_cnpj

log = logging.getLogger("sync")
PRIMEIRA_VEZ = 180     # dias buscados na primeira sincronização
DEPOIS = 35            # dias buscados nas seguintes
MES_DO_BLIP = 31
AUVO_FUTURO = 30       # serviços já agendados
CLIENTES_POR_VEZ = 300


def _texto(v) -> str:
    return "" if v is None else str(v).strip()


def lado(msg: dict, assumiu: str | None) -> str | None:
    """De quem é a mensagem. None = robô, que não vale como retorno da equipe."""
    if msg.get("direction") == "received":
        return CLIENTE
    emissor = _texto((msg.get("metadata") or {}).get("#messageEmitter")).lower()
    if emissor:
        return EQUIPE if emissor == "human" else None
    return EQUIPE if assumiu and quando(msg["date"]) >= quando(assumiu) else None


class Sincronizador:
    def __init__(self, store, blip=None, auvo=None, agora=lambda: dt.datetime.now(BRASILIA)):
        self.store, self.blip, self.auvo, self.agora = store, blip, auvo, agora
        self._rodando = threading.Lock()
        self._buscando: set[str] = set()

    def rodar(self) -> bool:
        """False se já havia uma sincronização em andamento."""
        if not self._rodando.acquire(blocking=False):
            return False
        try:
            # os dois ao mesmo tempo: um não espera o outro
            partes = [threading.Thread(target=self._uma, args=a, daemon=True) for a in
                      (("blip", self._blip), ("auvo", self._auvo)) if getattr(self, a[0]) is not None]
            for p in partes:
                p.start()
            for p in partes:
                p.join()
            return True
        finally:
            self._rodando.release()

    def _uma(self, nome: str, funcao) -> None:
        self._buscando.add(nome)
        try:
            funcao()
            self.store.gravar_meta(f"{nome}_ok", self.agora().isoformat())
            self.store.gravar_meta(f"{nome}_erro", "")
        except Exception as e:  # rede, chave, resposta estranha: registra e segue
            log.warning("%s: %s", nome, e)
            self.store.gravar_meta(f"{nome}_erro", str(e)[:300] or type(e).__name__)
        finally:
            self._buscando.discard(nome)

    def _inicio(self, nome: str) -> dt.date:
        dias = DEPOIS if self.store.meta(f"{nome}_ok") else PRIMEIRA_VEZ
        ultima = self.store.meta(f"{nome}_ok")
        if ultima:  # ficou muito tempo desligado: busca desde a última vez
            dias = max(dias, (self.agora() - dt.datetime.fromisoformat(ultima)).days + DEPOIS)
        return self.agora().date() - dt.timedelta(days=dias)

    def _blip(self) -> None:
        self.store.gravar_tickets(list(self.blip.atendimentos(self._inicio("blip"), self.agora().date())))
        # `mensagens_lidas` diz com que estado o atendimento foi lido: mudou de estado ou está aberto, lê de novo
        recentes = self.store.ler(
            "SELECT t.*, m.estado FROM tickets t LEFT JOIN mensagens_lidas m ON m.ticket=t.id ORDER BY t.chegou DESC")
        limite = self.agora() - dt.timedelta(days=MES_DO_BLIP)
        for t in recentes:
            if quando(t["chegou"]) < limite or (t["fechou"] and t["estado"] == t["status"]):
                continue
            linhas = []
            for m in self.blip.mensagens(t["id"]):
                if m.get("date") and (quem := lado(m, t["assumiu"])):
                    linhas.append((t["cliente"], m["id"], m["date"], quem))
            self.store.rodar("INSERT OR REPLACE INTO mensagens VALUES (?,?,?,?)", linhas)
            self.store.rodar("INSERT OR REPLACE INTO mensagens_lidas VALUES (?,?)", [(t["id"], t["status"])])
        novos = self.store.ler("SELECT DISTINCT cliente FROM tickets WHERE cliente IS NOT NULL "
                               "AND cliente NOT IN (SELECT id FROM clientes WHERE cnpj != '')")
        for c in novos:
            extras = self.blip.contato(c["cliente"]).get("extras") or {}
            campos = {k.lower(): v for k, v in extras.items()}
            self.store.rodar("INSERT OR REPLACE INTO clientes VALUES (?,?,?)",
                             [(c["cliente"], _texto(campos.get("nome empresa")), so_cnpj(campos.get("cnpj")))])

    def _auvo(self) -> None:
        inicio, fim = self._inicio("auvo"), self.agora().date() + dt.timedelta(days=AUVO_FUTURO)
        # em blocos de 30 dias, do mais novo para o mais antigo: a tela já mostra o que chegou
        while fim >= inicio:
            comeco = max(inicio, fim - dt.timedelta(days=29))
            self._servicos(comeco, fim)
            fim = comeco - dt.timedelta(days=1)
            self._cnpjs()

    def _servicos(self, inicio: dt.date, fim: dt.date) -> None:
        self.store.rodar(
            "INSERT OR REPLACE INTO servicos VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            [(int(t["taskID"]), _texto(t.get("taskDate")), _texto(t.get("taskTypeDescription")) or "Sem tipo",
              _texto(t.get("userToName")), t.get("customerId"), _texto(t.get("customerDescription")),
              _texto(t.get("orientation")), _texto(t.get("report")), _texto(t.get("pendency")),
              1 if t.get("finished") else 0, _texto(t.get("taskUrl")))
             for t in self.auvo.iter_tasks(inicio.isoformat(), fim.isoformat())])

    def _cnpjs(self) -> None:
        faltam = self.store.ler("SELECT DISTINCT cliente_id AS id FROM servicos WHERE cliente_id > 0 "
                                "AND cliente_id NOT IN (SELECT id FROM auvo_clientes) LIMIT ?", (CLIENTES_POR_VEZ,))
        for c in faltam:
            try:
                cadastro = self.auvo.get_customer(c["id"])
            except AuvoError as e:
                if "HTTP 404" not in str(e):
                    raise
                cadastro = {}  # cliente apagado no Auvo: fica sem CNPJ e não atrapalha os outros
            valor = next((v for k, v in cadastro.items() if "cnpj" in k.lower()), "")
            self.store.rodar("INSERT OR REPLACE INTO auvo_clientes VALUES (?,?)", [(c["id"], so_cnpj(valor))])

    def situacao(self) -> dict:
        def um(nome, cliente):
            return {"configurado": cliente is not None, "buscando": nome in self._buscando, "ultima": self.store.meta(f"{nome}_ok") or None,
                    "erro": self.store.meta(f"{nome}_erro") or None}
        return {"rodando": self._rodando.locked(), "blip": um("blip", self.blip), "auvo": um("auvo", self.auvo)}
