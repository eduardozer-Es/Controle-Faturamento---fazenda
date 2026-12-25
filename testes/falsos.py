"""IA e WhatsApp de mentira para os testes."""
import io, json
from fastapi import FastAPI, Request, Response
from PIL import Image
app = FastAPI()
E = {"ia": [], "pedidos": [], "enviadas": [], "falhas_ia": 0, "cor": 0}
def item(**k):
    b = dict(descricao="", valor=0, data="", categoria="Outros custos", categoria_sugerida="", grupo_sugerido="nenhum",
             atividade="Geral", contraparte="", forma_pagamento="nao_informado", beneficiario="nenhum", quantidade=0,
             unidade="nenhuma", preco_unitario=0, tipo_cafe="", duvida="")
    b.update(k); return b
@app.post("/controle")
async def controle(r: Request):
    c = await r.json()
    if c.get("limpar"): E["enviadas"].clear(); E["pedidos"].clear()
    if "ia" in c: E["ia"].append({"intencao": c.get("intencao", "lancamento"), "lancamentos": [item(**i) for i in c["ia"]]})
    if "falhas" in c: E["falhas_ia"] = c["falhas"]
    if "cor" in c: E["cor"] = c["cor"]
    return {"enviadas": E["enviadas"], "pedidos": E["pedidos"], "restam": len(E["ia"])}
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
    assert r.headers["authorization"] == "Bearer TOKEN"
    if c["type"] == "interactive":
        assert len(c["interactive"]["body"]["text"]) <= 1024
        a = c["interactive"]["action"]
        if c["interactive"]["type"] == "list":
            rs = a["sections"][0]["rows"]; assert 1 <= len(rs) <= 10 and all(len(x["title"]) <= 24 for x in rs) and len(a["button"]) <= 20
            a["buttons"] = [{"reply": x} for x in rs]
        bs = a["buttons"]
        assert c["interactive"]["type"] == "list" or 1 <= len(bs) <= 3 and all(1 <= len(b["reply"]["title"]) <= 20 for b in bs)
    c["wamid"] = f"wamid.saida{len(E['enviadas'])}-{id(c)}"
    E["enviadas"].append(c)
    return {"messages": [{"id": c["wamid"]}]}
@app.get("/graph/arquivo/{nome}")
def arquivo(nome: str):
    b = io.BytesIO(); Image.new("RGB", (3000, 1200), (E["cor"], 200, 90)).save(b, "JPEG"); return Response(b.getvalue(), media_type="image/jpeg")
@app.get("/graph/{media}")
def media(media: str):
    return {"url": f"http://127.0.0.1:9100/graph/arquivo/{media}", "mime_type": "image/jpeg", "file_size": 1000}
