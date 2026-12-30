# Relatórios da Assistência

Junta os atendimentos do Blip e os serviços do Auvo numa página só, com filtro de período e Excel.
Backend em Python (FastAPI + SQLite), tela em React.

## Rodar

Precisa de Python 3 e Node.js.

```
cp .env.example .env     # só na primeira vez; preencha as chaves
./run.sh                 # dados reais
./run.sh --demo          # dados inventados, sem chave nenhuma
```

Abra http://localhost:8100. Ainda não tem login, por isso só abre no próprio computador.

### Mostrar para alguém de fora

```
./run.sh --link
```

Cria um link temporário pelo Cloudflare. Só abre com o endereço completo, que tem um código sorteado a cada
vez, e para de valer com Ctrl+C. Quem recebe o link vê os dados dos clientes: mande só para quem pode ver.

## Como o tempo é contado

O relógio liga quando o cliente chama e para quando a equipe responde, mesmo que a resposta seja
"estou vendo com o técnico". Só conta de segunda a sexta, das 8h às 17h. Mensagem do robô não vale como
retorno, e o "obrigado" no fim não conta como espera. A conta está em `backend/app/relogio.py`.

O que parece estranho aparece como **conferir**, não como atraso. O relatório não mostra atendentes.

## Regras

- Só leitura: nada é enviado nem alterado no Blip ou no Auvo.
- Chaves só no `.env`, nunca no código, em commits ou em conversas.
- Do Blip, fica guardado só o necessário: empresa, CNPJ, fila, etiqueta, horários e de que lado veio cada
  mensagem. Texto de conversa, telefone e nomes de pessoas não são gravados.
- O banco (`dados/`) e as planilhas ficam fora do git.
- O Blip só entrega as mensagens do último mês. Rode o sistema pelo menos uma vez por semana: o que não
  for lido a tempo fica sem os tempos de espera.

## Testes

```
cd backend && .venv/bin/python -m pytest -q
```
