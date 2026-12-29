"""A planilha do relatório."""
from __future__ import annotations

import datetime as dt
import io

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter



def _hora(iso: str | None):
    return dt.datetime.fromisoformat(iso).replace(tzinfo=None) if iso else None


def _data_auvo(texto: str):
    try:
        return dt.datetime.fromisoformat(texto[:19])
    except ValueError:
        return texto


def _min(segundos):
    return None if segundos is None else round(segundos / 60, 1)


def _aba(wb, nome, titulos, linhas, larguras):
    ws = wb.create_sheet(nome)
    ws.append(titulos)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="141518")
        c.alignment = Alignment(vertical="center", wrap_text=True)
    for linha in linhas:
        ws.append([None] * len(titulos))
        for i, valor in enumerate(linha, 1):
            c = ws.cell(ws.max_row, i)
            if isinstance(valor, str):
                c.value = ILLEGAL_CHARACTERS_RE.sub("", valor)[:32000]
                c.data_type = "s"  # texto que começa com "=" não vira fórmula
                c.alignment = Alignment(vertical="top", wrap_text=True)
            else:
                c.value = valor
                c.alignment = Alignment(vertical="top")
                if isinstance(valor, dt.datetime):
                    c.number_format = "dd/mm/yyyy hh:mm"
    for i, largura in enumerate(larguras, 1):
        ws.column_dimensions[get_column_letter(i)].width = largura
    ws.freeze_panes = "A2"
    if linhas:
        ws.auto_filter.ref = ws.dimensions


def planilha(r: dict) -> bytes:
    wb, n = Workbook(), r["numeros"]
    wb.remove(wb.active)
    br = lambda d: dt.date.fromisoformat(d).strftime("%d/%m/%Y")
    resumo = [
        ("Período", f"{br(r['inicio'])} a {br(r['fim'])}"),
        ("Atendimentos no Blip", n["atendimentos"]),
        ("Até o primeiro retorno (minutos, mediana)", _min(n["retorno"])),
        ("Maior espera sem retorno (minutos, mediana)", _min(n["maior_espera"])),
        ("Atendimentos com tempo calculado", n["com_tempo"]),
        ("Em aberto", n["abertos"]), ("Para conferir", n["conferir"]),
        ("Serviços no Auvo", n["servicos"]), ("Serviços concluídos", n["servicos_concluidos"]),
        ("Como o tempo é contado", "Só de segunda a sexta, das 8h às 17h, enquanto o cliente está sem retorno."),
    ]
    for titulo, chave in (("Fila", "por_fila"), ("Etiqueta", "por_etiqueta"), ("Serviço no Auvo", "servicos_por_tipo")):
        resumo += [(f"{titulo}: {i['nome']}", i["total"]) for i in r[chave]]
    _aba(wb, "Resumo", ["Item", "Valor"], resumo, [48, 42])
    _aba(wb, "Atendimentos Blip",
         ["Nº", "Chegou", "Encerrou", "Empresa", "CNPJ", "Vezes que chamou no período", "Fila", "Etiquetas", "Situação", "Até o retorno (min)",
          "Maior espera (min)", "Conferir", "Serviços no Auvo em até 30 dias"],
         [(a["numero"], _hora(a["chegou"]), _hora(a["fechou"]), a["empresa"], a["cnpj"], a["vezes"], a["fila"], ", ".join(a["etiquetas"]),
           a["situacao"], _min(a["retorno"]), _min(a["maior_espera"]), "; ".join(a["conferir"]),
           "; ".join(f"{s['data'][8:10]}/{s['data'][5:7]} {s['tipo']}" for s in a["servicos"])) for a in r["atendimentos"]],
         [8, 17, 17, 32, 18, 14, 26, 28, 20, 12, 12, 36, 40])
    _aba(wb, "Serviços Auvo",
         ["Nº", "Data", "Tipo", "Técnico", "Cliente", "CNPJ", "Concluído", "Orientação", "Relato", "Pendência"],
         [(s["id"], _data_auvo(s["data"]), s["tipo"], s["tecnico"], s["cliente"], s["cnpj"], "Sim" if s["concluido"] else "Não",
           s["orientacao"], s["relato"], s["pendencia"]) for s in r["servicos"]],
         [11, 17, 24, 24, 34, 18, 11, 40, 60, 36])
    saida = io.BytesIO()
    wb.save(saida)
    return saida.getvalue()
