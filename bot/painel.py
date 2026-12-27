"""O painel da fazenda: uma pagina que mostra um retrato das contas, tirado na hora em que a pessoa escreve "painel".

O retrato fica guardado, nao muda mais e abre por 30 dias: cada pedido gera outro, com outro link. Quem abre:
  internet   (e assim que nasce) quem recebeu o link: ele so vai para numero autorizado, e fica preso aos aparelhos que
             abrirem no primeiro dia. Encaminhado para outra pessoa depois disso, nao abre
  tailscale  o mesmo, e so em aparelho que esta no Tailscale da fazenda; para o resto da internet, "Not Found"
  desligado  ninguem
So quem administra muda isso, pelo WhatsApp. A chave do link vem depois do #, que o navegador nao manda na visita, e o banco
guarda so o resumo (HMAC) dela: quem ler a tabela, ou a copia de seguranca, nao consegue montar o link.
"""
import base64
import gzip
import hashlib
import hmac
import io
import json
import os
import re
import secrets
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from fastapi import Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from PIL import Image, ImageOps

import emprestimo

AQUI = Path(__file__).with_name("painel_web")
MODOS = ("internet", "tailscale", "desligado")
COOKIE = "__Host-aparelho"    # o prefixo obriga o navegador a so aceitar com https e so deste endereco
APARELHOS_MAX, APARELHOS_HORAS = 3, 24  # quantos aparelhos cada link aceita, e por quanto tempo aceita um novo
VALE_DIAS = 30                          # depois disso o link nao abre nem no aparelho que ja abria, e a copia e apagada (fn_apagar_retratos)


# --------------------------------------------------------------------- dados

def simples(v):
    if isinstance(v, Decimal):
        return float(v)
    return v.isoformat() if isinstance(v, (date, datetime)) else v


def linhas(con, sql, *valores):
    return [{k: simples(v) for k, v in r.items() if v is not None} for r in con.execute(sql, valores)]


def dados(con, nome, agora):
    """Tudo que a pagina precisa, de uma vez: ela mesma filtra o periodo e soma. O registro (/log) nao entra aqui."""
    return {
        "nome": nome, "agora": agora.isoformat(timespec="minutes"),
        "lancamentos": linhas(con, """
            SELECT v.id AS i, coalesce(l.compra_id, v.id) AS k, v.data AS d, v.grupo AS g, v.categoria AS c, v.atividade AS a, v.valor AS v,
                   v.descricao AS t, v.contraparte AS l, v.forma_pagamento AS p, v.beneficiario AS r, v.lancado_por AS q, v.parcela AS n,
                   v.parcelas AS de, CASE WHEN right(v.comprovante_path, 4) = '.pdf' THEN 'pdf' WHEN v.comprovante_path IS NOT NULL THEN 'foto' END AS f
              FROM vw_lancamentos v JOIN lancamentos l ON l.id = v.id ORDER BY v.data DESC, v.id DESC"""),
        "vencer": linhas(con, """SELECT data AS d, valor AS v, descricao AS t, categoria AS c, contraparte AS l, parcela AS n, parcelas AS de
                                   FROM vw_a_vencer ORDER BY data, id"""),
        "compras": linhas(con, "SELECT lancamento_id AS k, data AS d, produto AS t, quantidade AS n, unidade AS u, valor AS v, loja AS l FROM consulta.compras ORDER BY data DESC, produto"),
        "vendas": linhas(con, "SELECT lancamento_id AS k, data AS d, produto AS t, atividade AS a, quantidade AS n, unidade AS u, valor AS v, comprador AS l FROM consulta.vendas ORDER BY data DESC"),
        "precos": linhas(con, "SELECT dia AS d, produto AS t, unidade AS u, preco AS v FROM consulta.precos WHERE dia > %s::date - 200 ORDER BY dia", agora.date()),
        "meeiros": linhas(con, "SELECT nome, colheu, parte_kg, levou, devolveu, acertou_kg, saldo_kg, gastos, parte_rs, trabalho, recebeu, pagou, acertou_rs, saldo_rs FROM vw_meeiro ORDER BY nome"),
        "meeiro": linhas(con, "SELECT data AS d, meeiro AS m, acao AS x, kg, valor AS v FROM consulta.meeiro ORDER BY data DESC LIMIT 60"),
        "emprestimos": emprestimo.para_painel(con, agora.date()),
        "pendentes": linhas(con, """SELECT r.criado_em::date AS d, p.nome AS q, r.dados->>'descricao' AS t, (r.dados->>'valor')::numeric AS v
                                      FROM bot_rascunhos r JOIN pessoas p ON p.id = r.pessoa_id
                                     WHERE r.estado IN ('aguardando','corrigindo','aguardando_admin') ORDER BY r.criado_em DESC LIMIT 20"""),
    }


