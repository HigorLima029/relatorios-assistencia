"""A planilha do relatório: um painel com gráficos do próprio Excel, as duas listas e os dados dos gráficos.

É uma foto do período: os números entram prontos, para aparecerem também na prévia do e-mail e do celular.
"""
from __future__ import annotations

import datetime as dt
import io

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.chart import BarChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.chart.text import RichText
from openpyxl.drawing.image import Image
from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, TwoCellAnchor
from openpyxl.drawing.line import LineProperties
from openpyxl.drawing.text import CharacterProperties, Font as FonteGrafico, Paragraph, ParagraphProperties, RichTextProperties
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .config import RAIZ
from .resumo import SEM_INTERNA

PRETO, CINZA, LINHA, ZEBRA, CARTAO = "141518", "5A5F67", "D9DCE0", "F6F7F8", "F1F3F5"
AZUL, LARANJA, AMBAR, AMBAR_FUNDO, VERMELHO = "2A78D6", "EB6834", "7A5300", "FFF3D6", "A32424"
FONTE = "Arial"
LOGO = RAIZ / "frontend" / "public" / "logo-chenhsong.png"
ABA_DADOS = "Dados dos gráficos"
CARTOES, POR_CARTAO = 5, 3                      # o painel são 5 cartões de 3 colunas, com um vão entre eles
ULTIMA = 1 + CARTOES * (POR_CARTAO + 1) - 1     # última coluna do painel
MEIO = (2 + ULTIMA) // 2                        # coluna no centro do painel


# ---- valores ---------------------------------------------------------------------
def _hora(iso: str | None):
    return dt.datetime.fromisoformat(iso).replace(tzinfo=None) if iso else None


def _data_auvo(texto: str):
    try:
        return dt.datetime.fromisoformat(texto[:19])
    except ValueError:
        return texto


def _min(segundos):
    return None if segundos is None else round(segundos / 60, 1)


def _tempo(segundos) -> str:
    if segundos is None:
        return "—"
    m = round(segundos / 60)
    if segundos and not m:
        return "< 1 min"
    return f"{m} min" if m < 60 else f"{m // 60}h{m % 60:02d}"


def _br(dia: str) -> str:
    return dt.date.fromisoformat(dia).strftime("%d/%m/%Y")


def _por(celula, valor) -> None:
    """Texto que veio de fora nunca vira fórmula, mesmo começando com "="."""
    if isinstance(valor, str):
        celula.value = ILLEGAL_CHARACTERS_RE.sub("", valor)[:32000]
        celula.data_type = "s"
    else:
        celula.value = valor


def _maiores(itens: list[dict], quantos: int = 8) -> list[tuple]:
    pares = [(i["nome"], i["total"]) for i in itens]
    resto = pares[quantos:]
    return pares if len(resto) < 2 else pares[:quantos] + [(f"Outros {len(resto)}", sum(t for _, t in resto))]


def _linha_do_tempo(dias: list[dict]) -> tuple[str, list[tuple]]:
    passo = 7 if len(dias) > 31 else 1
    blocos = [dias[i:i + passo] for i in range(0, len(dias), passo)]
    return ("semana" if passo == 7 else "dia"), [
        (f"{b[0]['dia'][8:10]}/{b[0]['dia'][5:7]}", sum(d["blip"] for d in b) or None, sum(d["auvo"] for d in b) or None) for b in blocos]  # vazio = zero, sem rótulo


# ---- gráficos ----------------------------------------------------------------------
def _letra(tamanho: int, cor: str = CINZA, negrito: bool = False) -> CharacterProperties:
    return CharacterProperties(sz=tamanho * 100, b=negrito, solidFill=cor, latin=FonteGrafico(typeface=FONTE))


def _texto(tamanho: int, cor: str = CINZA) -> RichText:
    return RichText(bodyPr=RichTextProperties(), p=[Paragraph(pPr=ParagraphProperties(defRPr=_letra(tamanho, cor)), endParaRPr=_letra(tamanho, cor))])


