import datetime as dt
import io

import pytest
from openpyxl import load_workbook

from app.auvo import AuvoClient, AuvoError
from app.blip import BlipClient, BlipError
from app.excel import planilha
from app.relogio import BRASILIA
from app.resumo import montar
from app.store import Store, so_cnpj
from app.sync import Sincronizador

AGORA = dt.datetime(2026, 12, 29, 14, 0, tzinfo=BRASILIA)  # terça
CNPJ = "11222333000181"


def h(dia, hora, minuto=0, mes=12):
    return dt.datetime(2026, mes, dia, hora, minuto, tzinfo=BRASILIA).astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.120Z")


def ticket(n, chegou, fechou=None, **k):
    return {"id": f"t{n}", "sequentialId": n, "customerIdentity": k.pop("cliente", f"c{n}@tunnel"), "storageDate": chegou, "openDate": chegou,
            "closeDate": fechou, "status": "ClosedAttendant" if fechou else "Open", "team": "Default", "tags": ["PEÇAS"] if fechou else None, **k}


def msg(i, quem, hora, emissor="Human"):
    return {"id": i, "direction": quem, "date": hora, "content": "TEXTO SECRETO", "metadata": {"#messageEmitter": emissor} if quem == "sent" and emissor else {}}


class Blip:
    def __init__(self, tickets, msgs=None):
        self.tickets, self.msgs, self.lidos = tickets, msgs or {}, []

    def atendimentos(self, inicio, fim):
        self.inicio = inicio
        return iter(self.tickets)

    def mensagens(self, tid):
        self.lidos.append(tid)
        return self.msgs.get(tid, [])

    def contato(self, c):
        return {"name": "Fulano", "extras": {"Cnpj": "11.222.333/0001-81", "Nome Empresa": "=Empresa X", "telefone": "11999998888"}}


class Auvo:
    def iter_tasks(self, inicio, fim):
        base = {"taskTypeDescription": "GARANTIA", "userToName": "Tec", "customerId": 9, "customerDescription": "Empresa X", "finished": True}
        yield {**base, "taskID": 1, "taskDate": "2026-12-28T09:00:00"}
        yield {**base, "taskID": 2, "taskDate": "2026-11-01T09:00:00"}

    def get_customer(self, i):
        return {"cpfCnpj": "11.222.333/0001-81"}


def fazer(blip, auvo=None, store=None):
    s = Sincronizador(store or Store(":memory:"), blip, auvo, agora=lambda: AGORA)
    assert s.rodar()
    return s


def rel(s, **k):
    return montar(s.store, dt.date(2026, 10, 1), dt.date(2026, 12, 29), agora=AGORA, **k)


def test_orcamento_nao_conta_e_robo_nao_e_retorno():
    s = fazer(Blip([ticket(1, h(28, 9), h(28, 15, 5))],
                   {"t1": [msg("a", "received", h(28, 9)), msg("b", "sent", h(28, 9, 1), "Bot"), msg("c", "sent", h(28, 9, 10)), msg("d", "sent", h(28, 15))]}))
    a, = rel(s)["atendimentos"]
    assert (a["retorno"], a["maior_espera"], a["situacao"], a["conferir"]) == (600, 600, "Encerrado", [])


def test_transferencia_e_um_atendimento_so():
    b = Blip([ticket(1, h(28, 9), h(28, 10), status="Transferred", tags=None, cliente="c"),
              ticket(2, h(28, 10), h(28, 11), parentSequentialId=1, team="DIRECT_TRANSFER", cliente="c")],
             {"t2": [msg("a", "sent", h(28, 9, 5)), msg("b", "received", h(28, 10, 30)), msg("c", "sent", h(28, 10, 40))]})
    r = rel(fazer(b))
    a, = r["atendimentos"]
    assert r["numeros"]["atendimentos"] == 1 and a["fila"] == "Default" and a["retorno"] == 300 and a["maior_espera"] == 600
    assert a["etiquetas"] == ["PEÇAS"]


