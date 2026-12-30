"""API dos Relatórios da Assistência. Sem login: por isso só atende o próprio computador.

Com `./run.sh --link` também atende por um link temporário, mas só para quem abriu o endereço completo,
que traz um código sorteado a cada vez (CODIGO_LINK)."""
from __future__ import annotations

import asyncio
import contextlib
import datetime as dt
import logging
import os
import pathlib
import secrets

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .auvo import AuvoClient
from .blip import BlipClient
from .config import RAIZ, ler_env
from .excel import planilha
from .resumo import montar
from .store import Store
from .sync import Sincronizador

logging.basicConfig(level=logging.INFO)
A_CADA = 3600  # segundos entre sincronizações
DEMO = ler_env("DEMO") == "1"


def criar_sync() -> Sincronizador:
    pasta = pathlib.Path(ler_env("PASTA_DADOS", str(RAIZ / "dados")))
    pasta.mkdir(parents=True, exist_ok=True)
    if DEMO:
        from .demo import criar_demo
        return criar_demo()
    blip = auvo = None
    if ler_env("BLIP_KEY"):
        blip = BlipClient(ler_env("BLIP_KEY"), ler_env("BLIP_URL", "https://chenhsong.http.msging.net/commands"))
    if ler_env("AUVO_API_KEY") and ler_env("AUVO_API_TOKEN"):
        auvo = AuvoClient(ler_env("AUVO_API_KEY"), ler_env("AUVO_API_TOKEN"))
    return Sincronizador(Store(str(pasta / "relatorios.db")), blip, auvo)


@contextlib.asynccontextmanager
async def vida(app: FastAPI):
    app.state.sync = getattr(app.state, "sync", None) or criar_sync()

    async def sempre():
        while True:
            await asyncio.to_thread(app.state.sync.rodar)
            await asyncio.sleep(A_CADA)

    tarefa = asyncio.create_task(sempre())
    yield
    tarefa.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await tarefa


app = FastAPI(title="Relatórios da Assistência", lifespan=vida, docs_url=None, redoc_url=None, openapi_url=None)
LOCAIS = {"localhost", "127.0.0.1", "testserver"}


@app.middleware("http")
async def so_quem_tem_o_link(request: Request, seguir):
    codigo = os.getenv("CODIGO_LINK", "")
    if request.url.hostname in LOCAIS and "cf-connecting-ip" not in request.headers:
        return await seguir(request)
    confere = lambda valor: bool(codigo) and secrets.compare_digest((valor or "").encode(), codigo.encode())
    if confere(request.query_params.get("acesso")):  # guarda o código e tira ele do endereço
        r = RedirectResponse("/", status_code=303)
        r.set_cookie("acesso", codigo, httponly=True, secure=True, samesite="lax")
        return r
    if not confere(request.cookies.get("acesso")):
        return PlainTextResponse("Este link não vale mais ou está incompleto. Peça um novo a quem enviou.", status_code=403)
    return await seguir(request)


app.add_middleware(TrustedHostMiddleware, allowed_hosts=[*LOCAIS, "*.trycloudflare.com"])


def _relatorio(inicio: dt.date, fim: dt.date, *filtros: str) -> dict:
    if fim < inicio:
        raise HTTPException(422, "A data final é antes da inicial.")
    if (fim - inicio).days > 366:
        raise HTTPException(422, "Escolha um período de até 1 ano.")
    return montar(app.state.sync.store, inicio, fim, *filtros)


@app.get("/api/situacao")
def situacao():
    return {**app.state.sync.situacao(), "demo": DEMO}


@app.post("/api/sincronizar", status_code=202)
async def sincronizar(request: Request):
    if request.headers.get("x-requested-with") != "relatorios":  # outro site não consegue mandar este cabeçalho
        raise HTTPException(403, "Pedido recusado.")
    asyncio.get_running_loop().run_in_executor(None, app.state.sync.rodar)
    return {"ok": True}


@app.get("/api/relatorio")
def relatorio(inicio: dt.date, fim: dt.date, fila: str = "", etiqueta: str = "", tipo: str = "", empresa: str = ""):
    return _relatorio(inicio, fim, fila, etiqueta, tipo, empresa)


@app.get("/api/excel")
def excel(inicio: dt.date, fim: dt.date, fila: str = "", etiqueta: str = "", tipo: str = "", empresa: str = ""):
    nome = f"{'DEMO_' if DEMO else ''}assistencia_{inicio}_a_{fim}.xlsx"
    return Response(planilha(_relatorio(inicio, fim, fila, etiqueta, tipo, empresa), DEMO),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{nome}"'})


_tela = RAIZ / "frontend" / "dist"
if _tela.is_dir():
    app.mount("/", StaticFiles(directory=_tela, html=True))