def _lugar(lado: str, linha: int, altura: int = 17) -> TwoCellAnchor:
    """Preso às células, para alinhar com os cartões em qualquer programa. `lado`: inteiro, esquerda ou direita."""
    metade, vao = 335000, 55000  # meia coluna e meio vão, em EMU
    de = AnchorMarker(col=MEIO - 1, colOff=metade + vao, row=linha - 1) if lado == "direita" else AnchorMarker(col=1, row=linha - 1)
    ate = AnchorMarker(col=MEIO - 1, colOff=metade - vao, row=linha - 1 + altura) if lado == "esquerda" else AnchorMarker(col=ULTIMA, row=linha - 1 + altura)
    return TwoCellAnchor(editAs="oneCell", _from=de, to=ate)


def _grafico(ws, onde: TwoCellAnchor, titulo: str, dados, linhas: tuple[int, int], coluna: int, cores: list[str],
             deitado: bool, numeros: bool) -> None:
    g = BarChart()
    g.type = "bar" if deitado else "col"
    inicio, fim = linhas
    g.add_data(Reference(dados, min_col=coluna + 1, max_col=coluna + len(cores), min_row=inicio, max_row=fim), titles_from_data=True)
    g.set_categories(Reference(dados, min_col=coluna, min_row=inicio + 1, max_row=fim))
    for serie, cor in zip(g.series, cores):
        serie.graphicalProperties = GraphicalProperties(solidFill=cor)
        serie.graphicalProperties.line = LineProperties(noFill=True)
        serie.invertIfNegative = False
    g.gapWidth, g.overlap = (45 if fim - inicio > 3 else 140, 0) if deitado else (60, 0)
    g.title = titulo
    g.title.overlay = False
    g.title.tx.rich.p[0].pPr = ParagraphProperties(defRPr=_letra(12, PRETO, True))
    for trecho in g.title.tx.rich.p[0].r or []:
        trecho.rPr = _letra(12, PRETO, True)
    g.roundedCorners = False
    g.graphical_properties = GraphicalProperties(solidFill="FFFFFF", ln=LineProperties(solidFill=LINHA))
    g.x_axis.delete, g.y_axis.delete = False, deitado and numeros
    g.x_axis.txPr, g.y_axis.txPr = _texto(9), _texto(9)
    g.x_axis.majorTickMark = g.y_axis.majorTickMark = "none"
    g.x_axis.graphicalProperties = GraphicalProperties(ln=LineProperties(solidFill=LINHA))
    g.y_axis.graphicalProperties = GraphicalProperties(ln=LineProperties(noFill=True))
    g.y_axis.scaling.min = 0
    g.y_axis.number_format = "0"
    if deitado:
        g.x_axis.scaling.orientation = "maxMin"  # o maior em cima
        g.y_axis.majorGridlines = None
    else:
        g.y_axis.majorGridlines.spPr = GraphicalProperties(ln=LineProperties(solidFill="E6E8EB"))
    if numeros:
        for serie in g.series:
            serie.dLbls = DataLabelList(showVal=True, showSerName=False, showCatName=False, showLegendKey=False, showPercent=False)
            serie.dLbls.position = "outEnd"
            serie.dLbls.txPr = _texto(9, PRETO)
    if len(cores) > 1:
        g.legend.position, g.legend.overlay = "t", False
        g.legend.txPr = _texto(10)
    else:
        g.legend = None
    g.anchor = onde
    ws.add_chart(g)


