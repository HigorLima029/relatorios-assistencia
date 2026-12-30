"""Dados inventados, para mostrar a tela sem chave e sem dado de cliente. Fica só na memória."""
from __future__ import annotations

import datetime as dt
import random

from .relogio import BRASILIA
from .store import Store
from .sync import Sincronizador

EMPRESAS = ["Plásticos Exemplo", "Embalagens Modelo", "Tampas Fictícias", "Injetados Teste", "Utilidades Demo", "Moldes Amostra"]
FILAS = ["Equipamento não localizado", "Default", "Falha Elétrica⚡", "Falha de Processo📋", "Falha em Outros❓"]
ETIQUETAS = ["ASSISTÊNCIA REMOTA", "SERVIÇO GARANTIA", "SERVIÇO DE ASSISTÊNCIA", "VENDA DE PEÇAS", "pendente cliente"]
TIPOS = ["GARANTIA", "ASSISTÊNCIA TÉCNICA", "ENTREGA TÉCNICA", "PREVENTIVA"]


def _z(quando: dt.datetime) -> str:
    return quando.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


class BlipDemo:
    def __init__(self, agora):
        s, self.tickets, self.msgs = random.Random(7), [], {}
        for n in range(90):
            chegou = agora - dt.timedelta(days=s.uniform(0, 60))
            chegou = chegou.replace(hour=s.randint(7, 17), minute=s.randint(0, 59))
            if chegou > agora or chegou.weekday() > 4:
                continue
            cliente, numero = f"c{s.randrange(len(EMPRESAS))}", 1000 + 2 * n
            aberto = (agora - chegou).days < 2 and s.random() < .5
            fim = chegou + dt.timedelta(minutes=s.randint(30, 300))
            aberto = aberto or fim > agora
            t = {"id": f"t{n}", "sequentialId": numero, "customerIdentity": f"{cliente}-{n}", "status": "Open" if aberto else "ClosedAttendant",
                 "team": s.choices(FILAS, [6, 5, 1, 2, 1])[0], "storageDate": _z(chegou), "openDate": _z(chegou + dt.timedelta(minutes=2)),
                 "closeDate": None if aberto else _z(fim), "tags": None if aberto else [s.choice(ETIQUETAS)]}
            self.tickets.append(t)
            hora, msgs, quem = chegou, [], "received"
            while hora < min(fim, agora) and (aberto or s.random() > .08):
                msgs.append({"id": f"m{n}-{len(msgs)}", "direction": quem, "date": _z(hora),
                             "metadata": {"#messageEmitter": "Human"} if quem == "sent" else {}})
                quem = "sent" if quem == "received" else "received"
                hora += dt.timedelta(minutes=s.randint(2, 25) if quem == "sent" else s.randint(5, 90))
            self.msgs[t["id"]] = msgs

    def atendimentos(self, inicio, fim):
        return iter(self.tickets)

    def mensagens(self, ticket_id):
        return self.msgs[ticket_id]

    def contato(self, identidade):
        i = int(identidade[1])
        return {"extras": {"Nome Empresa": EMPRESAS[i], "Cnpj": f"{i + 1:02d}0000000001{i + 10:02d}"}}


class AuvoDemo:
    def __init__(self, agora):
        s = random.Random(11)
        self.tarefas = []
        for n in range(70):
            data, i = agora + dt.timedelta(days=s.uniform(-60, 10)), s.randrange(len(EMPRESAS))
            feito = data < agora and s.random() < .9
            self.tarefas.append({"taskID": 5000 + n, "taskDate": data.strftime("%Y-%m-%dT%H:00:00"), "taskTypeDescription": s.choice(TIPOS),
                                 "userToName": f"Técnico {s.randint(1, 4)}", "customerId": i + 1, "customerDescription": EMPRESAS[i],
                                 "orientation": "Verificar a máquina (texto inventado)", "report": "Serviço feito (texto inventado)" if feito else "",
                                 "pendency": "", "finished": feito, "taskUrl": ""})

    def iter_tasks(self, inicio, fim):
        return iter(self.tarefas)

    def get_customer(self, cid):
        return {"cpfCnpj": f"{cid:02d}0000000001{cid + 9:02d}"}


def criar_demo() -> Sincronizador:
    agora = dt.datetime.now(BRASILIA)
    return Sincronizador(Store(":memory:"), BlipDemo(agora), AuvoDemo(agora))
