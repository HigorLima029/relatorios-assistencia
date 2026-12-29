#!/usr/bin/env python3
"""Segundo teste do Blip, também só de leitura: até onde vai o histórico e se dá para achar o telefone
do cliente (para ligar com o Auvo). Mostra só contagens e nomes de campos, nunca os dados do cliente.

Uso:  python3 teste_clientes.py
"""
import collections
import datetime as dt
import re
import sys
from urllib.parse import quote

from teste_blip import consultar, pedir_chave

CONTATOS = "postmaster@crm.msging.net"
PAGINA = 100
MAX_PAGINAS = 30
AMOSTRA = 20
BRASILIA = dt.timezone(dt.timedelta(hours=-3))


def baixar_atendimentos(chave):
    """Todos os atendimentos, sem repetir. Para no fim da lista ou se o Blip repetir a página."""
    vistos = {}
    for pagina in range(MAX_PAGINAS):
        dados, erro = consultar(chave, f"/tickets?$skip={pagina * PAGINA}&$take={PAGINA}")
        if erro:
            print("   FALHOU:", erro)
            break
        itens = (dados or {}).get("items") or []
        antes = len(vistos)
        vistos.update({i["id"]: i for i in itens if i.get("id")})
        if len(vistos) == antes:
            break
    else:
        print(f"   Parei em {MAX_PAGINAS * PAGINA}: pode haver mais.")
    return list(vistos.values())


def quando(texto):
    return dt.datetime.fromisoformat(re.sub(r"\.\d+", "", texto).replace("Z", "+00:00")).astimezone(BRASILIA)


def tem_telefone(valor):
    numeros = re.sub(r"\D", "", re.split(r"@", str(valor or ""))[0])
    return 10 <= len(numeros) <= 13 and not re.search(r"[a-zA-Z]", str(valor).split("@")[0])


def main():
    chave = pedir_chave()
    print("== Histórico")
    lista = baixar_atendimentos(chave)
    if not lista:
        sys.exit("   Nenhum atendimento lido.")
    datas = sorted(quando(i["storageDate"]) for i in lista if i.get("storageDate"))
    print(f"   {len(lista)} atendimentos lidos, de {datas[0]:%d/%m/%Y} a {datas[-1]:%d/%m/%Y}")
    for mes, n in sorted(collections.Counter(f"{d:%Y-%m}" for d in datas).items()):
        print(f"   {mes}: {n}")
    print("   Situação:", dict(collections.Counter(i.get("status") for i in lista)))
    abertos = [quando(i["storageDate"]) for i in lista if not i.get("closed") and i.get("storageDate")]
    if abertos:
        dias = (dt.datetime.now(BRASILIA) - min(abertos)).days
        print(f"   Ainda abertos: {len(abertos)}, o mais antigo há {dias} dia(s)")
    print("   Com etiqueta:", sum(bool(i.get("tags")) for i in lista))

    print("\n== Cadastro do cliente")
    lista.sort(key=lambda i: i.get("storageDate") or "", reverse=True)
    clientes = list(dict.fromkeys(i["customerIdentity"] for i in lista if i.get("customerIdentity")))
    print(f"   {len(clientes)} clientes diferentes; olhando {min(AMOSTRA, len(clientes))}")
    campos, com_fone, erros, achados = collections.Counter(), collections.Counter(), collections.Counter(), 0
    for cliente in clientes[:AMOSTRA]:
        contato, erro = consultar(chave, "/contacts/" + quote(cliente, safe="@"), CONTATOS)
        if erro or not isinstance(contato, dict):
            erros["código " + m.group(1) if (m := re.search(r"código (\S+)\)", erro or "")) else "outro erro"] += 1
            continue
        extras = contato.get("extras") if isinstance(contato.get("extras"), dict) else {}
        todos = {k: v for k, v in contato.items() if k != "extras"} | {f"extras.{k}": v for k, v in extras.items()}
        achados += 1
        achou = False
        for campo, valor in todos.items():
            if valor not in (None, "", [], {}):
                campos[campo] += 1
                if tem_telefone(valor):
                    com_fone[campo] += 1
                    achou = True
        com_fone["(clientes com algum telefone)"] += achou
    print(f"   Cadastros encontrados: {achados}")
    if erros:
        print("   Não encontrados:", dict(erros))
    print("   Campos preenchidos:", dict(campos.most_common()))
    print("   Campos com cara de telefone:", {k: v for k, v in com_fone.items() if v} or "nenhum")
    print("\nFim. Pode copiar tudo e mandar no chat.")


if __name__ == "__main__":
    main()