# ---- abas --------------------------------------------------------------------------
def _dados(wb, r) -> tuple:
    """Tabelas que alimentam os gráficos. Devolve a aba e onde está cada uma: {nome: (coluna, (início, fim))}."""
    ws = wb.create_sheet(ABA_DADOS)
    clientes = {a["cliente"]: a["vezes"] for a in r["atendimentos"] if a["cliente"] and a["vezes"]}
    # empate: ordem alfabética; quem chamou uma vez só não é "quem mais chamou"
    mais = [(c, v) for c, v in sorted(clientes.items(), key=lambda x: (-x[1], x[0])) if v > 1][:10]
    periodo, tempo = _linha_do_tempo(r["por_dia"])
    tabelas = {
        "tempo": ([f"{periodo.capitalize()}", "Atendimentos no Blip", "Serviços no Auvo"], tempo),
        "fila": (["Fila", "Atendimentos no Blip"], _maiores(r["por_fila"])),
        "etiqueta": (["Etiqueta", "Atendimentos no Blip"], _maiores(r["por_etiqueta"])),
        "tipo": (["Tipo de serviço", "Serviços no Auvo"], _maiores(r["servicos_por_tipo"])),
        "clientes": (["Cliente", "Vezes que chamou"], mais),
    }
    onde, coluna = {}, 1
    for nome, (titulos, linhas) in tabelas.items():
        for i, linha in enumerate([titulos, *linhas]):
            for j, valor in enumerate(linha):
                c = ws.cell(i + 1, coluna + j)
                _por(c, valor)
                c.font = Font(name=FONTE, size=10, bold=i == 0, color="FFFFFF" if i == 0 else PRETO)
                if i == 0:
                    c.fill = PatternFill("solid", fgColor=PRETO)
                    c.alignment = Alignment(vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(coluna)].width = 12 if nome == "tempo" else 34
        for j in range(1, len(titulos)):
            ws.column_dimensions[get_column_letter(coluna + j)].width = 14
        if linhas:
            onde[nome] = (coluna, (1, len(linhas) + 1))
        coluna += len(titulos) + 1
    ws.row_dimensions[1].height = 30
    ws.freeze_panes = "A2"
    return ws, onde, periodo


def _filtros(r) -> str:
    f = r["filtros"]
    tipo = "Todos, menos atividade interna" if f["tipo"] == SEM_INTERNA else f["tipo"]
    ligados = [f"{nome}: {valor}" for nome, valor in
               (("Empresa", f["empresa"]), ("Fila", f["fila"]), ("Etiqueta", f["etiqueta"]), ("Tipo de serviço", tipo)) if valor]
    return "   |   ".join(ligados)


