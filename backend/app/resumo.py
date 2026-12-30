"""O relatório: junta as partes de cada atendimento, calcula as esperas e liga com o Auvo pelo CNPJ."""
from __future__ import annotations

import collections
import datetime as dt
import json
import re
import statistics
import unicodedata

from .blip import quando
from .relogio import BRASILIA, esperas, expediente
from .sync import MES_DO_BLIP

DIA_DE_TRABALHO = 9 * 3600  # 8h às 17h
ESPERA_LONGA = DIA_DE_TRABALHO
ABERTO_ESQUECIDO = 5 * DIA_DE_TRABALHO
SERVICO_DEPOIS = 30  # dias depois do atendimento em que um serviço da mesma empresa é mostrado
DIRETA = "DIRECT_TRANSFER"
SEM_INTERNA = "sem_interna"  # opção do filtro de tipo: tudo, menos atividade interna
SEM_ETIQUETA = "Sem etiqueta"


def _cadeias(tickets: list[dict]) -> list[list[dict]]:
    """Transferência fecha um ticket e abre outro: aqui os dois voltam a ser um atendimento só."""
    por_numero = {t["numero"]: t for t in tickets if t["numero"] is not None}
    grupos = collections.defaultdict(list)
    for t in tickets:
        raiz, vistos = t, set()
        while raiz["pai"] in por_numero and raiz["numero"] not in vistos:
            vistos.add(raiz["numero"])
            raiz = por_numero[raiz["pai"]]
        grupos[raiz["id"]].append(t)
    return [sorted(g, key=lambda t: t["chegou"]) for g in grupos.values()]


def _atendimento(partes, mensagens, clientes, lidas, agora) -> dict:
    primeiro, ultimo = partes[0], partes[-1]
    chegou = quando(primeiro["chegou"])
    # transferido sem a parte seguinte (ainda não veio na lista): não está aberto nem dá para dizer mais
    fechou = quando(ultimo["fechou"]) if ultimo["fechou"] else None
    conversa = [(h, q) for h, q in mensagens.get(primeiro["cliente"], []) if chegou <= h <= (fechou or agora)]
    contas = esperas(chegou, conversa, agora=None if fechou else agora)
    teve_retorno = any(q == "equipe" for _, q in conversa)
    leu = any(t["id"] in lidas for t in partes)
    esperando = not fechou and (not conversa or max(conversa)[1] == "cliente")
    motivos = []
    if not leu:
        situacao = "Encerrado" if fechou else "Em aberto"  # sem as mensagens não dá para saber de quem é a vez
        contas = []
    elif not fechou:
        situacao = "Esperando retorno" if esperando else "Em andamento"
        if expediente(chegou, agora) > ABERTO_ESQUECIDO:
            motivos.append("aberto há mais de 5 dias de trabalho")
    else:
        situacao = "Encerrado"
        if not teve_retorno:
            motivos.append("sem resposta registrada no Blip (pode ter sido por telefone)")
            contas = []
    if contas and max(contas) > ESPERA_LONGA:
        motivos.append("espera de mais de um dia de trabalho")
    cliente = clientes.get(primeiro["cliente"]) or {}
    etiquetas = list(dict.fromkeys(e for t in partes for e in json.loads(t["etiquetas"] or "[]")))
    filas = [t["fila"] for t in partes if t["fila"] and t["fila"] != DIRETA]
    return {
        "numero": primeiro["numero"], "chegou": chegou.isoformat(), "fechou": fechou.isoformat() if fechou else None,
        "empresa": cliente.get("empresa") or "", "cnpj": cliente.get("cnpj") or "",
        "fila": filas[0] if filas else "Transferência direta", "etiquetas": etiquetas,
        "situacao": situacao, "sem_dados": not leu, "conferir": motivos,
        "retorno": contas[0] if contas and teve_retorno else None,
        "maior_espera": max(contas) if contas else None,
    }


def _mediana(valores):
    valores = [v for v in valores if v is not None]
    return statistics.median(valores) if valores else None


def _contar(valores) -> list[dict]:
    return [{"nome": n, "total": q} for n, q in sorted(collections.Counter(valores).items(), key=lambda x: (-x[1], x[0]))]


def _nome_simples(nome: str) -> str:
    sem_acento = "".join(c for c in unicodedata.normalize("NFKD", nome.lower()) if not unicodedata.combining(c))
    return " ".join(re.findall(r"[a-z0-9]+", sem_acento))


def _por_cliente(lista: list[dict]) -> None:
    """Marca quantas vezes cada empresa chamou. O CNPJ manda, porque o nome vem escrito de vários jeitos;
    quem está sem CNPJ entra na empresa de mesmo nome."""
    cnpj_do_nome = {_nome_simples(a["empresa"]): a["cnpj"] for a in lista if a["cnpj"] and a["empresa"]}
    grupos = collections.defaultdict(list)
    for a in lista:
        nome = _nome_simples(a["empresa"])
        grupos[a["cnpj"] or cnpj_do_nome.get(nome) or nome].append(a)
    for chave, itens in grupos.items():
        nomes = collections.Counter(a["empresa"] for a in itens if a["empresa"])
        for a in itens:
            a["cliente"] = nomes.most_common(1)[0][0] if nomes else ""  # um nome só, para ordenar junto
            a["vezes"] = len(itens) if chave else None  # sem nome e sem CNPJ: não dá para saber quem é