def test_sem_resposta_e_sem_dados_nao_entram_nos_tempos():
    r = rel(fazer(Blip([ticket(1, h(28, 9), h(28, 10)), ticket(2, h(5, 9, mes=10), h(5, 10, mes=10))], {"t1": [msg("a", "received", h(28, 9))]})))
    novo, velho = r["atendimentos"]
    assert "sem resposta registrada" in novo["conferir"][0] and novo["retorno"] is None
    assert velho["situacao"] == "Encerrado" and velho["sem_dados"] and velho["conferir"] == []  # encerrado, mesmo sem as mensagens
    assert r["numeros"]["retorno"] is None and r["numeros"]["conferir"] == 1 and r["numeros"]["sem_dados"] == 1


def test_abertos():
    r = rel(fazer(Blip([ticket(1, h(29, 13)), ticket(2, h(29, 13)), ticket(3, h(14, 9))],
                       {"t1": [msg("a", "received", h(29, 13))], "t2": [msg("b", "sent", h(29, 13, 5))], "t3": [msg("c", "sent", h(14, 9, 5))]})))
    por = {a["numero"]: a for a in r["atendimentos"]}
    assert por[1]["situacao"] == "Esperando retorno" and por[1]["maior_espera"] == 3600 and por[1]["retorno"] is None
    assert por[2]["situacao"] == "Em andamento" and por[2]["conferir"] == []
    assert "aberto há mais" in por[3]["conferir"][0]
    assert r["numeros"]["abertos"] == 3 and r["numeros"]["esperando"] == 1


def test_encerrado_sem_hora_nao_parece_aberto():
    r = rel(fazer(Blip([ticket(1, h(5, 9, mes=10), status="ClosedAttendant")])))
    assert r["numeros"]["abertos"] == 0


def test_vezes_por_cliente_junta_nomes_diferentes():
    class Nomes(Blip):
        def contato(self, c):
            return {"extras": {"a": {"Cnpj": CNPJ, "Nome Empresa": "Plásticos X"}, "b": {"Cnpj": CNPJ, "Nome Empresa": "PLASTICOS X LTDA"},
                               "c": {"Nome Empresa": "plasticos x"}, "d": {"Nome Empresa": "Outra"}, "e": {}, "f": {}}[c]}
    r = rel(fazer(Nomes([ticket(i, h(28, 9, i), h(28, 10), cliente=c) for i, c in enumerate("aabcdef")])))
    assert {a["numero"]: a["vezes"] for a in r["atendimentos"]} == {0: 4, 1: 4, 2: 4, 3: 4, 4: 1, 5: None, 6: None}
    assert {a["cliente"] for a in r["atendimentos"] if a["vezes"] == 4} == {"Plásticos X"}


def test_auvo_liga_pelo_cnpj():
    r = rel(fazer(Blip([ticket(1, h(28, 9), h(28, 10))]), Auvo()))
    a, = r["atendimentos"]
    assert a["cnpj"] == CNPJ and [s["id"] for s in a["servicos"]] == [1]
    assert r["ligacao"] == {"blip_sem_cnpj": 0, "empresas_blip": 1, "empresas_auvo": 1, "em_comum": 1}
    dias = {d["dia"]: (d["blip"], d["auvo"]) for d in r["por_dia"]}
    assert dias["2026-12-28"] == (1, 1) and dias["2026-11-01"] == (0, 1) and dias["2026-12-27"] == (0, 0)
    assert r["numeros"]["servicos"] == 2 and r["servicos_por_tipo"] == [{"nome": "GARANTIA", "total": 2}]


def test_nao_guarda_texto_nem_dados_pessoais():
    s = fazer(Blip([ticket(1, h(28, 9), h(28, 10), agentIdentity="joao@x")], {"t1": [msg("a", "received", h(28, 9))]}))
    tudo = "\n".join(s.store.db.iterdump())
    assert not any(x in tudo for x in ("SECRETO", "Fulano", "99999", "joao"))


