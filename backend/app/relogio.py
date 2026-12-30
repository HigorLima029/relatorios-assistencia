"""De quem é a vez: quanto tempo o cliente ficou mesmo sem retorno, contando só o expediente.

O relógio liga quando o cliente chama e desliga quando a equipe responde. Enquanto a última palavra
é da equipe ("estou vendo com o técnico"), ele fica parado: o cliente já teve retorno.
"""
import datetime as dt

BRASILIA = dt.timezone(dt.timedelta(hours=-3))
ABRE, FECHA = dt.time(8), dt.time(17)
DIAS_UTEIS = range(5)  # segunda a sexta
CLIENTE, EQUIPE = "cliente", "equipe"


def expediente(inicio, fim, feriados=()):
    """Segundos de expediente entre dois horários."""
    inicio, fim = inicio.astimezone(BRASILIA), fim.astimezone(BRASILIA)
    total, dia = 0.0, inicio.date()
    while dia <= fim.date():
        if dia.weekday() in DIAS_UTEIS and dia not in feriados:
            abre = dt.datetime.combine(dia, ABRE, BRASILIA)
            fecha = dt.datetime.combine(dia, FECHA, BRASILIA)
            total += max(0.0, (min(fim, fecha) - max(inicio, abre)).total_seconds())
        dia += dt.timedelta(days=1)
    return total


def esperas(chegou, mensagens, agora=None, feriados=()):
    """Esperas do cliente, em segundos de expediente. A primeira é até o primeiro retorno.

    `mensagens`: lista de (horário, CLIENTE ou EQUIPE). `agora` só para atendimento ainda aberto: a
    espera em curso entra na conta. No fechado, mensagem final do cliente ("obrigado") não conta.
    """
    resultado, desde = [], chegou
    for quando, quem in sorted(m for m in mensagens if m[0] >= chegou):
        if quem == EQUIPE and desde is not None:
            resultado.append(expediente(desde, quando, feriados))
            desde = None
        elif quem == CLIENTE and desde is None:
            desde = quando
    if desde is not None and agora is not None:
        resultado.append(expediente(desde, agora, feriados))
    return resultado