# --------------------------------------------------------------------- retratos

def resumo(chave):
    return hmac.new(os.environ["WEBHOOK_SENHA"].encode(), b"painel:" + chave.encode(), hashlib.sha256).hexdigest()


def novo_retrato(con, pessoa, agora):
    """Guarda as contas de agora e devolve a chave do link."""
    chave = secrets.token_urlsafe(32)
    corpo = json.dumps(dados(con, pessoa["nome"], agora), ensure_ascii=False, separators=(",", ":")).encode()
    con.execute("INSERT INTO painel_retratos (pessoa_id, link_resumo, dados) VALUES (%s,%s,%s)", (pessoa["id"], resumo(chave), gzip.compress(corpo)))
    return chave


def retrato(con, cabecalhos, aparelho):
    """(dados, motivo): os dados do retrato desta chave, neste aparelho, ou por que nao abre.

    Se a pessoa que pediu perder a permissao, os links dela param de abrir."""
    chave = cabecalhos.get("authorization", "").removeprefix("Bearer ")
    if not re.fullmatch(r"[\w-]{43}", chave):
        return None, "cancelado"
    r = con.execute("""SELECT r.id, r.dados, r.aparelhos, r.criado_em > now() - make_interval(days => %s) AS vale FROM painel_retratos r JOIN pessoas p ON p.id = r.pessoa_id
                        WHERE r.link_resumo=%s AND r.cancelado_em IS NULL AND p.ativo AND (p.admin OR p.pode_consultar)""", (VALE_DIAS, resumo(chave))).fetchone()
    if not r:
        return None, "cancelado"
    if not r["vale"]:
        return None, "vencido"
    deste = resumo("aparelho:" + aparelho)
    if deste not in r["aparelhos"] and not con.execute(
            """UPDATE painel_retratos SET aparelhos = aparelhos || %s::text
                WHERE id=%s AND cardinality(aparelhos) < %s AND criado_em > now() - make_interval(hours => %s)""",
            (deste, r["id"], APARELHOS_MAX, APARELHOS_HORAS)).rowcount:
        return None, "outro aparelho"
    return bytes(r["dados"]), None


# --------------------------------------------------------------------- quem abre

modo_atual = [None]


def modo(con):
    if modo_atual[0] is None:
        r = con.execute("SELECT valor FROM bot_config WHERE chave='painel'").fetchone()
        modo_atual[0] = r["valor"] if r and r["valor"] in MODOS else "internet"
    return modo_atual[0]


def guardar(con, chave, valor):
    if chave == "painel":
        modo_atual[0] = valor
    con.execute("""INSERT INTO bot_config (chave, valor) VALUES (%s, %s)
                   ON CONFLICT (chave) DO UPDATE SET valor=EXCLUDED.valor, quando=now()""", (chave, valor))


def pelo_tailscale(cabecalhos):
    """O Tailscale poe o nome da conta no que vem de dentro da rede dele, e apaga esse cabecalho se alguem tentar mandar pronto.
    O que vem da internet, pelo Funnel, chega sem. O bot so escuta em 127.0.0.1, entao nada chega sem passar por ele."""
    return bool(cabecalhos.get("tailscale-user-login")) and "tailscale-funnel-request" not in cabecalhos


# --------------------------------------------------------------------- paginas

