#!/usr/bin/env python3
"""Teste de leitura do Blip (atendimento humano). Só consulta: não envia mensagem nem altera nada.

Uso:  python3 teste_blip.py
A chave vem do arquivo .env (BLIP_KEY). Sem ele, é pedida na hora e não aparece na tela.
Nomes de atendentes e dados de clientes saem escondidos, então o resultado pode ser copiado.
"""
import datetime as dt
import getpass
import json
import os
import pathlib
import re
import sys
import urllib.error
import urllib.request
import uuid

URL = "https://chenhsong.http.msging.net/commands"
DESK = "postmaster@desk.msging.net"
PESSOAIS = {"customerIdentity", "agentIdentity", "ownerIdentity", "identity", "id", "externalId",
            "parentSequentialId", "customerName", "agentName", "customerInput", "sequentialSuffix"}
apelidos = {}
ENV = pathlib.Path(__file__).resolve().parent / ".env"


def ler_env(nome):
    """Valor de `nome` no ambiente ou no .env ('' se não existir)."""
    if os.getenv(nome):
        return os.environ[nome]
    if ENV.is_file():
        for linha in ENV.read_text(encoding="utf-8-sig").splitlines():
            campo, igual, valor = linha.partition("=")
            if igual and campo.strip() == nome:
                return valor.strip().strip("\"'")
    return ""


class SemRedirecionar(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):  # a chave nunca segue para outro endereço
        return None


abrir = urllib.request.build_opener(SemRedirecionar).open


def consultar(chave, uri, destino=DESK):
    """Devolve (resource, erro). O método é sempre "get"."""
    corpo = json.dumps({"id": str(uuid.uuid4()), "to": destino, "method": "get", "uri": uri}).encode()
    pedido = urllib.request.Request(URL, data=corpo, method="POST",
                                    headers={"Content-Type": "application/json", "Authorization": chave})
    try:
        with abrir(pedido, timeout=60) as r:
            resposta = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        dica = {401: "chave recusada: confira se copiou o formato HTTP inteiro", 403: "sem permissão",
                429: "muitas consultas: espere 2 minutos"}.get(e.code, "o Blip recusou")
        return None, f"HTTP {e.code} ({dica})"
    except (urllib.error.URLError, OSError) as e:
        return None, f"sem conexão com o Blip ({getattr(e, 'reason', e)})"
    except ValueError:
        return None, "resposta que não é JSON"
    if not isinstance(resposta, dict):
        return None, "resposta em formato inesperado"
    if resposta.get("status") != "success":
        motivo = resposta.get("reason") or {}
        return None, f"{motivo.get('description', 'sem motivo')} (código {motivo.get('code', '?')})"
    return resposta.get("resource"), None


def esconder(campo, valor):
    if isinstance(valor, dict):
        return {k: esconder(k, v) for k, v in valor.items()}
    if isinstance(valor, list):
        return [esconder(campo, v) for v in valor[:3]]
    if not isinstance(valor, str):
        return valor
    if campo in PESSOAIS:
        return apelidos.setdefault(valor, f"<{campo} {len(apelidos) + 1}>")
    if "@" in valor or "%40" in valor or re.search(r"\d{8,}", valor):
        return "<escondido>"
    return valor


def mostrar(titulo, chave, uri, linhas=5):
    print(f"\n== {titulo}")
    dados, erro = consultar(chave, uri)
    if erro:
        print("   FALHOU:", erro)
        return None
    itens = dados.get("items") if isinstance(dados, dict) else None
    if itens is None:
        print("  ", json.dumps(esconder("", dados), ensure_ascii=False))
        return dados
    print(f"   OK: {len(itens)} linha(s), total informado: {dados.get('total', '-')}")
    for item in itens[:linhas]:
        print("  ", json.dumps(esconder("", item), ensure_ascii=False))
    if len(itens) > linhas:
        print(f"   ... e mais {len(itens) - linhas}")
    return dados


def soma(dados):
    campos = ("closed", "closedAttendant", "closedClient", "transferred", "missed")
    itens = (dados or {}).get("items") or []
    return {c: sum(i.get(c) or 0 for i in itens) for c in campos}


def pedir_chave():
    chave = (ler_env("BLIP_KEY") or getpass.getpass("Cole a chave do Blip (não vai aparecer) e dê Enter: ")).strip()
    chave = re.sub(r"^authorization:\s*", "", chave, flags=re.I).strip("\"' ")
    if not chave:
        sys.exit("Nenhuma chave informada.")
    if not chave.lower().startswith("key "):
        chave = "Key " + chave
    if not chave.isascii() or re.search(r"[\r\n]", chave):
        sys.exit("A chave tem caracteres estranhos. Copie de novo.")
    return chave


def main():
    chave = pedir_chave()

    hoje = dt.date.today()
    periodo = lambda ini, fim: f"beginDate={ini}&endDate={fim}"
    mes = periodo(hoje - dt.timedelta(days=30), hoje)
    print(f"Teste de leitura do Blip, últimos 30 dias (até {hoje:%d/%m/%Y})")

    _, erro = consultar(chave, "/teams")
    if erro and erro.startswith(("HTTP 401", "sem conexão")):
        sys.exit(f"\nParei aqui: {erro}")

    mostrar("Filas (equipes)", chave, "/teams")
    mostrar("Situação de agora", chave, "/monitoring/tickets?version=2")
    dias = mostrar("Atendimentos por dia", chave, f"/analytics/reports/tickets?{mes}", 3)
    if dias:
        print("   Soma do período:", json.dumps(soma(dias)))
    mostrar("Tempos médios e máximos", chave, f"/analytics/reports/timings?{mes}")
    mostrar("Por atendente", chave, f"/analytics/reports/attendants?{mes}")
    mostrar("Por fila", chave, f"/analytics/reports/teams?{mes}")
    mostrar("Por etiqueta", chave, f"/analytics/reports/tags?{mes}")
    mostrar("Horas online por atendente", chave, f"/analytics/reports/attendants/productivity?{mes}", 3)

    dados = mostrar("Atendimentos um a um (amostra)", chave, "/tickets?$skip=0&$take=5", 2)
    clientes = [str(i.get("customerIdentity") or "") for i in (dados or {}).get("items") or []]
    if clientes:
        com_fone = sum(bool(re.match(r"\d{10,15}@", c)) for c in clientes)
        print(f"   Telefone do cliente visível em {com_fone} de {len(clientes)} "
              f"(final do endereço: {', '.join(sorted({c.split('@')[-1] for c in clientes}))})")

    print("\n== Até quando vai o histórico")
    for atras in (90, 180, 365):
        fim = hoje - dt.timedelta(days=atras)
        dados, erro = consultar(chave, f"/analytics/reports/tickets?{periodo(fim - dt.timedelta(days=30), fim)}")
        print(f"   {atras} dias atrás:", f"FALHOU: {erro}" if erro else f"{soma(dados)['closed']} atendimentos fechados em 30 dias")
    print("\nFim. Pode copiar tudo acima e mandar no chat: a chave não aparece em nenhum lugar.")


if __name__ == "__main__":
    main()
