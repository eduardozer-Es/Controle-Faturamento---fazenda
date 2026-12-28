"""IA e WhatsApp de mentira para os testes."""
import io, json, os
from fastapi import FastAPI, Request, Response
from PIL import Image
app = FastAPI()
E = {"ia": [], "pedidos": [], "enviadas": [], "falhas_ia": 0, "cor": 0, "cccv": None, "graph": 0, "lidas": 0, "audio": {}, "cacau": None, "boi": None, "imagens": 0, "sem_imagem": False}
def item(**k):
    b = dict(descricao="", valor=0, data="", categoria="Outros custos", categoria_sugerida="", grupo_sugerido="nenhum",
             atividade="Geral", contraparte="", forma_pagamento="nao_informado", beneficiario="nenhum", quantidade=0,
             unidade="nenhuma", preco_unitario=0, tipo_cafe="", duvida="", itens=[],
             parcelas=1, primeira_parcela="", meeiro_acao="nenhuma", meeiro="nao_informado", dividir_meeiro=False, emprestimo=[])
    if "emprestimo" in k: k["emprestimo"] = [{**dict(acao="pegou", qual="nao_informado", juros=-1, juros_periodo="nao_informado", iof=0, seguro=0, custos="nao_informado", vencimento="", prazo_meses=0), **k["emprestimo"]}]
    b.update(k); return b
def filtros(**k):
    if "emprestimo" in k: k["emprestimo"] = [{**dict(qual="todos", quando=[], valor=0, juros=-1, juros_periodo="nao_informado", iof=0, seguro=0, custos="nao_informado"), **k["emprestimo"], "quando": [{**dict(meses=0, dias=0, data=""), **q} for q in k["emprestimo"].get("quando", [])]}]
    return {**dict(tipo="total", grupos=[], categorias=[], atividade="todas", beneficiario="todos", lancado_por="todos", forma_pagamento="todas",
                   palavra="", periodo="datas", de="2025-01-01", ate="2025-12-31", dividir_por="nada", ordem="recentes", meeiro="todos",
                   periodo2="nenhum", de2="", ate2="", grafico=False, emprestimo=[]), **k}
def livre(**k):
    return {**dict(possivel=True, titulo="Teste", explicacao="Somei tudo.", sql="SELECT 1", colunas=[], grafico="nenhum"), **k}
@app.post("/controle")
async def controle(r: Request):
    c = await r.json()
    if c.get("limpar"): E["enviadas"].clear(); E["pedidos"].clear()
    if c.get("esquece"): E["ia"].clear()  # respostas que sobraram na fila
    if "ia" in c: E["ia"].append({"intencao": c.get("intencao", "lancamento"), "lancamentos": [item(**i) for i in c["ia"]]})
    if "consulta" in c: E["ia"] += [{"intencao": c.get("intencao", "pergunta"), "lancamentos": []}, filtros(**c["consulta"])]
    if "livre" in c: E["ia"] += [{"intencao": "pergunta", "lancamentos": []}, filtros(tipo="livre", grafico=c.get("pediu", False)), *[livre(**x) for x in c["livre"]]]
    if "sem_imagem" in c: E["sem_imagem"] = c["sem_imagem"]
    if "falhas" in c: E["falhas_ia"] = c["falhas"]
    if "cor" in c: E["cor"] = c["cor"]
    for k in ("cccv", "cacau", "boi"):
        if k in c: E[k] = c[k]
    if "audio" in c: E["audio"] = c["audio"]  # o que o proximo audio "diz"
    if "graph" in c: E["graph"] = c["graph"]  # codigo de erro que o WhatsApp vai devolver
    return {"enviadas": E["enviadas"], "pedidos": E["pedidos"], "restam": len(E["ia"]), "lidas": E["lidas"]}
@app.post("/v1/messages")
async def ia(r: Request):
    c = await r.json()
    assert c["model"] == "modelo-de-teste" and r.headers["versao-da-api"] == "1"
    if E["falhas_ia"] > 0:
        E["falhas_ia"] -= 1; return Response(status_code=529, content="{}")
    E["pedidos"].append(c)
    resp = E["ia"].pop(0)
    return {"stop_reason": "end_turn", "content": [{"type": "thinking", "thinking": "", "signature": "x"},
            {"type": "text", "text": json.dumps(resp)}], "usage": {"input_tokens": 1500, "output_tokens": 200}}