def test_mensagens_ficam_e_so_rele_o_que_mudou():
    b = Blip([ticket(1, h(28, 9), h(28, 10)), ticket(2, h(29, 9))], {"t1": [msg("a", "sent", h(28, 9, 5))]})
    s = fazer(b)
    b.lidos, b.msgs = [], {}
    b.tickets = [{"id": "t1", "storageDate": h(28, 9)}]  # lista com menos campos não apaga
    s.rodar()
    assert b.lidos == ["t2"] and (AGORA.date() - b.inicio).days == 35
    a = [x for x in rel(s)["atendimentos"] if x["numero"] == 1][0]
    assert a["retorno"] == 300 and a["etiquetas"] == ["PEÇAS"]


def test_um_fora_do_ar_nao_atrapalha_o_outro():
    class Quebrado:
        def atendimentos(self, *a):
            raise BlipError("fora")
    s = fazer(Quebrado(), Auvo())
    assert s.situacao()["blip"]["erro"] == "fora" and s.situacao()["auvo"]["ultima"] and rel(s)["numeros"]["servicos"] == 2


def test_auvo_em_blocos_e_cliente_apagado():
    class Grande(Auvo):
        blocos = []

        def iter_tasks(self, inicio, fim):
            self.blocos.append((inicio, fim))
            return (t for t in super().iter_tasks(inicio, fim) if inicio <= t["taskDate"][:10] <= fim)

        def get_customer(self, i):
            raise AuvoError("/customers/9: HTTP 404 x")
    s = fazer(None, Grande())
    b = Grande.blocos
    assert len(b) == 8 and b[0][1] == "2027-01-28" and b[-1][0] == "2026-07-02"
    assert all(dt.date.fromisoformat(novo[0]) - dt.date.fromisoformat(velho[1]) == dt.timedelta(days=1) for novo, velho in zip(b, b[1:]))
    assert s.situacao()["auvo"]["erro"] is None and rel(s)["numeros"]["servicos"] == 2


def test_auvo_404_e_periodo_vazio_mas_outro_erro_aparece():
    codigo = [404]

    def rede(metodo, url, cabecalhos, corpo):
        return (200, '{"result": {"accessToken": "t"}}') if url.endswith("/login") else (codigo[0], "")
    s = fazer(None, AuvoClient("k", "t", transport=rede))
    assert s.situacao()["auvo"]["erro"] is None and s.situacao()["auvo"]["ultima"]
    codigo[0] = 500
    s.rodar()
    assert "HTTP 500" in s.situacao()["auvo"]["erro"]


def test_filtro_de_tipo_e_de_empresa():
    class Dois(Auvo):
        def iter_tasks(self, inicio, fim):
            base = {"userToName": "Tec", "finished": True, "taskDate": "2026-12-28T09:00:00"}
            yield {**base, "taskID": 1, "taskTypeDescription": "GARANTIA", "customerId": 9, "customerDescription": "Razão Social Diferente"}
            yield {**base, "taskID": 2, "taskTypeDescription": "ATIVIDADE INTERNA", "customerId": 0, "customerDescription": "Chen Hsong"}
    s = fazer(Blip([ticket(1, h(28, 9), h(28, 10))]), Dois())
    ids = lambda r: [x["id"] for x in r["servicos"]]
    assert ids(rel(s, tipo="sem_interna")) == [1] and ids(rel(s, tipo="ATIVIDADE INTERNA")) == [2]
    r = rel(s, tipo="ATIVIDADE INTERNA")
    assert r["opcoes"]["tipos"] == ["ATIVIDADE INTERNA", "GARANTIA"] and r["atendimentos"][0]["servicos"]
    for nome in ("empresa x", "RAZAO social"):  # nome do Blip ou do Auvo: vêm os dois, pelo CNPJ
        r = rel(s, empresa=nome)
        assert len(r["atendimentos"]) == 1 and ids(r) == [1]
    r = rel(s, empresa="chen")
    assert r["atendimentos"] == [] and ids(r) == [2]


