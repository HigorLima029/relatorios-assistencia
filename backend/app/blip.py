"""Cliente do Blip (atendimento humano), só leitura: todo comando sai com method "get"."""
from __future__ import annotations

import datetime as dt
import json
import re
import urllib.error
import urllib.request
import uuid
from urllib.parse import quote

from .relogio import BRASILIA

DESK = "postmaster@desk.msging.net"
CONTATOS = "postmaster@crm.msging.net"
PAGINA = 100


class BlipError(RuntimeError):
    pass


class _SemRedirecionar(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):  # a chave nunca segue para outro endereço
        return None


_abrir = urllib.request.build_opener(_SemRedirecionar).open


def _enviar(url: str, chave: str, corpo: dict) -> dict:
    pedido = urllib.request.Request(url, data=json.dumps(corpo).encode(), method="POST",
                                    headers={"Content-Type": "application/json", "Authorization": chave})
    try:
        with _abrir(pedido, timeout=60) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        dica = {401: "chave recusada: confira o BLIP_KEY no .env", 429: "muitas consultas seguidas"}.get(e.code, "recusado")
        raise BlipError(f"Blip: HTTP {e.code} ({dica})") from None
    except OSError as e:
        raise BlipError(f"Sem conexão com o Blip ({getattr(e, 'reason', e)})") from None
    except ValueError:
        raise BlipError("O Blip respondeu algo que não é JSON") from None


def quando(texto: str) -> dt.datetime:
    """'2026-12-29T11:06:54.380Z' -> horário de Brasília."""
    return dt.datetime.fromisoformat(re.sub(r"\.\d+", "", texto).replace("Z", "+00:00")).astimezone(BRASILIA)


class BlipClient:
    def __init__(self, chave: str, url: str, enviar=_enviar):
        chave = re.sub(r"^authorization:\s*", "", chave.strip(), flags=re.I)
        if not chave:
            raise BlipError("BLIP_KEY precisa estar no .env")
        self._chave = chave if chave.lower().startswith("key ") else f"Key {chave}"
        self.url = url
        self._enviar = enviar

    def get(self, uri: str, destino: str = DESK) -> dict:
        r = self._enviar(self.url, self._chave, {"id": str(uuid.uuid4()), "to": destino, "method": "get", "uri": uri})
        if not isinstance(r, dict) or r.get("status") != "success":
            motivo = (r.get("reason") if isinstance(r, dict) else None) or {}
            if motivo.get("code") == 67:  # não encontrado: não é falha
                return {}
            raise BlipError(f"Blip: {motivo.get('description', 'resposta inesperada')} (código {motivo.get('code', '?')})")
        return r.get("resource") or {}

    def _paginas(self, uri: str, maximo: int = 50):
        """Itens de todas as páginas, sem repetir. Para no fim ou se o Blip devolver a mesma página."""
        junta, vistos = "&" if "?" in uri else "?", set()
        for pagina in range(maximo):
            itens = self.get(f"{uri}{junta}$skip={pagina * PAGINA}&$take={PAGINA}").get("items") or []
            novos = [i for i in itens if i.get("id") and i["id"] not in vistos]
            vistos.update(i["id"] for i in novos)
            yield from novos
            if not novos or len(itens) < PAGINA:
                return

    def atendimentos(self, inicio: dt.date, fim: dt.date):
        """Histórico (os antigos também) e depois a lista do último mês, que traz os abertos."""
        filtro = (f"storageDate ge datetimeoffset'{inicio}T03:00:00.000Z' and "
                  f"storageDate lt datetimeoffset'{fim + dt.timedelta(days=1)}T03:00:00.000Z'")
        yield from self._paginas(f"/tickets/history/metadata?$filter={quote(filtro)}")
        yield from self._paginas("/tickets")

    def mensagens(self, ticket_id: str, maximo: int = 5) -> list[dict]:
        """Mensagens do cliente deste atendimento (o Blip devolve as de outros atendimentos dele também)."""
        return list(self._paginas(f"/tickets/{ticket_id}/messages?getFromOwnerIfTunnel=true", maximo))

    def contato(self, identidade: str) -> dict:
        return self.get("/contacts/" + quote(identidade, safe="@"), CONTATOS)