@app.post("/graph/{num}/messages")
async def envia(num: str, r: Request):
    c = await r.json()
    if E["graph"]: return Response(status_code=E["graph"], content='{"error":{"code":131047,"message":"fora da janela"}}')
    assert r.headers["authorization"] == "Bearer TOKEN"
    if c["type"] == "image": assert c["image"]["id"] == f"img{E['imagens']}" and len(c["image"].get("caption", "").encode("utf-16-le")) // 2 <= 1024
    if c["type"] == "interactive":
        assert len(c["interactive"]["body"]["text"]) <= 1024 and len(c["interactive"].get("footer", {}).get("text", "")) <= 60
        a = c["interactive"]["action"]
        if c["interactive"]["type"] == "list":
            rs = a["sections"][0]["rows"]; assert 1 <= len(rs) <= 10 and all(len(x["title"].encode("utf-16-le")) // 2 <= 24 for x in rs) and len(a["button"]) <= 20
            a["buttons"] = [{"reply": x} for x in rs]
        bs = a["buttons"]
        assert c["interactive"]["type"] == "list" or 1 <= len(bs) <= 3 and all(1 <= len(b["reply"]["title"].encode("utf-16-le")) // 2 <= 20 for b in bs)
    c["wamid"] = f"wamid.saida{len(E['enviadas'])}-{id(c)}"
    E["enviadas"].append(c)
    return {"messages": [{"id": c["wamid"]}]}
@app.post("/graph/{num}/media")
async def sobe(num: str, r: Request):
    if E["sem_imagem"]: return Response(status_code=400, content='{"error":{"code":131053,"message":"arquivo recusado"}}')
    b = await r.body(); i = b.index(b"\x89PNG"); png = b[i:b.index(b"IEND", i) + 8]
    assert r.headers["authorization"] == "Bearer TOKEN" and b'name="messaging_product"\r\n\r\nwhatsapp' in b and b'filename="grafico.png"\r\nContent-Type: image/png' in b
    im = Image.open(io.BytesIO(png)); assert im.mode == "RGB" and im.width == 1080 and 300 < im.height < 1400 and len(png) < 1_000_000
    E["imagens"] += 1
    if os.getenv("GUARDA_GRAFICOS"): open(f"{os.environ['GUARDA_GRAFICOS']}/{E['imagens']:02d}.png", "wb").write(png)
    return {"id": f"img{E['imagens']}"}
@app.get("/graph/arquivo/{nome}")
def arquivo(nome: str):
    if nome.startswith("voz"): return Response(json.dumps(E["audio"]), media_type="audio/ogg")
    b = io.BytesIO(); Image.new("RGB", (3000, 1200), (E["cor"], 200, 90)).save(b, "JPEG"); return Response(b.getvalue(), media_type="image/jpeg")
@app.get("/graph/{media}")
def media(media: str):
    return {"url": f"http://127.0.0.1:9100/graph/arquivo/{media}", "mime_type": "image/jpeg", "file_size": 1000}

CABECA = ("<td class='vlinha'  style='font-size: 12px; padding: 5px;'>Bebida \"dura\", bica corrida, máx. de 20% de \"cata\", mín. de 30% de peneira 17 acima</td>"
          "<td class='vlinha'  style='font-size: 12px; padding: 5px;'>Bebida \"rio\", bica corrida, máx. de 30% de \"cata\", mín. de 30% de peneira 17 acima</td>"
          "<td class='vlinha'  style='font-size: 12px; padding: 5px;'>Bica corrida, tipo 7/8, com até 13% de umidade e até 5% de broca</td>")
def pagina_cccv(mes, dias, cabeca=CABECA):
    """Pagina no mesmo formato da do CCCV. dias = {"24": ["1.605,00", "1.147,00", "817,00"]} (dura, rio, conilon)"""
    n = cabeca.count("<td")
    linhas = "".join(f"""<tr class='par linha'>
        <td class="vlinha" style="text-align: center; padding: 0px 5px 0px 5px;">{d}</td>
        {"".join(f"<td class='vlinha' style='text-align: center;'>{v}</td>" for v in dias.get(str(d), ["-"] * n))}
        </tr>""" for d in range(1, 32))
    return f"""<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.0 Strict//EN"><html><head><meta http-equiv="Content-Type" content="text/html; charset=utf-8" />
    <script>if (1 < 2) document.write("<tr><td>9</td></tr>");</script></head><body><img src="/x.png" alt="">
    <h5 style="margin-bottom: 10px;"><strong>Cotação do café referente ao mês de {mes} </strong></h5>
    <table class="tabela big"><thead><tr class="topo-table"><th colspan="7">&nbsp;</th></tr>
    <tr class="linha"><th>&nbsp;</th><th colspan="2">Arábica</th><th colspan="1">Conilon</th></tr></thead><tbody>
    <tr class="tabela-title linha"><td>&nbsp;</td><td colspan="2">2026/2027</td><td colspan="1">2026/2027</td></tr>
    <tr class="linha impar"><td class="vlinha">Dia</td>{cabeca}</tr>{linhas}
    <tr class='linha'><td>Média Mensal</td><td>1.508,56</td><td>1.081,00</td><td>796,67</td></tr></tbody></table>
    <p>Valores expressos em Reais</p></body></html>"""
@app.get("/cccv")
def cccv():
    E["lidas"] += 1
    if E["cccv"] is None: return Response(status_code=503)
    if "bruto" in E["cccv"]: return Response(E["cccv"]["bruto"], media_type="text/html")
    return Response(pagina_cccv(**E["cccv"]), media_type="text/html; charset=UTF-8")

def pagina_cacau(dias):
    """Como a do Noticias Agricolas: um bloco por dia, com o convencional e depois o certificado. dias = {"23/12/2026": "1.201,00"}"""
    return "<html><body><script>var x = 'Fechamento: 01/01/2020 ES 9,99';</script><h1>Cotação Cacau BR</h1>" + "".join(f"""
    <div class="cotacao"><div class="info"><div class="fechamento">Fechamento: {d}</div><div class="fonte">Fonte: <a href="#">Mercado do Cacau</a></div></div>
    <table class="cot-fisicas"><thead><tr><th>UF</th><th>Preço (R$)</th><th>Variação (%)</th><th>Unidade</th></tr></thead><tbody>
    <tr><td colspan="4"><strong>Convencional</strong></td></tr><tr><td>BA</td><td>265,00</td><td>-1,85</td><td>Arroba</td></tr>
    <tr><td>ES</td><td>{v}</td><td class="down">-1,48</td><td>Sc</td></tr><tr><td>PA</td><td>18,00</td><td>0,00</td><td>Kg</td></tr>
    <tr><td colspan="4">Certificado (Base Indústrias)</td></tr><tr><td>ES</td><td>1.472,00</td><td>-1,74</td><td>Sc</td></tr></tbody></table></div>""" for d, v in dias.items()) + "</body></html>"
def pagina_boi(dia, castrado="383,77", inteiro="379,53"):
    return f"""<html><body><p>Consulte a cotação diária abaixo:</p><table><tbody>
    <tr><td><strong>Preço recebido pelo produtor</strong></td><td colspan="3">{dia}</td></tr>
    <tr><td>Preço da Arroba</td><td>Mínimo</td><td>Médio</td><td>Máximo</td></tr>
    <tr><td>Boi Gordo Castrado</td><td>R$ 380,00</td><td>R$&nbsp;{castrado}</td><td>R$ 395,00</td></tr>
    <tr><td>Boi Gordo Inteiro</td><td>R$ 360,00</td><td>R$ {inteiro}</td><td>R$ 385,00</td></tr>
    <tr><td>Vaca Gorda</td><td>R$ 355,00</td><td>R$ 360,83</td><td>R$ 370,00</td></tr></tbody></table><p>Fonte: Mercado Agrícola/Incaper</p></body></html>"""
@app.get("/cacau")
def cacau(): return Response(status_code=503) if E["cacau"] is None else Response(pagina_cacau(E["cacau"]), media_type="text/html; charset=UTF-8")
@app.get("/boi")
def boi(): return Response(status_code=403) if E["boi"] is None else Response(pagina_boi(**E["boi"]), media_type="text/html; charset=UTF-8")