def test_filtros_e_excel():
    s = fazer(Blip([ticket(1, h(28, 9), h(28, 10)), ticket(2, h(28, 9), h(28, 10), team="Elétrica", tags=["B"])]), Auvo())
    assert [a["numero"] for a in rel(s, fila="Elétrica")["atendimentos"]] == [2]
    assert [a["numero"] for a in rel(s, etiqueta="PEÇAS")["atendimentos"]] == [1]
    wb = load_workbook(io.BytesIO(planilha(rel(s))))
    assert wb.sheetnames == ["Painel", "Atendimentos Blip", "Serviços Auvo", "Dados dos gráficos"]
    assert wb.active.title == "Painel" and len(wb["Painel"]._charts) == 5
    vazio = load_workbook(io.BytesIO(planilha(rel(s, empresa="não existe", tipo="sem_interna"))))  # sem nada, não quebra
    assert len(vazio["Painel"]._charts) == 1 and "Empresa: não existe" in vazio["Painel"]["B4"].value
    c = wb["Atendimentos Blip"]["D2"]
    assert c.value == "=Empresa X" and c.data_type == "s"


def test_cliente_blip_so_le_e_pagina():
    pedidos = []

    def enviar(url, chave, corpo):
        pedidos.append((chave, corpo))
        pulo = int(corpo["uri"].split("$skip=")[1].split("&")[0])
        return {"status": "success", "resource": {"items": [{"id": str(i)} for i in range(pulo, min(pulo + 100, 130))]}}
    c = BlipClient("abc", "u", enviar)
    assert len(c.mensagens("t")) == 130
    assert {p[1]["method"] for p in pedidos} == {"get"} and pedidos[0][0] == "Key abc"
    with pytest.raises(BlipError):
        BlipClient("k", "u", lambda *a: {"status": "failure", "reason": {"code": 1, "description": "x"}}).get("/x")


def test_link_so_abre_com_o_codigo(monkeypatch):
    from fastapi.testclient import TestClient
    from app import main
    from app.demo import criar_demo
    monkeypatch.setattr(main.app.state, "sync", criar_demo(), raising=False)
    fora = "https://abc-def.trycloudflare.com"
    with TestClient(main.app, base_url=fora, follow_redirects=False) as c:
        assert c.get("/api/situacao").status_code == 403 and c.get("/?acesso=").status_code == 403  # sem --link
        monkeypatch.setenv("CODIGO_LINK", "segredo")
        assert c.get("/api/situacao").status_code == 403 and c.get("/?acesso=errado").status_code == 403
        assert c.get("/api/situacao", headers={"Host": "localhost", "CF-Connecting-IP": "1.2.3.4"}).status_code == 403
        r = c.get("/?acesso=segredo")
        assert r.status_code == 303 and r.headers["location"] == "/" and "HttpOnly" in r.headers["set-cookie"]
        assert c.get("/api/situacao").status_code == 200
        assert TestClient(main.app, base_url="https://outro.com").get("/").status_code == 400


def test_so_cnpj():
    assert so_cnpj("11.222.333/0001-81") == CNPJ and so_cnpj("123") == "" and so_cnpj("0" * 14) == ""


def test_api(monkeypatch):
    from fastapi.testclient import TestClient
    from app import main
    from app.demo import criar_demo
    monkeypatch.setattr(main.app.state, "sync", criar_demo(), raising=False)
    main.app.state.sync.rodar()
    with TestClient(main.app) as c:
        hoje = dt.date.today()
        q = f"inicio={hoje - dt.timedelta(days=30)}&fim={hoje}"
        assert c.get(f"/api/relatorio?{q}").json()["numeros"]["atendimentos"] > 5
        assert c.get(f"/api/excel?{q}").content[:2] == b"PK"
        assert c.get(f"/api/relatorio?inicio={hoje}&fim=2020-01-01").status_code == 422
        assert c.post("/api/sincronizar").status_code == 403
        assert c.post("/api/sincronizar", headers={"X-Requested-With": "relatorios"}).status_code == 202
        assert c.get("/api/situacao", headers={"Host": "mal.com"}).status_code == 400
