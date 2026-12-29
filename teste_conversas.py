#!/usr/bin/env python3
"""Terceiro teste do Blip, só de leitura: histórico antigo e a conta "de quem é a vez".

Lê só o horário e o lado (cliente ou equipe) de cada mensagem. O texto nunca é mostrado nem gravado.

Uso:  python3 teste_conversas.py
"""
import collections
import datetime as dt
import statistics
from urllib.parse import quote

from relogio import CLIENTE, EQUIPE, esperas
from teste_blip import consultar, pedir_chave
from teste_clientes import BRASILIA, baixar_atendimentos, quando

AMOSTRA = 25


def historico(chave):
    print("== Histórico antigo, por mês")
    hoje = dt.datetime.now(BRASILIA).date()
    ano, mes = hoje.year, hoje.month
    for _ in range(9):
        ini = dt.date(ano, mes, 1)
        fim = dt.date(ano + mes // 12, mes % 12 + 1, 1)
        filtro = (f"storageDate ge datetimeoffset'{ini}T03:00:00.000Z' and "
                  f"storageDate lt datetimeoffset'{fim}T03:00:00.000Z'")
        ids = set()
        for pagina in range(20):
            uri = f"/tickets/history/metadata?$skip={pagina * 100}&$take=100&$filter={quote(filtro)}"
            dados, erro = consultar(chave, uri)
            if erro:
                print(f"   {ini:%m/%Y}: FALHOU: {erro}")
                break
            novos = {i.get("id") for i in (dados or {}).get("items") or []} - ids
            ids |= novos
            if len(novos) < 100:
                break
        if not erro:
            print(f"   {ini:%m/%Y}: {len(ids)}")
        ano, mes = (ano, mes - 1) if mes > 1 else (ano - 1, 12)


def tempo(segundos):
    minutos = round(segundos / 60)
    return f"{minutos // 60}h{minutos % 60:02d}" if minutos >= 60 else f"{minutos}min"


def main():
    chave = pedir_chave()
    historico(chave)

    print("\n== Mensagens dos atendimentos")
    lista = [t for t in baixar_atendimentos(chave) if t.get("status") == "ClosedAttendant" and t.get("closeDate")]
    lista = sorted(lista, key=lambda t: t["storageDate"], reverse=True)[:AMOSTRA]
    emissores, lados, blip, nosso, exemplos, falhas = collections.Counter(), collections.Counter(), [], [], [], 0
    campos = collections.Counter()
    for t in lista:
        dados, erro = consultar(chave, f"/tickets/{t['id']}/messages?$take=100&getFromOwnerIfTunnel=true")
        if erro:
            falhas += 1
            if falhas == 1:
                print("   FALHOU:", erro)
            continue
        chegou, assumiu, fechou = (quando(t.get(c) or t["storageDate"]) for c in ("storageDate", "openDate", "closeDate"))
        conversa = []
        for m in (dados or {}).get("items") or []:
            if not m.get("date"):
                continue
            hora = quando(m["date"])
            if not chegou <= hora <= fechou:
                continue
            meta = m.get("metadata") or {}
            campos.update(k for k in meta if "mitter" in k or "gent" in k)
            emissor = str(meta.get("#messageEmitter") or "não informa")
            lados[m.get("direction")] += 1
            if m.get("direction") == "sent":
                emissores[emissor] += 1
                # antes de alguém assumir, quem responde é o robô: não vale como retorno da equipe
                if hora < assumiu or emissor.lower() in ("bot", "builder"):
                    continue
            conversa.append((hora, EQUIPE if m.get("direction") == "sent" else CLIENTE))
        contas = esperas(chegou, conversa)
        if not contas:
            continue
        blip.append((fechou - chegou).total_seconds())
        nosso.append((contas[0], max(contas), sum(contas)))
        if len(exemplos) < 5:
            exemplos.append((blip[-1], contas, len(conversa)))
    print(f"   Atendimentos lidos: {len(lista) - falhas} de {len(lista)}; com resposta da equipe: {len(nosso)}")
    print("   Direção das mensagens:", dict(lados))
    print("   Quem enviou, segundo o Blip:", dict(emissores))
    print("   Campos sobre quem enviou:", dict(campos) or "nenhum")
    if nosso:
        med = statistics.median
        print("\n== Blip x de quem é a vez (tempo típico, expediente de segunda a sexta, 8h às 17h)")
        print("   Duração total no Blip, relógio corrido:", tempo(med(blip)))
        print("   Até o primeiro retorno:", tempo(med(n[0] for n in nosso)))
        print("   Maior espera sem retorno:", tempo(med(n[1] for n in nosso)))
        print("   Soma das esperas:", tempo(med(n[2] for n in nosso)))
        print("   Exemplos:")
        for total, contas, n in exemplos:
            print(f"     Blip {tempo(total)} -> cliente esperou {tempo(sum(contas))} em {len(contas)} vez(es), {n} mensagens")
    print("\nFim. Pode copiar tudo e mandar no chat.")


if __name__ == "__main__":
    main()
