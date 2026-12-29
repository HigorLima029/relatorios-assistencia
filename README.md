# Relatórios da Assistência

Junta os dados de atendimento do Blip e do Auvo num lugar só, para a equipe de assistência.
Projeto no começo: por enquanto só existe o teste de leitura do Blip.

## Regras

- Só leitura: nada é enviado nem alterado no Blip ou no Auvo.
- Chaves só no `.env`, nunca no código, em commits ou em conversas.
- Planilhas e PDFs exportados ficam fora do git, porque podem ter dados de clientes.

## Teste de leitura do Blip

Precisa só do Python 3.

```
cp .env.example .env
```

Abra o `.env`, cole a chave depois de `BLIP_KEY=` e salve. Depois:

```
python3 teste_blip.py
```

No Windows (Git Bash), use `python` no lugar de `python3`.
O resultado não mostra a chave e esconde nomes de atendentes e dados de clientes.

O segundo teste mostra até onde vai o histórico e se o cadastro do cliente tem telefone (só contagens):

```
python3 teste_clientes.py
```

O terceiro teste confere o histórico antigo e a conta "de quem é a vez" (`relogio.py`). Lê só o horário
e o lado de cada mensagem, nunca mostra o texto:

```
python3 teste_conversas.py
```

Testes da conta: `python3 -m unittest`
