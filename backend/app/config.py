"""Configuração: variáveis do ambiente ou do arquivo .env da raiz do projeto."""
import os
import pathlib

RAIZ = pathlib.Path(__file__).resolve().parents[2]


def ler_env(nome: str, padrao: str = "") -> str:
    if os.getenv(nome):
        return os.environ[nome]
    arquivo = RAIZ / ".env"
    if arquivo.is_file():
        for linha in arquivo.read_text(encoding="utf-8-sig").splitlines():
            campo, igual, valor = linha.partition("=")
            if igual and campo.strip() == nome and valor.strip():
                return valor.strip().strip("\"'")
    return padrao
