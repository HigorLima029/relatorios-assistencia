import datetime as dt
import unittest

from app.relogio import BRASILIA, CLIENTE, EQUIPE, esperas, expediente


def h(dia, hora, minuto=0):  # dezembro de 2026: dia 28 é segunda, 25 é sexta
    return dt.datetime(2026, 12, dia, hora, minuto, tzinfo=BRASILIA)


class Relogio(unittest.TestCase):
    def test_expediente(self):
        self.assertEqual(expediente(h(28, 9), h(28, 9, 10)), 600)
        self.assertEqual(expediente(h(28, 6), h(28, 8, 5)), 300)            # chamou antes de abrir
        self.assertEqual(expediente(h(24, 16, 50), h(25, 8, 10)), 1200)      # virou a noite
        self.assertEqual(expediente(h(25, 16, 50), h(28, 8, 10)), 1200)      # virou o fim de semana
        self.assertEqual(expediente(h(26, 9), h(27, 20)), 0)                 # sábado e domingo
        self.assertEqual(expediente(h(25, 9), h(25, 10), {dt.date(2026, 12, 25)}), 0)

    def test_utc_vira_horario_de_brasilia(self):
        u = dt.timezone.utc
        self.assertEqual(expediente(dt.datetime(2026, 12, 28, 10, tzinfo=u), dt.datetime(2026, 12, 28, 11, 30, tzinfo=u)), 1800)

    def test_orcamento_nao_conta_contra_a_equipe(self):
        # 9h chama, 9h10 "vou orçar a passagem", 15h manda o valor: espera de 10 minutos
        self.assertEqual(esperas(h(28, 9), [(h(28, 9), CLIENTE), (h(28, 9, 10), EQUIPE), (h(28, 15), EQUIPE)]), [600])

    def test_cliente_insiste_conta_desde_a_primeira(self):
        m = [(h(28, 9, 10), EQUIPE), (h(28, 11), CLIENTE), (h(28, 11, 20), CLIENTE), (h(28, 11, 30), EQUIPE)]
        self.assertEqual(esperas(h(28, 9), m), [600, 1800])

    def test_obrigado_no_fim_nao_conta(self):
        m = [(h(28, 9, 10), EQUIPE), (h(28, 9, 20), CLIENTE)]
        self.assertEqual(esperas(h(28, 9), m), [600])
        self.assertEqual(esperas(h(28, 9), m, agora=h(28, 9, 50)), [600, 1800])  # aberto: cliente esperando

    def test_ignora_conversa_antiga(self):
        self.assertEqual(esperas(h(28, 9), [(h(24, 10), EQUIPE)]), [])


if __name__ == "__main__":
    unittest.main()