def _painel(wb, r, demo: bool) -> None:
    ws, n = wb.create_sheet("Painel", 0), r["numeros"]
    dados, onde, periodo = _dados(wb, r)
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 2
    for i in range(CARTOES * (POR_CARTAO + 1)):
        ws.column_dimensions[get_column_letter(2 + i)].width = 1.6 if i % (POR_CARTAO + 1) == POR_CARTAO else 9.4

    # faixa do topo
    for linha in range(1, 4):
        ws.row_dimensions[linha].height = 20
        for coluna in range(1, ULTIMA + 2):
            ws.cell(linha, coluna).fill = PatternFill("solid", fgColor=PRETO)
    if LOGO.is_file():
        logo = Image(str(LOGO))
        logo.width, logo.height = 205, 32
        ws.add_image(logo, "B2")
    ws.merge_cells(start_row=1, start_column=7, end_row=2, end_column=ULTIMA)
    ws["G1"] = "Relatório da Assistência" + ("  (DEMONSTRAÇÃO: dados inventados)" if demo else "")
    ws["G1"].font = Font(name=FONTE, size=17, bold=True, color="FFFFFF")
    ws["G1"].alignment = Alignment(horizontal="right", vertical="bottom")
    ws.merge_cells(start_row=3, start_column=7, end_row=3, end_column=ULTIMA)
    ws["G3"] = f"{_br(r['inicio'])} a {_br(r['fim'])}"
    ws["G3"].font = Font(name=FONTE, size=11, color="C9CCD1")
    ws["G3"].alignment = Alignment(horizontal="right", vertical="top")
    filtros = _filtros(r)
    ws.row_dimensions[4].height = 20 if filtros else 8
    if filtros:
        ws.merge_cells(start_row=4, start_column=2, end_row=4, end_column=ULTIMA)
        _por(ws["B4"], f"Filtros:  {filtros}")
        ws["B4"].font = Font(name=FONTE, size=10, italic=True, color=CINZA)
        ws["B4"].alignment = Alignment(vertical="center")

    # cartões
    cartoes = [
        ("Atendimentos no Blip", n["atendimentos"], f"{n['atendimentos'] - n['abertos']} encerrados e {n['abertos']} em aberto", AZUL, PRETO),
        ("Até o primeiro retorno", _tempo(n["retorno"]), f"típico em {n['com_tempo']} atendimentos", AZUL, PRETO),
        ("Maior espera sem retorno", _tempo(n["maior_espera"]), "típico, só no expediente", AZUL, PRETO),
        ("Esperando retorno agora", n["esperando"], f"{n['conferir']} atendimentos para conferir", AZUL, VERMELHO if n["esperando"] else PRETO),
        ("Serviços no Auvo", n["servicos"], f"{n['servicos_concluidos']} concluídos", LARANJA, PRETO),
    ]
    alturas = {5: 20, 6: 34, 7: 19}
    for linha, altura in alturas.items():
        ws.row_dimensions[linha].height = altura
    for i, (titulo, valor, sub, faixa, cor) in enumerate(cartoes):
        c0 = 2 + i * (POR_CARTAO + 1)
        for linha, texto, fonte in ((5, titulo, Font(name=FONTE, size=10, color=CINZA)), (6, valor, Font(name=FONTE, size=22, bold=True, color=cor)),
                                    (7, sub, Font(name=FONTE, size=9, color=CINZA))):
            for coluna in range(c0, c0 + POR_CARTAO):
                c = ws.cell(linha, coluna)
                c.fill = PatternFill("solid", fgColor=CARTAO)
                if linha == 5:
                    c.border = Border(top=Side(style="thick", color=faixa))
            ws.merge_cells(start_row=linha, start_column=c0, end_row=linha, end_column=c0 + POR_CARTAO - 1)
            c = ws.cell(linha, c0, texto)
            c.font, c.alignment = fonte, Alignment(horizontal="left", vertical="center", indent=1)

    # gráficos
    coluna, linhas = onde["tempo"]
    _grafico(ws, _lugar("inteiro", 9), f"Blip e Auvo por {periodo}", dados, linhas, coluna, [AZUL, LARANJA], False, linhas[1] <= 15)
    for nome, titulo, cor, lado, linha, vazio in (
            ("fila", "Blip por fila", AZUL, "esquerda", 27, "Nenhum atendimento no período."),
            ("etiqueta", "Blip por etiqueta", AZUL, "direita", 27, "Nenhum atendimento no período."),
            ("tipo", "Serviços no Auvo por tipo", LARANJA, "esquerda", 45, "Nenhum serviço no período."),
            ("clientes", "Clientes que mais chamaram no Blip", AZUL, "direita", 45, "Nenhum cliente chamou mais de uma vez no período.")):
        if nome in onde:
            coluna, linhas = onde[nome]
            _grafico(ws, _lugar(lado, linha), titulo, dados, linhas, coluna, [cor], True, True)
        else:
            c = ws.cell(linha, 2 if lado == "esquerda" else MEIO + 1, f"{titulo}: {vazio}")
            c.font = Font(name=FONTE, size=10, color=CINZA)
    notas = ["Como o tempo é contado: só de segunda a sexta, das 8h às 17h, enquanto o cliente está sem retorno. Feriados ainda não são descontados.",
             "Típico é a mediana: metade dos atendimentos ficou abaixo desse tempo. Encerrado quer dizer que a conversa foi fechada no Blip."]
    if n["sem_dados"]:
        notas.append(f"{n['sem_dados']} atendimentos contam no total, mas não nos tempos: o Blip só entrega as conversas do último mês.")
    for i, nota in enumerate(notas):
        c = ws.cell(63 + i, 2, nota)
        c.font = Font(name=FONTE, size=9, color=CINZA)
    ws.print_area = f"A1:{get_column_letter(ULTIMA + 1)}{63 + len(notas)}"
    ws.page_setup.orientation, ws.page_setup.paperSize = "portrait", ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth = ws.page_setup.fitToHeight = 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_margins.left = ws.page_margins.right = ws.page_margins.top = ws.page_margins.bottom = 0.4
    ws.print_options.horizontalCentered = True