def seguranca(html):
    """So roda o script que veio no proprio arquivo, e nada vem de fora nem vai para fora."""
    scripts = " ".join(f"'sha256-{base64.b64encode(hashlib.sha256(s.encode()).digest()).decode()}'"
                       for s in re.findall(r"<script>(.*?)</script>", html, re.S))
    return (f"default-src 'none'; script-src {scripts}; style-src 'unsafe-inline'; img-src 'self' blob:; font-src 'self'; connect-src 'self'; "
            "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def rotas(app, banco, pasta):
    pagina = (AQUI / "index.html").read_text()
    fixos = {"fonte.woff2": ("font/woff2", (AQUI / "fonte.woff2").read_bytes()), "icone.png": ("image/png", (AQUI / "icone.png").read_bytes())}
    base = {"X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex, nofollow",
            "Strict-Transport-Security": "max-age=31536000", "Cache-Control": "no-store", "Cross-Origin-Resource-Policy": "same-origin"}
    regras = seguranca(pagina)

    def le_modo():
        with banco.connection(timeout=10) as con:
            return modo(con)

    def nao_existe():
        return JSONResponse({"detail": "Not Found"}, 404)

    @app.middleware("http")
    async def porta(request: Request, seguir):
        """Antes de tudo: quem nao deveria saber do painel recebe a mesma resposta de um endereco que nao existe."""
        if request.url.path == "/painel" or request.url.path.startswith("/painel/"):
            m = modo_atual[0] or await run_in_threadpool(le_modo)
            if m == "desligado" or m == "tailscale" and not pelo_tailscale(request.headers):
                return nao_existe()
        return await seguir(request)

    @app.get("/painel")
    def sem_barra():
        return Response(status_code=308, headers={**base, "Location": "/painel/"})

    @app.get("/painel/")
    def inicio():
        return Response(pagina, headers={**base, "Content-Security-Policy": regras}, media_type="text/html; charset=utf-8")

    @app.get("/painel/retrato.json")
    def pega_retrato(request: Request):
        aparelho = request.cookies.get(COOKIE, "")
        if not re.fullmatch(r"[\w-]{43}", aparelho):
            aparelho = secrets.token_urlsafe(32)
        with banco.connection(timeout=10) as con:
            corpo, motivo = retrato(con, request.headers, aparelho)
        if not corpo:
            return JSONResponse({"erro": motivo}, 403, base)
        r = Response(corpo, headers={**base, "Content-Encoding": "gzip"}, media_type="application/json")
        r.set_cookie(COOKIE, aparelho, max_age=400 * 86400, path="/", secure=True, httponly=True, samesite="lax")  # renova a cada visita
        return r

    @app.get("/painel/foto/{lancamento}")
    def foto(request: Request, lancamento: int):
        """So a foto de um lancamento que esta no retrato desta chave."""
        with banco.connection(timeout=10) as con:
            corpo, _ = retrato(con, request.headers, request.cookies.get(COOKIE) or secrets.token_urlsafe(32))
            if not corpo or not any(li["i"] == lancamento and li.get("f") for li in json.loads(gzip.decompress(corpo))["lancamentos"]):
                return nao_existe()
            r = con.execute("SELECT comprovante_path FROM lancamentos WHERE id=%s", (lancamento,)).fetchone()
        arq = r and r["comprovante_path"] and (pasta / r["comprovante_path"]).resolve()
        if not arq or not arq.is_relative_to(pasta.resolve()) or not arq.is_file():
            return nao_existe()
        if arq.suffix == ".pdf":
            return Response(arq.read_bytes(), headers=base, media_type="application/pdf")
        im = ImageOps.exif_transpose(Image.open(arq)).convert("RGB")
        im.thumbnail((1600, 1600))
        b = io.BytesIO()
        im.save(b, "JPEG", quality=85)
        return Response(b.getvalue(), headers=base, media_type="image/jpeg")

    @app.get("/painel/{nome}")
    def fixo(nome: str):
        if nome not in fixos:
            return nao_existe()
        tipo, corpo = fixos[nome]
        return Response(corpo, headers={**base, "Cache-Control": "private, max-age=604800"}, media_type=tipo)