def montar(store, inicio: dt.date, fim: dt.date, fila: str = "", etiqueta: str = "",
           tipo: str = "", empresa: str = "", agora=None) -> dict:
    """Atendimentos que chegaram e serviços marcados entre `inicio` e `fim` (os dois dias contam)."""
    agora = agora or dt.datetime.now(BRASILIA)
    mensagens = collections.defaultdict(list)
    for m in store.ler("SELECT cliente, hora, lado FROM mensagens"):
        mensagens[m["cliente"]].append((quando(m["hora"]), m["lado"]))
    clientes = {c["id"]: c for c in store.ler("SELECT * FROM clientes")}
    lidas = {r["ticket"] for r in store.ler("SELECT ticket FROM mensagens_lidas")}
    todos = []
    for partes in _cadeias(store.ler("SELECT * FROM tickets")):
        if inicio <= quando(partes[0]["chegou"]).date() <= fim:
            todos.append(_atendimento(partes, mensagens, clientes, lidas, agora))
    opcoes = {"filas": sorted({a["fila"] for a in todos}), "etiquetas": sorted({e for a in todos for e in a["etiquetas"]})}
    lista = [a for a in todos if (not fila or a["fila"] == fila) and (not etiqueta or etiqueta in a["etiquetas"])]

    servicos = store.ler("SELECT s.*, COALESCE(c.cnpj,'') AS cnpj FROM servicos s LEFT JOIN auvo_clientes c ON c.id=s.cliente_id "
                         "WHERE substr(s.data,1,10) BETWEEN ? AND ? ORDER BY s.data DESC, s.id DESC",
                         (inicio.isoformat(), (fim + dt.timedelta(days=SERVICO_DEPOIS)).isoformat()))
    por_cnpj = collections.defaultdict(list)
    for s in servicos:
        s["concluido"] = bool(s["concluido"])
        if s["cnpj"]:
            por_cnpj[s["cnpj"]].append(s)
    busca = _nome_simples(empresa)
    if busca:
        # quem tem o nome procurado num sistema traz junto o mesmo CNPJ do outro, onde o nome pode ser diferente
        acha = lambda nome: busca in _nome_simples(nome)
        cnpjs = {a["cnpj"] for a in todos if a["cnpj"] and acha(a["empresa"])} | {s["cnpj"] for s in servicos if s["cnpj"] and acha(s["cliente"])}
        lista = [a for a in lista if acha(a["empresa"]) or a["cnpj"] in cnpjs]
        servicos = [s for s in servicos if acha(s["cliente"]) or s["cnpj"] in cnpjs]
    lista.sort(key=lambda a: a["chegou"], reverse=True)
    _por_cliente(lista)
    for a in lista:
        dia = dt.date.fromisoformat(a["chegou"][:10])
        ate = (dia + dt.timedelta(days=SERVICO_DEPOIS)).isoformat()
        a["servicos"] = [{k: s[k] for k in ("id", "data", "tipo", "tecnico", "concluido", "link")}
                         for s in reversed(por_cnpj.get(a["cnpj"], [])) if dia.isoformat() <= s["data"][:10] <= ate]
    servicos = [s for s in servicos if s["data"][:10] <= fim.isoformat()]
    opcoes["tipos"] = sorted({s["tipo"] for s in servicos})
    if tipo == SEM_INTERNA:
        servicos = [s for s in servicos if _nome_simples(s["tipo"]) != "atividade interna"]
    elif tipo:
        servicos = [s for s in servicos if s["tipo"] == tipo]

    por_dia = collections.Counter(a["chegou"][:10] for a in lista)
    # a ligação entre os dois é o CNPJ: sem ele, ou diferente, o serviço existe mas não aparece ao lado
    empresas_blip = {a["cnpj"] for a in lista if a["cnpj"]}
    empresas_auvo = {c["cnpj"] for c in store.ler("SELECT cnpj FROM auvo_clientes WHERE cnpj != ''")}
    servicos_dia = collections.Counter(s["data"][:10] for s in servicos)
    dias = [(inicio + dt.timedelta(days=i)).isoformat() for i in range((fim - inicio).days + 1)]
    return {
        "inicio": inicio.isoformat(), "fim": fim.isoformat(), "opcoes": opcoes,
        "filtros": {"fila": fila, "etiqueta": etiqueta, "tipo": tipo, "empresa": empresa},
        "numeros": {
            "atendimentos": len(lista),
            "retorno": _mediana(a["retorno"] for a in lista),
            "maior_espera": _mediana(a["maior_espera"] for a in lista),
            "com_tempo": sum(a["retorno"] is not None for a in lista),
            "abertos": sum(a["fechou"] is None for a in lista),
            "esperando": sum(a["situacao"] == "Esperando retorno" for a in lista),
            "conferir": sum(bool(a["conferir"]) for a in lista),
            "sem_dados": sum(a["sem_dados"] for a in lista),
            "com_servico": sum(bool(a["servicos"]) for a in lista),
            "servicos": len(servicos), "servicos_concluidos": sum(s["concluido"] for s in servicos),
        },
        "ligacao": {"blip_sem_cnpj": sum(not a["cnpj"] for a in lista), "empresas_blip": len(empresas_blip),
                    "empresas_auvo": len(empresas_auvo), "em_comum": len(empresas_blip & empresas_auvo)},
        "por_dia": [{"dia": d, "blip": por_dia.get(d, 0), "auvo": servicos_dia.get(d, 0)} for d in dias],
        "por_fila": _contar(a["fila"] for a in lista),
        "por_etiqueta": _contar(e for a in lista for e in (a["etiquetas"] or [SEM_ETIQUETA])),
        "servicos_por_tipo": _contar(s["tipo"] for s in servicos),
        "atendimentos": lista, "servicos": servicos, "mes_do_blip": MES_DO_BLIP,
    }