def _lista(wb, nome, cor, colunas, linhas, destaque=None, link=None) -> None:
    """`colunas`: (título, largura). `destaque`: coluna que fica âmbar quando preenchida. `link`: endereço por linha."""
    ws = wb.create_sheet(nome)
    ws.sheet_properties.tabColor = cor
    ws.sheet_view.showGridLines = False
    base, forte = Font(name=FONTE, size=10, color=PRETO), Font(name=FONTE, size=10, bold=True, color="FFFFFF")
    risco = Border(bottom=Side(style="thin", color=LINHA))
    for i, (titulo, largura) in enumerate(colunas, 1):
        c = ws.cell(1, i, titulo)
        c.font, c.fill, c.alignment = forte, PatternFill("solid", fgColor=PRETO), Alignment(vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = largura
    ws.row_dimensions[1].height = 44
    zebra, alerta = PatternFill("solid", fgColor=ZEBRA), PatternFill("solid", fgColor=AMBAR_FUNDO)
    for l, linha in enumerate(linhas, 2):
        altura = 1
        for i, valor in enumerate(linha, 1):
            c = ws.cell(l, i)
            _por(c, valor)
            c.font, c.border = base, risco
            c.alignment = Alignment(vertical="top", wrap_text=isinstance(valor, str), horizontal=None if isinstance(valor, str) else "center")
            if l % 2:
                c.fill = zebra
            if isinstance(valor, dt.datetime):
                c.number_format = "dd/mm/yyyy hh:mm"
            elif isinstance(valor, float):
                c.number_format = "0.0"
            elif isinstance(valor, str):
                altura = max(altura, sum(-(-max(len(p), 1) // max(1, int(colunas[i - 1][1]))) for p in valor.split("\n")))
            if i == destaque and valor:
                c.fill, c.font = alerta, Font(name=FONTE, size=10, color=AMBAR)
        ws.row_dimensions[l].height = min(altura, 8) * 13.5 + 4  # relato comprido não estica a linha sem fim
        if link and link[l - 2].startswith("https://"):
            ws.cell(l, 1).hyperlink = link[l - 2]
            ws.cell(l, 1).font = Font(name=FONTE, size=10, color=AZUL, underline="single")
    ws.freeze_panes = "B2"
    if linhas:
        ws.auto_filter.ref = ws.dimensions
    ws.print_title_rows = "1:1"
    ws.page_setup.orientation, ws.page_setup.paperSize = "landscape", ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True


def planilha(r: dict, demo: bool = False) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    _lista(wb, "Atendimentos Blip", AZUL,
           [("Nº", 8), ("Chegou", 17), ("Encerrou", 17), ("Empresa", 34), ("CNPJ", 17), ("Vezes que chamou no período", 13), ("Fila", 27),
            ("Etiquetas", 28), ("Situação", 21), ("Até o retorno (min)", 12), ("Maior espera (min)", 12), ("Conferir", 38),
            ("Serviços no Auvo em até 30 dias", 38)],
           [(a["numero"], _hora(a["chegou"]), _hora(a["fechou"]), a["empresa"], a["cnpj"], a["vezes"], a["fila"], ", ".join(a["etiquetas"]),
             a["situacao"], _min(a["retorno"]), _min(a["maior_espera"]), "; ".join(a["conferir"]),
             "\n".join(f"{s['data'][8:10]}/{s['data'][5:7]} {s['tipo']}{'' if s['concluido'] else ' (não concluído)'}" for s in a["servicos"])) for a in r["atendimentos"]], destaque=12)
    _lista(wb, "Serviços Auvo", LARANJA,
           [("Nº", 12), ("Data", 17), ("Tipo", 24), ("Técnico", 24), ("Cliente", 34), ("CNPJ", 17), ("Concluído", 12), ("Orientação", 44),
            ("Relato", 64), ("Pendência", 36)],
           [(s["id"], _data_auvo(s["data"]), s["tipo"], s["tecnico"], s["cliente"], s["cnpj"], "Sim" if s["concluido"] else "Não",
             s["orientacao"], s["relato"], s["pendencia"]) for s in r["servicos"]], link=[s["link"] or "" for s in r["servicos"]])
    _painel(wb, r, demo)
    wb.active = 0
    saida = io.BytesIO()
    wb.save(saida)
    return saida.getvalue()
