import hashlib, hmac, json, os, re, subprocess, sys, tempfile, time, httpx, psycopg
from psycopg.rows import dict_row
AQUI = os.path.dirname(os.path.abspath(__file__))
pasta = tempfile.mkdtemp()
env = {**os.environ, "BANCO": "host=127.0.0.1 port=5544 dbname=fazenda user=bot", "WHATSAPP_TOKEN": "TOKEN", "WHATSAPP_NUMERO_ID": "149",
       "META_APP_SECRET": "segredo", "WEBHOOK_SENHA": "senha", "IA_CHAVE": "k", "IA_MODELO": "modelo-de-teste", "IA_CABECALHO": "versao-da-api: 1", "IA_EMPRESA": "Empresa de IA", "IA_URL": "http://127.0.0.1:9100",
       "GRAPH_URL": "http://127.0.0.1:9100/graph", "PASTA_COMPROVANTES": pasta, "COTACAO_URL": "http://127.0.0.1:9100/cccv", "CACAU_URL": "http://127.0.0.1:9100/cacau", "BOI_URL": "http://127.0.0.1:9100/boi", "RELOGIO": "0", "PASTA_MODELOS": tempfile.mkdtemp(), "PYTHONPATH": os.path.join(AQUI, "voz_falsa"), "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1"}
os.environ.update(NO_PROXY="127.0.0.1", no_proxy="127.0.0.1")
logf = open("/tmp/bot.log", "w")
dorme = time.sleep  # mais adiante o teste troca o time.sleep do bot, que e o mesmo
def sobe():
    p = subprocess.Popen([sys.executable, "-m", "uvicorn", "app:app", "--port", "8100", "--no-access-log"], cwd=os.path.join(AQUI, "..", "bot"), env=env, stdout=logf, stderr=logf)
    for _ in range(60):
        try:
            if httpx.get("http://127.0.0.1:8100/saude").text == "ok": return p
        except httpx.HTTPError: dorme(.25)
    p.kill(); raise SystemExit(open("/tmp/bot.log").read())
f = subprocess.Popen([sys.executable, "-m", "uvicorn", "falsos:app", "--port", "9100", "--no-access-log"], cwd=AQUI, stdout=logf, stderr=logf)
time.sleep(1.5); b = sobe()
db = psycopg.connect("host=127.0.0.1 port=5544 dbname=fazenda user=postgres", row_factory=dict_row, autocommit=True)
q = lambda s, *a: db.execute(s, a).fetchall()
ANA, JOAO = "5527999990001", "5527911112222"
seq = 0; hoje = time.strftime("%Y-%m-%d"); erros = []
def ctl(**k): return httpx.post("http://127.0.0.1:9100/controle", json=k).json()
def manda(de, tipo, corpo, wid=None, ctx=None, assina="segredo", espera=True, num="149"):
    global seq; seq += 1; wid = wid or f"wamid.in{seq}"
    msg = {"from": de, "id": wid, "timestamp": str(int(time.time())), "type": tipo, tipo: corpo}
    if ctx: msg["context"] = {"id": ctx}
    raw = json.dumps({"object": "whatsapp_business_account", "entry": [{"id": "1", "changes": [{"field": "messages", "value": {"metadata": {"phone_number_id": num}, "messages": [msg]}}]}]}).encode()
    r = httpx.post("http://127.0.0.1:8100/webhook", content=raw, headers={"x-forwarded-host": "PC-Teste.exemplo.ts.net", "x-hub-signature-256": "sha256=" + hmac.new(assina.encode(), raw, hashlib.sha256).hexdigest()})
    if espera:
        for _ in range(200):
            if not q("SELECT 1 FROM bot_mensagens WHERE estado IN ('novo','processando')"): break
            dorme(.05)
    return r.status_code
texto = lambda t, de=ANA, **k: manda(de, "text", {"body": t}, **k)
def ultimas(n=1): return ctl()["enviadas"][-n:]
def corpo(e): return e.get("text", {}).get("body") or e.get("image", {}).get("caption") or e.get("interactive", {}).get("body", {}).get("text") or e.get("reaction", {}).get("emoji")
sem = lambda x: re.sub(r"^[^\w]+ ", "", x)  # tira o emoji da frente do botao
def botao(e, i): b = e["interactive"]["action"]["buttons"][i]["reply"]; return {**b, "title": sem(b["title"])}
def toca(e, i, de=ANA): b = botao(e, i); return manda(de, "interactive", {"type": "button_reply", "button_reply": b})
def ok(nome, cond, extra=""):
    print(("PASSOU  " if cond else "FALHOU  ") + nome, "" if cond else extra)
    if not cond: erros.append(nome)
nl = lambda: q("SELECT count(*) n FROM lancamentos WHERE status='confirmado'")[0]["n"]
try:
    r = httpx.get("http://127.0.0.1:8100/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "senha", "hub.challenge": "123"})
    ok("verificacao da Meta", r.text == "123")
    ok("verificacao com senha errada", httpx.get("http://127.0.0.1:8100/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "x"}).status_code == 403)
    ok("assinatura errada recusada", texto("oi", assina="outro") == 401)
    ok("paginas que nao existem", httpx.get("http://127.0.0.1:8100/docs").status_code == 404 and "(Empresa de IA)" in httpx.get("http://127.0.0.1:8100/privacidade").text)
    texto("oi", de="5511900000000"); ok("numero estranho ignorado", not ctl()["enviadas"] and not q("SELECT 1 FROM bot_mensagens"))
    texto("oi", num="999"); ok("outro numero da empresa ignorado", not ctl()["enviadas"])
    texto("oi", de="552799990001"); ok("aceita sem o nono digito", "foto do comprovante" in corpo(ultimas()[0]))
    # gasto simples
    ctl(ia=[dict(descricao="Diesel do trator", valor=350, data=hoje, categoria="Combustível", contraparte="Posto", forma_pagamento="pix")])
    texto("paguei 350 de diesel no posto, no pix", wid="wamid.A"); e = ultimas()[0]; print(corpo(e), "\n")
    ok("resumo do gasto", "R$ 350,00" in corpo(e) and "Combustível" in corpo(e) and botao(e, 0)["title"] == "Confirmar")
    ok("nada salvo antes de confirmar", nl() == 0)
    toca(e, 0); l = q("SELECT * FROM vw_lancamentos")[0]
    ok("salvou certo", l["valor"] == 350 and l["categoria"] == "Combustível" and l["lancado_por"] == "Ana" and l["safra"] == "2026/27" and corpo(ultimas()[0]) == "✅", l)
    toca(e, 0); ok("tocar duas vezes nao duplica", nl() == 1 and "resolvido" in corpo(ultimas()[0]))
    n = len(ctl()["enviadas"]); texto("paguei 350", wid="wamid.A"); ok("Meta reenviou a mesma mensagem", len(ctl()["enviadas"]) == n)
    # repetido
    ctl(ia=[dict(descricao="Diesel", valor=350, data=hoje, categoria="Combustível")])
    ok("emojis no resumo e nos botoes", "⛽ Combustível" in corpo(e) and "📲 pix" in corpo(e) and [b["reply"]["title"] for b in e["interactive"]["action"]["buttons"]] == ["✅ Confirmar", "✏️ Corrigir", "❌ Cancelar"], corpo(e))
    texto("350 diesel"); e = ultimas()[0]; ok("avisa repetido", "Parece repetido" in corpo(e) and botao(e, 0)["title"] == "Salvar mesmo assim")
    toca(e, 2); ok("cancelar", nl() == 1 and corpo(ultimas()[0]) == "❌")
    # corrigir por botao e por resposta citada
    ctl(ia=[dict(descricao="Frete", valor=200, data=hoje, categoria="Frete")]); texto("200 frete"); e = ultimas()[0]
    toca(e, 1); ctl(ia=[dict(descricao="Frete", valor=280, data=hoje, categoria="Frete", atividade="Cacau")]); texto("é 280 e é do cacau"); e2 = ultimas()[0]
    ped = ctl()["pedidos"][-1]; ok("correcao leva o rascunho", '"valor": "200.00"' in ped["messages"][0]["content"][0]["text"])
    ok("correcao aplicada", "R$ 280,00" in corpo(e2) and "Cacau" in corpo(e2))
    ctl(ia=[dict(descricao="Frete", valor=290, data=hoje, categoria="Frete", atividade="Cacau")]); texto("290", ctx=e2["wamid"]); e3 = ultimas()[0]
    texto("sim"); ok("confirmar escrevendo sim", nl() == 2 and q("SELECT valor FROM lancamentos ORDER BY id DESC LIMIT 1")[0]["valor"] == 290)
    # dois itens, um sem valor
    ctl(ia=[dict(descricao="Adubo", valor=1234.5, data=hoje, categoria="Adubo / fertilizante"), dict(descricao="Diária do Zé", valor=0, data=hoje, categoria="Mão de obra - diárias")])
    texto("adubo 1234,50 e a diaria do ze"); a, d = ultimas(2)
    ok("dois itens, pergunta o valor", "1.234,50" in corpo(a) and "Quanto foi?" in corpo(d))
    ctl(ia=[dict(descricao="Diária do Zé", valor=120, data=hoje, categoria="Mão de obra - diárias", forma_pagamento="dinheiro")]); texto("120 em dinheiro"); toca(ultimas()[0], 0); toca(a, 0)
    ok("os dois salvos", nl() == 4); ok("dinheiro vai para o Caixa", q("SELECT c.nome FROM lancamentos l JOIN contas c ON c.id=l.conta_id WHERE valor=120")[0]["nome"].startswith("Caixa"))
    # vendas
    ctl(ia=[dict(descricao="Venda de café", valor=0, data=hoje, categoria="Venda de café", atividade="Café", quantidade=10, unidade="saca", preco_unitario=900, tipo_cafe="conilon", contraparte="Cooperativa")])
    texto("vendi 10 sacas a 900"); e = ultimas()[0]; print(corpo(e), "\n"); toca(e, 0); v = q("SELECT * FROM vendas_cafe")
    ok("venda de cafe", v and v[0]["sacas"] == 10 and v[0]["preco_saca"] == 900 and q("SELECT valor FROM lancamentos ORDER BY id DESC LIMIT 1")[0]["valor"] == 9000, v)
    ctl(ia=[dict(descricao="Bois", valor=5000, data=hoje, categoria="Venda de gado", atividade="Gado", quantidade=15, unidade="Arroba", preco_unitario=300)])
    texto("vendi 15 arrobas a 300 deu 5000"); e = ultimas()[0]; ok("conta que nao bate avisa", "diferente do valor" in corpo(e), corpo(e)); toca(e, 0)
    ok("venda de gado", q("SELECT * FROM vendas_outras")[0]["unidade"] == "arroba")
    # retirada
    ctl(ia=[dict(descricao="Uso pessoal", valor=500, data=hoje, categoria="Retirada")]); texto("tiraram 500"); e = ultimas()[0]; nomes = [sem(b["reply"]["title"]) for b in e["interactive"]["action"]["buttons"]]
    ok("retirada pergunta de quem, com lista", "de quem" in corpo(e) and nomes == ["Casa", "Ana", "É da fazenda", "Cancelar"], nomes)
    toca(e, 0); e2 = ultimas()[0]; ok("tocar em Casa", "Casa" in corpo(e2) and botao(e2, 0)["title"] == "Confirmar"); toca(e, 1); ok("lista velha nao muda nada", "já foi respondido" in corpo(ultimas()[0])); toca(e2, 0)
    ok("gasto da casa salvo", q("SELECT beneficiario FROM vw_lancamentos ORDER BY id DESC LIMIT 1")[0]["beneficiario"] == "Casa")
    ctl(ia=[dict(descricao="Marmita", valor=60, data=hoje, categoria="Retirada")]); texto("60 marmita"); e = ultimas()[0]
    ctl(ia=[dict(descricao="Marmita", valor=60, data=hoje, categoria="Outros custos")]); toca(e, 2); e2 = ultimas()[0]; ok("tocar em E da fazenda", "Outros custos" in corpo(e2)); toca(e2, 2)
    ctl(ia=[dict(descricao="Uso", valor=61, data=hoje, categoria="Retirada")]); texto("61"); n = len(ctl()["pedidos"]); texto("cancelar"); ok("cancelar escrito durante a pergunta", corpo(ultimas()[0]) == "❌" and len(ctl()["pedidos"]) == n)
    ctl(ia=[dict(descricao="Uso", valor=0, data=hoje, categoria="Frete")]); texto("frete"); toca(ultimas()[0], 0); ok("cancelar quando falta o valor", corpo(ultimas()[0]) == "❌")
    ctl(ia=[dict(descricao="Uso pessoal", valor=505, data=hoje, categoria="Retirada")]); texto("tiraram 505")
    ctl(ia=[dict(descricao="Uso pessoal", valor=505, data=hoje, categoria="Retirada", beneficiario="Ana")]); texto("eu"); toca(ultimas()[0], 0)
    ok("retirada salva", q("SELECT beneficiario FROM vw_lancamentos ORDER BY id DESC LIMIT 1")[0]["beneficiario"] == "Ana")
    # foto
    ctl(ia=[dict(descricao="Vacina aftosa", valor=410, data=hoje, categoria="Vacina / veterinário", atividade="Gado", contraparte="Agro X")])
    manda(ANA, "image", {"id": "m1", "mime_type": "image/jpeg"}); e = ultimas()[0]; p = ctl()["pedidos"][-1]["messages"][0]["content"]
    ok("foto vai para a IA", p[0]["type"] == "image" and len(p) == 2); toca(e, 0)
    l = q("SELECT * FROM lancamentos ORDER BY id DESC LIMIT 1")[0]; ok("comprovante guardado", os.path.isfile(os.path.join(pasta, l["comprovante_path"])))
    n = len(ctl()["pedidos"]); manda(ANA, "image", {"id": "m1"}); ok("mesma foto de novo", "já foi lançado" in corpo(ultimas()[0]) and len(ctl()["pedidos"]) == n)
    # mesma foto duas vezes sem confirmar, depois confirma as duas
    ctl(cor=99); [ctl(ia=[dict(descricao="Peça", valor=77, data=hoje, categoria="Outros custos", contraparte=x)]) for x in ("A", "B")]
    manda(ANA, "image", {"id": "m2"}); e1 = ultimas()[0]; manda(ANA, "image", {"id": "m2"}); e2 = ultimas()[0]; n = nl(); toca(e1, 0); toca(e2, 0)
    ok("foto em dobro barrada na confirmacao", nl() == n + 1 and "já tinha sido lançado" in corpo(ultimas()[0]))
    # pessoas e categoria nova
    texto("/pessoa João 27 91111-2222"); ok("cadastra pessoa", q("SELECT whatsapp FROM pessoas WHERE nome='João'")[0]["whatsapp"] == JOAO)
    ctl(ia=[dict(descricao="Conta de internet", valor=99.9, data=hoje, categoria="NOVA", categoria_sugerida="internet", grupo_sugerido="custeio")])
    texto("99,90 internet", de=JOAO); e = ultimas()[0]; ok("categoria nova pede aprovacao", botao(e, 0)["title"] == "Pedir e salvar" and "categoria nova" in corpo(e)); n = nl(); toca(e, 0, JOAO)
    adm = ultimas()[0]; ok("administrador recebe o pedido", adm["to"] == ANA and nl() == n); toca(adm, 0, JOAO); ok("so administrador aprova", nl() == n)
    toca(adm, 0); u = q("SELECT categoria, lancado_por FROM vw_lancamentos ORDER BY id DESC LIMIT 1")[0]; ok("aprovada e salva", u == {"categoria": "Internet", "lancado_por": "João"}, u)
    ctl(ia=[dict(descricao="Festa", valor=50, data=hoje, categoria="NOVA", categoria_sugerida="Festa", grupo_sugerido="custeio")]); texto("festa 50", de=JOAO); toca(ultimas()[0], 0, JOAO); toca(ultimas()[0], 1)
    av = ultimas()[0]; ok("categoria recusada volta para a pessoa", av["to"] == JOAO and "Qual categoria" in corpo(av))
    ctl(ia=[dict(descricao="Festa", valor=50, data=hoje, categoria="Outros custos")]); texto("outros", de=JOAO); toca(ultimas()[0], 0, JOAO); ok("salva com outra categoria", q("SELECT categoria FROM vw_lancamentos ORDER BY id DESC LIMIT 1")[0]["categoria"] == "Outros custos")
    n = nl(); ctl(ia=[dict(descricao="X", valor=11, data=hoje, categoria="Frete")]); texto("11 frete", de=JOAO); e = ultimas()[0]; toca(e, 0, ANA); ok("um nao confirma o do outro", nl() == n)
    ctl(ia=[], intencao="conversa"); texto("/pessoas", de=JOAO); ok("comando so para administrador", "Ana" not in corpo(ultimas()[0]))
    # apagar
    texto("apagar o último", de=ANA); e = ultimas()[0]; n = nl(); toca(e, 0); ok("apagar o ultimo", nl() == n - 1 and corpo(ultimas()[0]) == "🗑️")
    titulos = lambda e: [sem(b["reply"]["title"]) for b in e["interactive"]["action"]["buttons"]]; descr = lambda e: [b["reply"].get("description", "") for b in e["interactive"]["action"]["buttons"]]
    q("INSERT INTO pessoas (nome, whatsapp) VALUES ('Tio','5527955556666') RETURNING 1"); TIO = "5527955556666"
    ctl(ia=[], intencao="desfazer"); texto("tira aquele que eu lancei errado", de=TIO); ok("dito de outro jeito, a IA reconhece", "não tem nenhum" in corpo(ultimas()[0]))
    texto("apagar", de=TIO); ok("apagar sem ter nada", "não tem nenhum" in corpo(ultimas()[0]))
    def lanca(v, de): ctl(ia=[dict(descricao=f"Teste {v}", valor=v, data=hoje, categoria="Frete")]); texto(f"{v} frete", de=de); toca(ultimas()[0], 0, de)
    lanca(71, TIO); lanca(72, TIO); n = nl(); c = len(ctl()["pedidos"])
    texto("apagar o último", de=TIO); e = ultimas()[0]; ok("ultimo: mostra o ultimo e oferece os outros", "R$ 72,00" in corpo(e) and titulos(e) == ["Apagar", "Deixar como está", "Ver outros"], corpo(e)); toca(e, 0, TIO)
    texto("Apagar o último.", de=TIO); e = ultimas()[0]; ok("de novo: mostra o que sobrou", "R$ 71,00" in corpo(e) and titulos(e) == ["Apagar", "Deixar como está"]); toca(e, 0, TIO)
    ok("apagou os dois, sem gastar com a IA", nl() == n - 2 and len(ctl()["pedidos"]) == c)
    lanca(73, TIO); lanca(74, TIO); n = nl()
    ctl(ia=[dict(descricao="Outro", valor=75, data=hoje, categoria="Frete")]); texto("75 frete", de=TIO); toca(ultimas()[0], 1, TIO)  # deixou uma correcao aberta
    texto("quero apagar o segundo", de=TIO); e = ultimas()[0]; ok("no meio de uma correcao: lista os dele e o que falta salvar", titulos(e) == ["R$ 75,00", "R$ 74,00", "R$ 73,00"] and "Ainda não salvo" in descr(e)[0] and "Ana" not in str(descr(e)), [titulos(e), descr(e)])
    toca(e, 2, TIO); e2 = ultimas()[0]; ok("escolhe na lista", "R$ 73,00" in corpo(e2) and "Lançado por" not in corpo(e2)); toca(e2, 0, TIO); ok("apaga o escolhido", nl() == n - 1 and q("SELECT status FROM lancamentos WHERE valor=74")[0]["status"] == "confirmado")
    toca(e, 2, TIO); ok("escolher um ja apagado", "já estava apagado" in corpo(ultimas()[0])); toca(e, 0, TIO); ok("cancela o que nao foi salvo", corpo(ultimas()[0]) == "❌")
    alheio = q("SELECT l.id FROM lancamentos l JOIN pessoas p ON p.id=l.lancado_por_id WHERE p.nome='Ana' AND l.status='confirmado' LIMIT 1")[0]["id"]; n = nl()
    for a in ("ve", "del"): manda(TIO, "interactive", {"type": "button_reply", "button_reply": {"id": f"{a}:{alheio}", "title": "x"}})
    ok("um nao ve nem apaga o do outro", nl() == n and "já estava apagado" in corpo(ultimas()[0]))
    texto("apagar"); e = ultimas()[0]; ok("administrador ve os de todos, com o nome", titulos(e)[0] == "R$ 74,00" and "Tio" in descr(e)[0] and len(titulos(e)) <= 10, [titulos(e), descr(e)])
    toca(e, 0); e = ultimas()[0]; ok("mostra de quem e", "Lançado por Tio" in corpo(e)); toca(e, 0); ok("administrador apaga o do tio, e fica no registro", nl() == n - 1 and q("SELECT nome, detalhe FROM bot_log WHERE acao='apagou' ORDER BY id DESC LIMIT 1") == [{"nome": "Ana", "detalhe": "lançado por Tio"}])
    q("UPDATE pessoas SET ativo=false WHERE nome='Tio' RETURNING 1")
    ctl(consulta=dict(tipo="resumo", periodo="este_mes")); texto("quanto gastei esse mes?"); ok("pergunta", "Resumo da fazenda" in corpo(ultimas()[0]) and "Gastos: R$" in corpo(ultimas()[0]))
    # audio
    fala = lambda de=ANA, **a: (ctl(audio=a), manda(de, "audio", {"id": "voz1", "mime_type": "audio/ogg; codecs=opus", "voice": True}))
    ctl(ia=[dict(descricao="Roçada", valor=450, data=hoje, categoria="Mão de obra - diárias", forma_pagamento="dinheiro")]); fala(texto="Paguei quatrocentos e cinquenta de roçada, em dinheiro.")
    x, y, e = ultimas(3); ult = json.load(open(env["PASTA_MODELOS"] + "/ultimo"))
    ok("audio: avisa que chegou, mostra o que ouviu e o resumo", corpo(x) == "👂" and "Ouvi: _Paguei quatrocentos e cinquenta de roçada" in corpo(y) and "R$ 450,00" in corpo(e) and botao(e, 0)["title"] == "Confirmar", [corpo(x), corpo(y), corpo(e)])
    ok("audio: a IA recebe o texto", "quatrocentos e cinquenta" in ctl()["pedidos"][-1]["messages"][0]["content"][0]["text"])
    ok("audio: usa os nomes da familia e nao guarda o arquivo", "João" in ult["palavras"] and "Ana" in ult["palavras"] and not os.path.exists(ult["caminho"]), ult)
    n = nl(); fala(texto="Sim."); ok("audio: confirma falando sim", nl() == n + 1 and corpo(ultimas()[0]) == "✅")
    ctl(ia=[dict(descricao="Frete do adubo", valor=81, data=hoje, categoria="Frete")]); texto("81 frete"); n = nl(); texto("👍"); ok("responder com o emoji confirma", nl() == n + 1)
    ctl(ia=[dict(descricao="Frete do adubo", valor=82, data=hoje, categoria="Frete")]); texto("82 frete"); n = nl(); texto("❌"); ok("responder com o emoji cancela", nl() == n and corpo(ultimas()[0]) == "❌")
    ctl(ia=[dict(descricao="Uso", valor=62, data=hoje, categoria="Retirada")]); fala(texto="tiraram 62 reais"); ok("audio: pergunta de quem", "de quem" in corpo(ultimas()[0]))
    ctl(ia=[dict(descricao="Uso", valor=62, data=hoje, categoria="Retirada", beneficiario="João")]); fala(texto="João."); ok("audio: resposta curta com nome vale", "João" in corpo(ultimas()[0]) and botao(ultimas()[0], 0)["title"] == "Confirmar"); toca(ultimas()[0], 2)
    n = len(ctl()["pedidos"])
    for nome, a in (("silencio", dict(texto="")), ("frase inventada", dict(texto="Legendas pela comunidade Amara.org")), ("so barulho", dict(texto="qualquer coisa", vazio=0.9)),
                    ("repetiu o vocabulario", dict(texto="Sacas, arroba, diária, diarista, colheita, roçada, diesel"))):
        fala(**a); ok("audio que nao da para entender: " + nome, "Não entendi esse áudio" in corpo(ultimas()[0]))
    fala(texto="blá", segundos=400); ok("audio comprido demais", "até 3 minutos" in corpo(ultimas()[0]))
    fala(texto="x", quebra=1); ok("modelo travou: avisa", "Não consegui ouvir" in corpo(ultimas()[0])); texto("oi"); ok("e o bot continua de pe", "foto do comprovante" in corpo(ultimas()[0]) and len(ctl()["pedidos"]) == n)
    ok("baixa o modelo uma vez so", open(env["PASTA_MODELOS"] + "/baixado").read() == "x")
    # data de outra safra
    ctl(ia=[dict(descricao="Adubo", valor=10, data="2027-08-02", categoria="Frete")]); texto("x"); e = ultimas()[0]; ok("data futura avisa", "futuro" in corpo(e)); toca(e, 0); ok("cria a safra nova", q("SELECT s.nome FROM lancamentos l JOIN safras s ON s.id=l.safra_id ORDER BY l.id DESC LIMIT 1")[0]["nome"] == "2027/28" and not q("SELECT 1 FROM vw_lancamentos WHERE valor=10") and q("SELECT 1 FROM vw_a_vencer WHERE valor=10"))
    # IA fora do ar: tenta de novo; depois avisa
    ctl(falhas=1, ia=[dict(descricao="Luz", valor=60, data=hoje, categoria="Energia elétrica")]); texto("60 luz"); ok("IA falhou uma vez e recuperou", "R$ 60,00" in corpo(ultimas()[0]))
    ctl(falhas=9); texto("70 luz"); ok("IA fora do ar avisa", "fora do ar" in corpo(ultimas()[0])); ctl(falhas=0)
    # queda de luz no meio
    b.kill(); b.wait(); db.execute("INSERT INTO bot_mensagens (wamid,pessoa_id,de,conteudo,estado,tentativas) VALUES ('wamid.luz',1,%s,%s,'processando',1)", (ANA, json.dumps({"type": "text", "text": {"body": "80 sal"}, "timestamp": str(int(time.time()))})))
    ctl(ia=[dict(descricao="Sal", valor=80, data=hoje, categoria="Ração / sal mineral")]); b = sobe(); time.sleep(2); ok("retoma depois da queda de luz", "R$ 80,00" in corpo(ultimas()[0]))
    # registro
    L = q("SELECT * FROM bot_log ORDER BY id"); feitos = {x["acao"] for x in L}
    ok("registra todas as acoes", feitos >= {"mandou","mandou foto","corrigiu","confirmou","cancelou antes de salvar","apagou","disse de quem é","pediu categoria nova","aprovou a categoria","recusou a categoria","cadastrou pessoa","tentou repetir comprovante"}, feitos)
    ok("todo lancamento salvo tem registro com nome e numero", not q("SELECT l.id FROM lancamentos l WHERE NOT EXISTS (SELECT 1 FROM bot_log g WHERE g.lancamento_id=l.id AND g.acao IN ('confirmou','aprovou a categoria') AND g.numero IS NOT NULL)"))
    ctl(ia=[dict(descricao="Uso pessoal", valor=700, data=hoje, categoria="Retirada", beneficiario="Ana")]); texto("ana tirou 700", de=JOAO); toca(ultimas()[0], 0, JOAO)
    texto("/log retiradas"); c = corpo(ultimas()[0]); print(c, "\n"); ok("log de retiradas mostra quem mandou e de quem e", "*João* (27) 91111-2222" in c and "R$ 700,00 · retirada de *Ana*" in c and "Combust" not in c)
    texto("/log João"); c = corpo(ultimas()[0]); ok("log por nome", "João" in c and "Internet" in c, c)
    texto("/log 1111-2222"); c2 = corpo(ultimas()[0]); ok("log por numero", "*João*" in c2 and "*Ana* (27)" not in c2, c2)
    n = len(ctl()["enviadas"]); texto("/log 60"); ok("log comprido sai em partes", all(len(corpo(x)) <= 4000 for x in ctl()["enviadas"][n:]) and len(ctl()["enviadas"]) - n > 1, len(ctl()["enviadas"]) - n); texto("/log"); print(corpo(ultimas()[0])[-420:], "\n")
    ctl(ia=[], intencao="conversa"); texto("/log", de=JOAO); c = corpo(ultimas()[0]); ok("outra pessoa pede o log e nao recebe", "Registro" not in c and "/log" not in c and "foto do comprovante" in c)
    # copia de seguranca
    texto("/backup"); ok("backup nunca feito", "nenhum ainda" in corpo(ultimas()[0]) and "ainda não foi ligado" in corpo(ultimas()[0]))
    q("INSERT INTO sistema_estado VALUES ('backup_pc','x',now()),('backup_drive','x',now()) RETURNING 1"); n = len(ctl()["enviadas"]); texto("oi"); ok("backup em dia nao incomoda", len(ctl()["enviadas"]) == n + 1)
    q("UPDATE sistema_estado SET quando=now()-interval '3 days' WHERE chave='backup_drive' RETURNING 1"); q("INSERT INTO sistema_estado VALUES ('backup_erro','sem internet',now()) RETURNING 1")
    ctl(ia=[], intencao="conversa"); texto("e ai", de=JOAO); ok("so quem administra recebe o aviso", "parou" not in corpo(ultimas()[0]))
    texto("oi"); c = corpo(ultimas()[0]); print(c, "\n"); ok("avisa backup parado", "parou" in c and "⚠️ No Google Drive" in c and "✅ No servidor" in c and "sem internet" in c)
    n = len(ctl()["enviadas"]); texto("oi"); ok("avisa so uma vez por dia", len(ctl()["enviadas"]) == n + 1)
    # ---------------- preco do cafe
    from datetime import date, datetime, timedelta
    os.environ.update(env); sys.path.insert(0, os.path.join(AQUI, "..", "bot")); sys.dont_write_bytecode = True
    import app as A, falsos as F
    A.banco.open(wait=True); LI = lambda html, h: A.ler_pagina(html, h)
    dias = {"22": ["1.539,00", "1.104,00", "800,00"], "23": ["1.594,00", "1.147,00", "806,00"], "24": ["1.605,00", "1.147,00", "804,50"], "30": ["9.999,00"] * 3}
    P = LI(F.pagina_cccv("Dezembro de 2026", dias), date(2026, 12, 25))
    ok("le a pagina", P == {date(2026, 12, 22): dict(conilon=800, arabica_dura=1539, arabica_rio=1104), date(2026, 12, 23): dict(conilon=806, arabica_dura=1594, arabica_rio=1147),
       date(2026, 12, 24): dict(conilon=A.Decimal("804.5"), arabica_dura=1605, arabica_rio=1147)}, P)
    ok("mes novo ainda vazio", LI(F.pagina_cccv("Março de 2027", {}), date(2027, 3, 1)) == {})
    ok("preco absurdo e asterisco ficam de fora", LI(F.pagina_cccv("Abril de 2027", {"1": ["(*)", "15,00", "900,00"]}), date(2027, 4, 2)) == {date(2027, 4, 1): dict(conilon=900)})
    duas = F.CABECA + "<td>Bica corrida, tipo 7/8, safra nova</td>"
    ok("duas safras: vale a ultima coluna com preco", LI(F.pagina_cccv("Maio de 2027", {"3": ["1.000,00", "900,00", "700,00", "710,00"], "4": ["1.000,00", "900,00", "700,00", "-"]}, duas), date(2027, 5, 5)) ==
       {date(2027, 5, 3): dict(conilon=710, arabica_dura=1000, arabica_rio=900), date(2027, 5, 4): dict(conilon=700, arabica_dura=1000, arabica_rio=900)})
    for nome, h in (("sem tabela", "<html>em manutencao</html>"), ("sem conilon", F.pagina_cccv("Maio de 2027", {}, "<td>Bebida dura</td><td>Bebida rio</td>"))):
        try: LI(h, date(2027, 5, 5)); ok("pagina mudada da erro: " + nome, False)
        except ValueError: ok("pagina mudada da erro: " + nome, True)
    ok("reconhece quem pede o preco", all(map(A.pediu_cafe, ("café", "Café?", "CAFE", "cotação", "cotação do café", "quanto tá o café hoje?", "Qual o preço do conilon", "como está o arábica", "preço do café hoje", "cacau", "Boi", "preço", "quanto tá o cacau?", "cotação do boi", "quanto está a arroba do boi hoje"))))
    errados = [t for t in ("vendi 10 sacas de café a 900", "paguei o café hoje", "comprei café hoje", "adubo do café", "quanto gastei com café", "pago café", "café 50", "recebi do café hoje", "quanto recebi de café", "como está o meeiro do cacau", "colhi cacau hoje", "quanto o meeiro deve de cacau", "gráfico do preço do café", "preço médio do cacau", "preço do café no mês passado", "histórico do preço do boi") if A.pediu_cafe(t)]
    ok("nao confunde com lancamento", not errados, errados)

    # conversa
    n = len(ctl()["pedidos"]); texto("café"); ok("site fora do ar e nada guardado", "Não consegui ver" in corpo(ultimas()[0]))
    with A.banco.connection() as con:
        q("INSERT INTO cotacao_cafe VALUES ('2026-12-23',806,1594,1147),('2026-12-24',804.5,1605,1147) RETURNING 1")
        c = A.texto_precos(con, date(2026, 12, 24), date(2026, 12, 24)); print(c, "\n")
        ok("mensagem com subiu, caiu e igual", "saca de 60 kg (hoje)" in c and "Conilon: *R$ 804,50* ⬇️ caiu R$ 1,50" in c and "Arábica: *R$ 1.605* ⬆️ subiu R$ 11" in c and "dura" not in c and "rio" not in c and "Cacau" not in c)
        q("INSERT INTO cotacao_cafe VALUES ('2026-12-25',804.5,1605,1147) RETURNING 1"); ok("preco igual ao do dia anterior", A.texto_precos(con, date(2026, 12, 25), date(2026, 12, 25)).count("➡️ igual") == 2); q("DELETE FROM cotacao_cafe WHERE dia='2026-12-25' RETURNING 1")
        ok("preco velho nao diz que e de hoje", "saca de 60 kg (24/12)" in A.texto_precos(con, date(2026, 12, 24), date(2026, 12, 25)))
    texto("Quanto tá o café hoje?"); ok("responde cafe sem gastar com a IA", "Conilon" in corpo(ultimas()[0]) and len(ctl()["pedidos"]) == n)
    ctl(ia=[dict(descricao="Frete", valor=33, data=hoje, categoria="Frete")]); texto("33 frete"); toca(ultimas()[0], 1)
    ctl(ia=[dict(descricao="Frete", valor=33, data=hoje, categoria="Frete", atividade="Café")]); texto("café"); e = ultimas()[0]; ok("no meio de uma correcao, cafe e a atividade", "Café" in corpo(e) and botao(e, 0)["title"] == "Confirmar"); toca(e, 2)

    with A.banco.connection() as con: ok("sem mexer em nada, o aviso e as 11h", A.hora_do_aviso(con) == A.Hora(11))
    q("INSERT INTO bot_config VALUES ('cafe_hora','17:30') RETURNING 1")
    ana = q("SELECT * FROM pessoas WHERE nome='Ana'")[0]
    with A.banco.connection() as con:
        A.responder_cafe(con, ana, ANA, datetime(2026, 12, 26, 17, 31, tzinfo=A.FUSO)); e = ultimas()[0]
        ok("pediu depois da hora do aviso: resposta com o botao", botao(e, 0)["title"] == "Quero amanhã" and "24/12" in corpo(e) and "parar preços" in e["interactive"]["footer"]["text"])
        A.responder_cafe(con, ana, ANA, datetime(2026, 12, 26, 9, 0, tzinfo=A.FUSO)); e = ultimas()[0]
        ok("pediu antes: sem botao, avisa que manda hoje", "text" in e and "Hoje às 17h30 eu mando de novo" in corpo(e))
        A.responder_cafe(con, {**ana, "recebe_cafe": False}, ANA, datetime(2026, 12, 26, 9, 0, tzinfo=A.FUSO)); ok("quem pediu para parar nao ve essa promessa", "eu mando" not in corpo(ultimas()[0]))
    # aviso do dia. Uma semana inventada: seg 11/01/2027 ... sex 15/01/2027
    S = A.FUSO; quando = lambda d, h, m=0, s=0: datetime(2027, 1, d, h, m, s, tzinfo=S)
    MARIA, LIA = "5527922223333", "5527933334444"
    q("INSERT INTO pessoas (nome, whatsapp) VALUES ('Maria',%s),('Lia',%s) RETURNING 1", MARIA, LIA)
    q("UPDATE bot_mensagens SET conteudo = conteudo || '{\"timestamp\":\"1000\"}' RETURNING 1")
    def falou(num, t): q("INSERT INTO bot_mensagens (wamid,pessoa_id,de,conteudo,estado) SELECT %s,id,%s,%s,'ok' FROM pessoas WHERE whatsapp=%s RETURNING 1", f"w{num}{t}", num, json.dumps({"timestamp": str(int(t.timestamp()))}), num)
    def passa(t):
        """O relogio batendo as t; devolve quem recebeu."""
        ctl(limpar=1)
        with A.banco.connection() as con: A.aviso_cafe(con, t)
        return sorted(x["to"] for x in ctl()["enviadas"])
    def site(**dd): A.ultima_leitura["quando"] = 0; ctl(cccv={"mes": "Janeiro de 2027", "dias": {k[1:]: v for k, v in dd.items()}})
    a, b2, c2 = ["1.600,00", "1.100,00", "800,00"], ["1.610,00", "1.110,00", "810,00"], ["1.620,00", "1.120,00", "820,00"]
    site(d11=a); falou(ANA, quando(11, 8)); falou(JOAO, quando(11, 17, 5)); falou(MARIA, quando(10, 9))
    ok("antes da hora ninguem recebe", passa(quando(11, 17, 0)) == [] and passa(quando(11, 17, 29)) == [])
    ok("na hora, so quem falou em 24 horas", passa(quando(11, 17, 30)) == sorted([ANA, JOAO])); e = ultimas()[0]
    ok("aviso conta da ajuda", "Esqueceu algum comando? Escreva */ajuda*" in corpo(e)); ok("aviso com botao e como parar", botao(e, 0) == {"id": "cafe:1", "title": "Quero amanhã"} and "parar preços" in e["interactive"]["footer"]["text"] and "saca de 60 kg (hoje)" in corpo(e))
    falou(MARIA, quando(11, 17, 40)); ok("nao manda duas vezes, nem para quem chega depois", passa(quando(11, 17, 31)) == [] and passa(quando(11, 18, 0)) == [])
    # terca: Ana tocou 20 segundos depois de receber; o preco ja saiu
    falou(ANA, quando(11, 17, 30, 20)); site(d11=a, d12=b2)
    ok("quem tocou logo recebe antes de a janela fechar", passa(quando(12, 17, 28)) == [] and passa(quando(12, 17, 29, 30)) == [ANA] and passa(quando(12, 17, 29, 50)) == [])
    ok("os outros recebem na hora certa, sem repetir", passa(quando(12, 17, 30)) == [MARIA] and "saca de 60 kg (hoje)" in corpo(ultimas()[0]))
    # cacau e boi, cada um da sua pagina
    LC, LB, d23 = A.ler_cacau, A.ler_boi, date(2026, 12, 23)
    ok("le o cacau do ES, sem confundir com o certificado", LC(F.pagina_cacau({"23/12/2026": "1.201,00", "22/12/2026": "1.219,00"}), d23) == {("cacau", d23): 1201, ("cacau", date(2026, 12, 22)): 1219})
    ok("le o boi pelo preco medio", LB(F.pagina_boi("23/12/2026"), d23) == {("boi_castrado", d23): A.Decimal("383.77"), ("boi_inteiro", d23): A.Decimal("379.53"), ("vaca", d23): A.Decimal("360.83")})
    def recusa(f, *a):
        try: f(*a); return False
        except ValueError: return True
    ok("pagina diferente vira erro, nao preco inventado", recusa(LC, "<html>manutenção</html>", d23) and recusa(LB, "<html>manutenção</html>", d23) and recusa(LC, F.pagina_cacau({"23/12/2027": "1.201,00"}), d23) and recusa(LB, F.pagina_boi("23/12/2026", "9,00", "8,00").replace("360,83", "1,00"), d23))
    with A.banco.connection() as con:
        ctl(cacau={"11/01/2027": "1.201,00", "08/01/2027": "1.219,00"}); [e.update(quando=0) for e in A.leituras.values()]; A.atualizar_outras(con, date(2027, 1, 12))
        ok("boi fora do ar nao atrapalha o cacau", A.leituras["boi"]["erro"] == "o site respondeu 403" and A.leituras["cacau"]["erro"] is None and q("SELECT count(*) n FROM cotacao_outras")[0]["n"] == 2)
        c = A.texto_precos(con, A.dia_do_preco(con), date(2027, 1, 12)); ok("sem boi, a mensagem sai com cafe e cacau", "Cacau" in c and "Boi" not in c and "Fontes: CCCV (café) e Mercado do Cacau" in c)
        ctl(boi={"dia": "11/01/2027"}); A.leituras["boi"]["quando"] = 0; A.atualizar_outras(con, date(2027, 1, 12), 60); ctl(boi={"dia": "12/01/2027", "castrado": "385,00"}); A.leituras["boi"]["quando"] = 0; A.atualizar_outras(con, date(2027, 1, 12), 60)
        c = A.texto_precos(con, A.dia_do_preco(con), date(2027, 1, 12)); print(c, "\n")
        ok("cafe, cacau e boi numa mensagem so", all(x in c for x in ("Cacau*, saca de 60 kg (11/01)", "No ES: *R$ 1.201* ⬇️ caiu R$ 18", "R$ 20,02 o quilo", "arroba (hoje)", "Castrado: *R$ 385* ⬆️ subiu R$ 1,23", "Inteiro: *R$ 379,53* ➡️ igual", "Incaper (boi)")) and "Vaca" not in c)
        ok("preco parado ha muito tempo some", "Cacau" not in A.texto_precos(con, A.dia_do_preco(con), date(2027, 1, 30)))
    # quarta: WhatsApp fora do ar; o preco novo sai antes de ele voltar
    for x in (ANA, JOAO, MARIA): falou(x, quando(13, 9))
    A.time.sleep = lambda s: None; ctl(graph=503); ok("WhatsApp fora do ar: ninguem recebe", passa(quando(13, 17, 30)) == [] and not q("SELECT 1 FROM cotacao_envios WHERE dia='2027-01-13'"))
    l0 = ctl()["lidas"]; passa(quando(13, 17, 31)); ok("nao fica batendo no site", ctl()["lidas"] == l0)
    ctl(graph=0); site(d11=a, d12=b2, d13=c2); ok("voltou: todos recebem, o preco mais novo", passa(quando(13, 18, 11)) == sorted([ANA, JOAO, MARIA]) and "R$ 820" in corpo(ultimas()[0]))
    # quinta, feriado: sem preco novo, repete o ultimo; site fora do ar tambem
    for x in (ANA, JOAO, MARIA): falou(x, quando(14, 9))
    ctl(cccv={"bruto": "fora do ar"}); A.ultima_leitura["quando"] = 0
    ok("feriado: repete o ultimo preco, com a data", passa(quando(14, 17, 30)) == sorted([ANA, JOAO, MARIA]) and "saca de 60 kg (13/01)" in corpo(ultimas()[0]))
    # sexta: Maria pediu para parar; Joao trocou de numero; Lia nunca escreveu
    texto("Parar o café", de=MARIA); ok("parar cafe", "não mando mais" in corpo(ultimas()[0]) and not q("SELECT recebe_cafe FROM pessoas WHERE nome='Maria'")[0]["recebe_cafe"])
    for x in (ANA, JOAO, MARIA): falou(x, quando(15, 9))
    q("UPDATE pessoas SET whatsapp='5527944445555' WHERE nome='João' RETURNING 1"); site(d13=c2, d15=b2)
    ok("sexta: nem quem parou, nem numero trocado", passa(quando(15, 17, 30)) == [ANA] and botao(ultimas()[0], 0)["title"] == "Quero amanhã")
    q("UPDATE pessoas SET whatsapp=%s WHERE nome='João' RETURNING 1", JOAO)
    falou(ANA, quando(16, 9)); ok("sabado: repete o de sexta", passa(quando(16, 17, 30)) == [ANA] and "saca de 60 kg (15/01)" in corpo(ultimas()[0]))
    falou(ANA, quando(17, 20)); ok("PC desligado na hora: mais de 4 horas depois, nao manda", passa(quando(17, 21, 31)) == [])
    texto("voltar café", de=MARIA); ok("voltar cafe", "todo dia, às 17h30" in corpo(ultimas()[0]) and q("SELECT recebe_cafe FROM pessoas WHERE nome='Maria'")[0]["recebe_cafe"])
    texto("/cafe 11:00"); c = corpo(ultimas()[0]); print(c, "\n"); ok("muda a hora", "todo dia às 11h" in c and q("SELECT 1 FROM bot_log WHERE acao='mudou a hora do café' AND detalhe='11:00'"))
    texto("/cafe 25:00"); ok("hora errada nao muda", "Escreva a hora" in corpo(ultimas()[0]) and q("SELECT valor FROM bot_config WHERE chave='cafe_hora'")[0]["valor"] == "11:00")
    falou(ANA, quando(20, 8)); site(d18=c2, d20=a); ctl(graph=400); passa(quando(20, 11, 0)); ctl(graph=0); ok("Meta recusou: nao insiste no mesmo dia", passa(quando(20, 11, 1)) == [])
    # semana inteira as 11h: Ana toca no botao 15 segundos depois de receber, todo dia
    q("UPDATE bot_mensagens SET conteudo = conteudo || '{\"timestamp\":\"1000\"}' RETURNING 1")
    q("DELETE FROM cotacao_cafe WHERE dia > '2027-01-13' RETURNING 1"); q("INSERT INTO cotacao_cafe (dia,conilon) VALUES ('2027-01-15',800),('2027-01-22',801) RETURNING 1")
    falou(ANA, quando(23, 9)); foi = []
    for d in range(23, 32):  # sabado a domingo da outra semana, com feriado na quarta 27
        t = quando(d, 10, 25)
        while t < quando(d, 11, 10):
            if passa(t) == [ANA]: foi.append((d, f"{t:%H:%M}", re.search(r"kg \((\d\d/\d\d)", corpo(ultimas()[0]))[1])); falou(ANA, t + timedelta(seconds=15))
            t += timedelta(seconds=20)
        if d in (25, 26, 28, 29): q("INSERT INTO cotacao_cafe (dia,conilon) VALUES (%s,%s) RETURNING 1", date(2027, 1, d), 800 + d)  # sai a tarde
    print(foi); ok("nove dias seguidos: um aviso por dia, sempre com o ultimo preco", [(d, p) for d, _, p in foi] == [(23, "22/01"), (24, "22/01"), (25, "22/01"), (26, "25/01"), (27, "26/01"), (28, "26/01"), (29, "28/01"), (30, "29/01"), (31, "29/01")] and all("10:45" <= h <= "11:00" for _, h, _ in foi), foi)
    ctl(ia=[], intencao="conversa"); texto("/cafe 6:00", de=JOAO); ok("so quem administra muda a hora", q("SELECT valor FROM bot_config WHERE chave='cafe_hora'")[0]["valor"] == "11:00")
    ctl(cccv={"bruto": "<html>novo site</html>"}); A.ultima_leitura["quando"] = 0
    with A.banco.connection() as con: A.atualizar_precos(con, date(2027, 1, 20)); n = q("SELECT count(*) n FROM cotacao_cafe")[0]["n"]
    ok("site mudou: guarda o erro e nao perde o que tinha", "mudou" in A.ultima_leitura["erro"] and n >= 8)
    q("INSERT INTO cotacao_cafe (dia, conilon, visto_em) VALUES ('2027-02-01', 805, '2027-02-01 16:41-03') RETURNING 1")
    texto("/cafe"); ok("mostra a hora em que o preco apareceu", "01/02, apareceu às 16:41" in corpo(ultimas()[0])); print(corpo(ultimas()[0]), "\n"); manda(ANA, "interactive", {"type": "button_reply", "button_reply": {"id": "cafe:1", "title": "Quero amanhã"}}); ok("tocar em Quero amanha", corpo(ultimas()[0]) == "👍")
    texto("parar café"); manda(ANA, "interactive", {"type": "button_reply", "button_reply": {"id": "cafe:1", "title": "Quero amanhã"}}); ok("parou e tocou no botao: volta a receber", q("SELECT recebe_cafe FROM pessoas WHERE nome='Ana'")[0]["recebe_cafe"])
    A.banco.close()
    from datetime import date as D
    # perguntas sobre as contas, com lancamentos de 2025 que so existem aqui
    def lanca(dia, valor, cat, ativ="Geral", quem="Ana", ben=None, **k):
        i = q("""INSERT INTO lancamentos (data, valor, categoria_id, atividade_id, lancado_por_id, beneficiario_id, descricao, contraparte, forma_pagamento, status)
                 VALUES (%s,%s,(SELECT id FROM categorias WHERE nome=%s),(SELECT id FROM atividades WHERE nome=%s),(SELECT id FROM pessoas WHERE nome=%s ORDER BY id LIMIT 1),
                         (SELECT id FROM pessoas WHERE nome=%s ORDER BY id LIMIT 1),%s,%s,%s,%s) RETURNING id""", dia, valor, cat, ativ, quem, ben, k.get("d"), k.get("loja"), k.get("f"), k.get("s", "confirmado"))[0]["id"]
        return i
    lanca("2025-03-10", 300, "Combustível", d="Diesel do trator", loja="Posto", f="pix"); lanca("2025-03-20", 100.5, "Combustível", d="Gasolina da moto", quem="João")
    lanca("2025-04-02", 1000, "Adubo / fertilizante", "Café", d="Adubo", loja="Cooperativa Agrícola"); lanca("2025-04-05", 5000, "Máquinas e equipamentos", d="Roçadeira")
    lanca("2025-04-06", 700, "Retirada", ben="Ana"); lanca("2025-04-07", 250, "Retirada", ben="Casa", d="Mercado"); lanca("2025-04-08", 99999, "Combustível", s="cancelado")
    v1 = lanca("2025-05-01", 8000, "Venda de café", "Café"); v2 = lanca("2025-05-02", 9000, "Venda de café", "Café"); v3 = lanca("2025-05-03", 4000, "Venda de cacau", "Cacau")
    q("INSERT INTO vendas_cafe (lancamento_id, sacas, preco_saca, tipo_cafe) VALUES (%s,10,800,'conilon'),(%s,10,900,'Conilon') RETURNING 1", v1, v2)
    q("INSERT INTO vendas_outras (lancamento_id, quantidade, unidade, preco_unitario) VALUES (%s,100,'kg',40) RETURNING 1", v3)
    q("UPDATE bot_rascunhos SET criado_em = now() - interval '30 days' RETURNING 1")
    G = ["custeio", "investimento"]
    def pergunta(t="quanto?", fone=ANA, **k): ctl(consulta=k); texto(t, de=fone); r = corpo(ultimas()[0]); print(r, "\n"); return r
    r = pergunta(tipo="total", categorias=["Combustível"]); ok("pergunta: total de uma categoria, sem o cancelado", "⛽ *Combustível*" in r and "📅 2025" in r and "*R$ 400,50* em 2 lançamentos" in r)
    r = pergunta(tipo="resumo"); ok("pergunta: resumo", all(x in r for x in ("Entrou: R$ 21.000,00", "Gastos: R$ 6.400,50", "Retiradas: R$ 950,00", "Sobrou R$ 13.649,50")))
    r = pergunta(tipo="resumo", periodo="datas", de="2025-04-01", ate="2025-04-30"); ok("pergunta: mes no vermelho", "Abril de 2025" in r and "Saiu R$ 6.950,00 a mais" in r)
    r = pergunta(tipo="dividir", grupos=G, dividir_por="categoria"); ok("pergunta: por categoria, maior primeiro", r.index("Máquinas e equipamentos: *R$ 5.000,00* (78%)") < r.index("🌱 Adubo") < r.index("⛽ Combustível: *R$ 400,50* (6%)") and "Total: R$ 6.400,50" in r)
    r = pergunta(tipo="dividir", dividir_por="pessoa"); ok("pergunta: retiradas por pessoa", "👤 Ana: *R$ 700,00* (74%)" in r and "🏠 Casa: *R$ 250,00* (26%)" in r)
    r = pergunta(tipo="dividir", dividir_por="mes"); ok("pergunta: mes a mes", "*Maio/25*" in r and "*Março/25*" in r and "entrou R$ 21.000,00 · saiu R$ 0,00" in r and "entrou R$ 0,00 · saiu R$ 6.950,00" in r)
    r = pergunta(tipo="lista", grupos=G, ordem="maiores"); ok("pergunta: maiores gastos", r.index("5.000,00") < r.index("1.000,00") < r.index("300,00") and "Adubo · Cooperativa Agrícola" in r)
    r = pergunta(tipo="total", grupos=G, palavra="agricola"); ok("pergunta: acha a loja sem ligar para acento", "*R$ 1.000,00* em 1 lançamento" in r and "“agricola”" in r)
    r = pergunta(tipo="total", grupos=G, palavra="100%_'; DROP TABLE x"); ok("pergunta: texto estranho nao quebra", "Não achei" in r)
    r = pergunta(tipo="total", beneficiario="Ana"); ok("pergunta: quanto eu tirei", "Retiradas* · Ana" in r and "R$ 700,00" in r)
    r = pergunta(tipo="total", lancado_por="João", grupos=G); ok("pergunta: o que alguem lancou", "lançado por João" in r and "R$ 100,50" in r)
    r = pergunta(tipo="total"); ok("pergunta: total sem dizer do que vira resumo", "Sobrou" in r)
    r = pergunta(tipo="vendas"); ok("pergunta: sacas e preco medio", "*Conilon:* 20 sacas" in r and "média de R$ 850,00 por saca" in r and "*Cacau:* 100 kg" in r and "R$ 40,00 por kg" in r)
    r = pergunta(tipo="vendas", atividade="Cacau"); ok("pergunta: so o cacau", "Conilon" not in r and "Cacau:" in r)
    r = pergunta(tipo="total", categorias=["Vacina / veterinário"]); ok("pergunta: nada encontrado", "Não achei" in r)
    fim = D.today().replace(day=1) - timedelta(days=1); lanca(fim, 77, "Benfeitorias"); lanca(D.today(), 33, "Benfeitorias")
    r = pergunta(tipo="total", categorias=["Benfeitorias"], periodo="este_mes"); ok("pergunta: compara com o mes anterior inteiro", "*R$ 33,00* em 1" in r and f"↩️ Em {A.NOMES_MES[fim.month - 1]} inteiro foi R$ 77,00" in r)
    r = pergunta(tipo="total", categorias=["Benfeitorias"], periodo="mes_passado"); ok("pergunta: mes passado", "*R$ 77,00* em 1" in r and "foi R$ 0,00" in r)
    r = pergunta(tipo="fora"); ok("pergunta: o que nao da para responder", "não consigo" in r and "quanto gastei" in r)
    ctl(consulta=dict(tipo="total", categorias=["Combustível"], de="2025-04-01", ate="2025-03-01"), intencao="conversa"); texto("e em março?"); p = ctl()["pedidos"][-1]["messages"][0]["content"]
    ok("pergunta que continua a anterior", "<anterior>quanto?</anterior>" in p[0]["text"] and "e em março?" in p[1]["text"] and "01/03/2025 a 01/04/2025" in corpo(ultimas()[0]), corpo(ultimas()[0]))
    n = q("SELECT count(*) n FROM bot_log WHERE acao='perguntou'")[0]["n"]; m0 = len(ctl()["pedidos"])
    ctl(ia=[], intencao="pergunta"); texto("quanto o Ana tirou?", de=JOAO); ok("quem nao foi liberado nao ve valores", "🔒" in corpo(ultimas()[0]) and "R$" not in corpo(ultimas()[0]) and len(ctl()["pedidos"]) == m0 + 1 and q("SELECT count(*) n FROM bot_log WHERE acao='perguntou'")[0]["n"] == n)
    ctl(ia=[], intencao="conversa"); texto("/consulta João", de=JOAO); ok("so quem administra libera", not q("SELECT pode_consultar FROM pessoas WHERE nome='João' AND whatsapp IS NOT NULL")[0]["pode_consultar"])
    texto("/consulta joão"); print(corpo(ultimas()[0]), "\n"); ok("liberar alguem", "✅ João" in corpo(ultimas()[0]) and "✅ Ana" in corpo(ultimas()[0]))
    r = pergunta(fone=JOAO, tipo="total", categorias=["Combustível"]); ok("liberado ve", "R$ 400,50" in r); texto("oi", de=JOAO); ok("a ajuda conta das perguntas para quem pode", "é só perguntar" in corpo(ultimas()[0]))
    texto("/consulta João"); ok("tirar de novo", "⚪ João" in corpo(ultimas()[0])); texto("/log 40"); ok("perguntas ficam no registro", "❓" in corpo(ultimas()[0]) and "liberou as consultas para" in corpo(ultimas()[0]))
    # os periodos, em datas dificeis
    P = lambda p, h, **k: A.periodo(db, {"periodo": p, "de": "", "ate": "", **k}, h)
    ok("periodos", P("mes_passado", D(2027, 1, 15)) == (D(2026, 12, 1), D(2026, 12, 31), "dezembro de 2026") and P("este_mes", D(2028, 2, 29))[:2] == (D(2028, 2, 1), D(2028, 2, 29))
       and P("mes_passado", D(2027, 3, 31)) == (D(2027, 2, 1), D(2027, 2, 28), "fevereiro") and P("semana_passada", D(2027, 1, 3))[:2] == (D(2026, 12, 21), D(2026, 12, 27))
       and P("esta_semana", D(2026, 12, 21))[:2] == (D(2026, 12, 21), D(2026, 12, 27)) and P("ano_passado", D(2026, 12, 26))[2] == "2025" and P("safra_atual", D(2026, 12, 26))[2] == "safra 2026/27"
       and P("datas", D(2026, 12, 26), de="2026-11-01", ate="2026-11-30")[2] == "novembro" and P("datas", D(2026, 12, 26), de="lixo")[2] == "desde o começo")
    # quantidade comprada, comparacao, pergunta livre e graficos
    q("UPDATE bot_mensagens SET recebida_em = now() - interval '2 days' RETURNING 1")
    q("UPDATE bot_rascunhos SET atualizado_em = now() - interval '3 days' WHERE estado IN ('aguardando','corrigindo') RETURNING 1")
    def compra(itens, valor, dia="2025-06-10", cat="Adubo / fertilizante", loja="Agro Vale", salva=True, **k):
        ctl(ia=[dict(descricao="Compra", valor=valor, data=dia, categoria=cat, contraparte=loja, itens=[dict(produto=n, quantidade=u, unidade=un, valor=v) for n, u, un, v in itens], **k)])
        texto("comprei"); r = ultimas()[0]; print(corpo(r), "\n")
        if salva: toca(r, 0)
        return corpo(r)
    r = compra([("adubo 20-05-20", 10, "saco", 0)], 1850); k = q("SELECT * FROM consulta.compras")
    ok("compra: mostra e guarda a quantidade", "📦 10 sacos de Adubo 20-05-20, R$ 185,00 por saco" in r and len(k) == 1 and (k[0]["quantidade"], k[0]["unidade"], k[0]["valor"], k[0]["preco_unitario"], k[0]["loja"]) == (10, "saco", 1850, 185, "Agro Vale"), k)
    r = compra([("Adubo 20-05-20", 5, "saco", 1000), ("Ureia", 4, "saco", 600), ("Filtro de óleo", 1, "unidade", 45)], 1645, "2025-07-10", loja="Cooperativa Agrícola"); ok("nota com varios produtos", "📦 4 sacos de Ureia" in r and "📦 1 × Filtro de óleo, R$ 45,00 cada" in r and "somam" not in r)
    r = compra([("Ureia", 4, "saco", 600), ("Calcário", 2, "tonelada", 300)], 1500, salva=False); ok("avisa quando os produtos nao fecham com o total", "Os produtos somam R$ 900,00" in r and "2 toneladas de Calcário" in r)
    ctl(ia=[dict(descricao="Compra", valor=900, data="2025-07-12", categoria="Adubo / fertilizante", itens=[dict(produto="Ureia", quantidade=6, unidade="saco", valor=900)])]); toca(ultimas()[0], 1); texto("era só ureia, 6 sacos, 900")
    ok("corrigir a quantidade", "Ureia" in ctl()["pedidos"][-1]["messages"][0]["content"][0]["text"] and "📦 6 sacos de Ureia, R$ 150,00 por saco" in corpo(ultimas()[0]), corpo(ultimas()[0])); toca(ultimas()[0], 0)
    r = compra([("Ureia", 2, "saco", 100), ("Diesel", 10, "litro", 60)], 0, salva=False); ok("sem o total, soma os produtos", "R$ 160,00" in r); toca(ultimas()[0], 2)
    r = compra([("Roçada", 3, "diária", 0)], 300, cat="Mão de obra - diárias", loja="", parcelas=2); ok("diarias, parceladas", "📦 3 diárias de Roçada, R$ 100,00 por diária" in r and q("SELECT valor, data FROM consulta.compras WHERE produto='Roçada'")[0]["valor"] == 300)
    r = compra([("Conilon", 10, "saco", 9000)], 9000, cat="Venda de café", salva=False); ok("produtos so em compra", "📦" not in r); toca(ultimas()[0], 2)
    r = pergunta(tipo="compras", categorias=["Adubo / fertilizante"]); e = ultimas()[0]
    ok("quantos sacos comprei", "*Adubo 20-05-20:* 15 sacos" in r and "média de R$ 190,00 por saco · total R$ 2.850,00" in r and "🏪 Agro Vale, Cooperativa Agrícola" in r and "*Ureia:* 10 sacos" in r and "Mais 1 lançamento (R$ 1.000,00) sem a quantidade" in r and "Filtro de óleo:* 1 unidade" in r, r)
    r = pergunta(tipo="compras", palavra="ureia"); ok("quantidade de um produto", "“ureia”" in r and "*Ureia:* 10 sacos" in r and "Adubo" not in r and "⚠️" not in r)
    r = pergunta(tipo="compras", palavra="roçada"); ok("diarias, sem contar parcela como falta", "3 diárias" in r and "⚠️" not in r)
    r = pergunta(tipo="compras", categorias=["Combustível"]); ok("comprou, mas sem dizer quantos", "Não achei compra com a quantidade" in r and "Tem 2 lançamentos (R$ 400,50) sem a quantidade" in r)
    q("UPDATE lancamentos SET status='cancelado' WHERE valor=900 AND data='2025-07-12' RETURNING 1"); r = pergunta(tipo="compras", palavra="ureia"); ok("compra apagada sai da conta", "*Ureia:* 4 sacos" in r)
    r = pergunta(tipo="comparar", categorias=["Combustível"], periodo="mes_passado", periodo2="datas", de2="2025-03-01", ate2="2025-03-31"); ok("comparar com mes vazio", "*Março de 2025: *" not in r and "Março de 2025: *R$ 400,50*" in r and "⬇️ R$ 400,50 a menos (100%)" in r, r)
    r = pergunta(tipo="comparar", grupos=G, de="2025-04-01", ate="2025-04-30", periodo2="datas", de2="2025-03-01", ate2="2025-03-31"); ok("comparar: o mais antigo primeiro", "📅 Março de 2025 × Abril de 2025" in r and "⬆️ R$ 5.599,50 a mais (1.398%)" in r and ultimas()[0]["type"] == "text", r)
    r = pergunta(tipo="comparar", de="2025-04-01", ate="2025-04-30", periodo2="datas", de2="2025-05-01", ate2="2025-05-31", grafico=True); ok("comparar tudo, com grafico", "💰 *Entrou*" in r and "💸 *Gastos*" in r and "👤 *Retiradas*" in r and ultimas()[0]["type"] == "image", r)
    tipo = lambda **k: (pergunta(**k), ultimas()[0]["type"])[1]
    ok("grafico: por mes", tipo(tipo="dividir", grupos=G, dividir_por="mes") == "image"); ok("grafico: por categoria", tipo(tipo="dividir", grupos=G, dividir_por="categoria") == "image")
    ok("grafico: entrou e saiu por mes", tipo(tipo="dividir", dividir_por="mes") == "image"); ok("grafico: resumo do ano", tipo(tipo="resumo") == "image")
    ok("grafico: total em varios meses", tipo(tipo="total", grupos=G) == "image"); ok("sem grafico: poucos meses", tipo(tipo="total", categorias=["Combustível"]) == "text")
    ok("sem grafico: so duas pessoas", tipo(tipo="dividir", dividir_por="pessoa") == "text"); ok("com grafico: duas pessoas, mas pediu", tipo(tipo="dividir", dividir_por="pessoa", grafico=True) == "image")
    ok("grafico pedido de um mes so: mostra os de antes", tipo(tipo="total", grupos=G, de="2025-04-01", ate="2025-04-30", grafico=True) == "image"); r = pergunta(tipo="lista", grafico=True); ok("grafico que nao da", "Aqui não deu gráfico" in r)
    ok("grafico: quantidade comprada", tipo(tipo="compras", categorias=["Adubo / fertilizante"], de="2025-06-01", ate="2025-06-30", grafico=True) == "text" and tipo(tipo="compras", palavra="cooperativa", grafico=True) == "image")
    ctl(sem_imagem=True); r = pergunta(tipo="dividir", grupos=G, dividir_por="mes"); ok("imagem recusada: vai o texto", ultimas()[0]["type"] == "text" and "Total:" in r); ctl(sem_imagem=False)
    ig = [lanca(f"2025-08-{i + 1:02d}", 100 + i, c, loja="Loja de nome bem comprido, com o nome da rua e da cidade tambem, numero " + str(i) * 3) for i, c in enumerate(["Frete", "Benfeitorias", "Defensivos", "Energia elétrica", "Impostos / Funrural", "Mudas / plantio", "Pasto e cerca", "Vacina / veterinário", "Ração / sal mineral", "Outros custos", "Combustível", "Salários e encargos", "Beneficiamento / sacaria", "Compra de gado"])]
    r = pergunta(tipo="dividir", grupos=G, dividir_por="loja", de="2025-08-01", ate="2025-08-31"); e = ultimas(2); ok("texto comprido: imagem sem legenda, e o texto depois", len(r) > 1024 and (e[0]["type"], e[1]["type"]) == ("image", "text") and "caption" not in e[0]["image"], len(r)); q("UPDATE lancamentos SET status='cancelado' WHERE id = ANY(%s) RETURNING 1", ig)
    def livre(*l, t="pergunta difícil?", **k): ctl(livre=l, **k); texto(t); r = corpo(ultimas()[0]); print(r, "\n"); return r
    r = livre(dict(titulo="Média de gastos por mês em 2025", sql="SELECT sum(valor) / 12, count(*) FROM lancamentos WHERE grupo IN ('custeio','investimento') AND data BETWEEN DATE '2025-01-01' AND DATE '2025-12-31';", colunas=[dict(nome="Média", formato="dinheiro"), dict(nome="Lançamentos", formato="quantidade")], explicacao="Somei os gastos de 2025 e dividi por 12."))
    ok("livre: uma linha", "🔎 *Média de gastos" in r and "Média: *R$ " in r and "Como fiz a conta: Somei" in r and "medium" == ctl()["pedidos"][-1]["output_config"]["effort"], r); p = ctl()["pedidos"][-1]
    ok("livre: a IA nao recebe valores", "pergunta difícil?" in json.dumps(p, ensure_ascii=False) and "400,50" not in json.dumps(p) and "5527" not in json.dumps(p))
    r = livre(dict(sql="SELECT coluna_errada FROM lancamentos", colunas=[dict(nome="x", formato="texto")]), dict(titulo="Sacos por loja", sql="SELECT loja, sum(quantidade) FROM compras WHERE sem_acento(produto) LIKE '%adubo%' GROUP BY 1 ORDER BY 2 DESC -- fim", colunas=[dict(nome="Loja", formato="texto"), dict(nome="Sacos", formato="quantidade")], grafico="barras"))
    ok("livre: conserta a consulta que nao rodou", "▫️ Agro Vale: *10*" in r and "coluna_errada" in ctl()["pedidos"][-1]["messages"][0]["content"][-1]["text"] and ultimas()[0]["type"] == "image", r)
    r = livre(*[dict(sql="SELECT 1, 2", colunas=[dict(nome="x", formato="texto")])] * 2); ok("livre: duas erradas, desiste", "Não consegui montar essa conta" in r)
    r = livre(dict(possivel=False, sql="")); ok("livre: sem resposta nos dados", "não consigo responder" in r); r = livre(dict(sql="SELECT sum(valor) FROM lancamentos WHERE data < DATE '1990-01-01'", colunas=[dict(nome="Total", formato="dinheiro")])); ok("livre: vazio", "Não achei nada" in r)
    r = livre(dict(titulo="Mês mais caro", sql="SELECT DATE '2026-01-01', 0, 0.00", colunas=[dict(nome="Mês", formato="mes"), dict(nome="Total", formato="dinheiro"), dict(nome="Média", formato="dinheiro")])); ok("livre: so zeros e o mesmo que nada", "Não achei nada" in r and "Janeiro" not in r)
    q("INSERT INTO cotacao_cafe (dia, conilon, arabica_dura) SELECT d::date, 800 + 20 * sin(extract(doy FROM d) / 6), 1500 + 40 * sin(extract(doy FROM d) / 9) FROM generate_series('2025-02-01'::date, '2025-04-30', '1 day') d WHERE extract(isodow FROM d) < 6 ON CONFLICT DO NOTHING RETURNING 1")
    r = livre(dict(titulo="Preço do café de fevereiro a abril", sql="SELECT dia, max(preco) FILTER (WHERE produto='Conilon'), max(preco) FILTER (WHERE produto='Arábica') FROM precos WHERE dia BETWEEN DATE '2025-02-01' AND DATE '2025-04-30' GROUP BY 1 ORDER BY 1",
                   colunas=[dict(nome="Dia", formato="data"), dict(nome="Conilon", formato="dinheiro"), dict(nome="Arábica", formato="dinheiro")], grafico="linha")); ok("livre: linha de precos com os extremos", all(x in r for x in ("*Conilon*", "Último: *R$", "Maior: *R$", "Menor: *R$", "(30/04/2025)")) and ultimas()[0]["type"] == "image", r); q("DELETE FROM cotacao_cafe WHERE dia < '2025-05-01' RETURNING 1")
    r = livre(dict(titulo="Gastos por mês", sql="SELECT mes, sum(valor), sum(valor) * 100 / 7000 FROM lancamentos WHERE grupo='custeio' AND mes < DATE '2026-01-01' GROUP BY 1 ORDER BY 1", colunas=[dict(nome="Mês", formato="mes"), dict(nome="Gastos", formato="dinheiro"), dict(nome="Parte", formato="porcentagem")], grafico="colunas")); ok("livre: meses, com duas medidas", "▫️ *Março/25*\n      gastos R$ 400,50 · parte 5,7%" in r and ultimas()[0]["type"] == "image", r)
    # o que a pergunta livre nao pode fazer
    from psycopg.rows import dict_row as DR
    bt = psycopg.connect("host=127.0.0.1 port=5544 dbname=fazenda user=bot", row_factory=DR, autocommit=True); antes = nl()
    def barra(sql):
        try: A.rodar_livre(bt, sql); return "RODOU"
        except (psycopg.Error, ValueError) as e: return type(e).__name__
    for sql in ("DELETE FROM lancamentos", "SELECT 1; DELETE FROM public.lancamentos", "SELECT * FROM public.bot_log", "SELECT * FROM bot_log", "SELECT * FROM pessoas", "SELECT * FROM bot_mensagens", "SELECT whatsapp FROM pessoas", "WITH x AS (DELETE FROM lancamentos RETURNING 1) SELECT * FROM x",
                "SELECT set_config('role', 'bot', false)", "SELECT pg_read_file('/etc/passwd')", "SELECT 1) AS r; DROP TABLE lancamentos --", "SELECT * FROM lancamentos) AS r, (SELECT * FROM bot_config", "SELECT query_to_xml('select 1', true, true, '')", "SELECT nextval('public.bot_log_id_seq')", "UPDATE lancamentos SET valor = 1", "SELECT * FROM vw_lancamentos"):
        x = barra(sql); ok("livre nao pode: " + sql[:60], x != "RODOU", x)
    # mesmo sem o filtro de palavras, o banco recusa
    guarda, A.LIVRE_PROIBIDO = A.LIVRE_PROIBIDO, re.compile("nunca-bate")
    for sql in ("SELECT * FROM public.bot_log", "SELECT whatsapp FROM public.pessoas", "SELECT * FROM public.bot_mensagens", "SELECT * FROM public.lancamentos", "SELECT 1; DELETE FROM public.lancamentos", "SELECT nextval('public.bot_log_id_seq')", "SELECT pg_read_file('/etc/passwd')", "SELECT lo_create(99)"):
        x = barra(sql); ok("o banco recusa sozinho: " + sql[:60], x != "RODOU", x)
    barra("SELECT set_config('role', 'bot', false), set_config('search_path', 'x', false)"); A.LIVRE_PROIBIDO = guarda; u = bt.execute("SELECT current_user AS u, current_setting('search_path') AS s, current_setting('transaction_read_only') AS r, current_setting('statement_timeout') AS t").fetchone()
    ok("depois da pergunta, a conexao volta ao normal", u["u"] == "bot" and "x" != u["s"] and u["r"] == "off" and u["t"] == "0" and nl() == antes, u)
    t0 = time.time(); x = barra("SELECT count(*) FROM generate_series(1, 100000000000)"); ok("livre tem tempo contado", x == "QueryCanceled" and time.time() - t0 < 12, x); bt.close()
    ok("livre: sem perder o % da busca", len(A.LIVRE_PROIBIDO.findall("sem_acento(loja) LIKE '%pg%'")) == 0)
    q("UPDATE bot_mensagens SET recebida_em = now() - interval '2 days' RETURNING 1")
    # o painel: retrato das contas, por link
    PN, TS = "http://127.0.0.1:8100/painel", {"tailscale-user-login": "ana@exemplo.com"}
    def abre(c="/", ts=True, chave=None, m="GET", ap="A" * 43, **h): return httpx.request(m, PN + c, headers={**(TS if ts else {}), **({"cookie": "__Host-aparelho=" + ap} if ap else {}), **({"authorization": "Bearer " + chave} if chave else {}), **h})
    def link(t="painel", de=ANA): texto(t, de=de); r = corpo(ultimas()[0]); m = re.search(r"https://pc-teste\.exemplo\.ts\.net/painel/#([\w-]{43})\n", r); return (m and m[1]), r
    K, r = link(); print(r, "\n"); ok("painel: manda o link", K and "vale por 30 dias" in r and "primeiro dia" in r and "Tailscale" not in r and "só seu" in r and "/painel ajustes" in r, r)
    ok("painel: abre em qualquer internet, so com a chave", abre("/", ts=False).status_code == 200 and abre("/retrato.json", ts=False).status_code == 403 and abre("/retrato.json", ts=False, chave=K).status_code == 200)
    r = abre("/retrato.json", ts=False, chave=K, ap=None); ck = r.headers["set-cookie"]; B2 = re.match(r"__Host-aparelho=([\w-]{43});", ck)[1]; ok("painel: aparelho novo ganha uma marca", all(x in ck.lower() for x in ("httponly", "secure", "path=/", "samesite=lax", "max-age=34560000")) and "domain" not in ck.lower(), ck)
    ok("painel: o terceiro entra, o quarto nao", abre("/retrato.json", chave=K, ap="C" * 43).status_code == 200 and abre("/retrato.json", chave=K, ap="D" * 43).json() == {"erro": "outro aparelho"} and abre("/retrato.json", chave=K, ap=None).status_code == 403)
    ok("painel: os tres continuam abrindo", all(abre("/retrato.json", chave=K, ap=x).status_code == 200 for x in ("A" * 43, B2, "C" * 43)) and q("SELECT cardinality(aparelhos) n FROM painel_retratos ORDER BY id LIMIT 1")[0]["n"] == 3)
    V = link()[0]; abre("/retrato.json", chave=V); q("UPDATE painel_retratos SET criado_em = now() - interval '25 hours' WHERE id = (SELECT max(id) FROM painel_retratos) RETURNING 1"); ok("painel: depois do primeiro dia, so quem ja abriu", abre("/retrato.json", chave=V).status_code == 200 and abre("/retrato.json", chave=V, ap="E" * 43).status_code == 403 and abre("/foto/1", chave=V, ap="E" * 43).status_code == 404)
    idade = lambda t: q("UPDATE painel_retratos SET criado_em = now() - %s::interval WHERE id = (SELECT max(id) FROM painel_retratos) RETURNING 1", t)
    ft_ = q("SELECT id FROM lancamentos WHERE comprovante_path LIKE '%%.jpg' AND status='confirmado' ORDER BY id LIMIT 1"); idade("29 days 23 hours"); ok("painel: em 30 dias ainda abre em quem ja abria", abre("/retrato.json", ts=False, chave=V).status_code == 200)
    idade("30 days 1 minute"); ok("painel: passou dos 30 dias, para ate para quem abria", (abre("/retrato.json", ts=False, chave=V).status_code, abre("/retrato.json", ts=False, chave=V).json()) == (403, {"erro": "vencido"}) and all(abre(f"/foto/{x['id']}", chave=V).status_code == 404 for x in ft_))
    tam = lambda: [x["t"] for x in q("SELECT length(dados) t FROM painel_retratos ORDER BY id")]; t0 = tam(); idade("29 days 23 hours"); cb = psycopg.connect("host=127.0.0.1 port=5544 dbname=fazenda user=bot", autocommit=True); cb.execute("SELECT fn_apagar_retratos()"); t1 = tam()
    idade("30 days 1 minute"); cb.execute("SELECT fn_apagar_retratos()"); cb.close(); ok("painel: apaga a copia so do que venceu", t1 == t0 and tam() == [*t0[:-1], 0] and min(t0) > 0 and abre("/retrato.json", chave=V).json() == {"erro": "vencido"} and abre("/retrato.json", chave=K).status_code == 200, (t0, tam()))
    nv = q("SELECT count(*) n FROM painel_retratos WHERE cancelado_em IS NULL AND criado_em > now() - interval '30 days'")[0]["n"]; texto("/painel ajustes"); ok("painel: ajustes nao conta os vencidos", f"Ana: {nv}," in corpo(ultimas()[0]) and nv < q("SELECT count(*) n FROM painel_retratos WHERE cancelado_em IS NULL")[0]["n"], corpo(ultimas()[0]))
    texto("/painel tailscale"); r = corpo(ultimas()[0]); ok("painel: so pelo Tailscale", "Só pelo Tailscale" in r or "só pelo Tailscale" in r); ok("painel: o link conta do Tailscale", "Not Found" in link()[1])
    ok("painel: outros jeitos de pedir", all(link(x)[0] for x in ("/painel", "me manda o painel", "Abrir o dashboard", "quero ver o painel da fazenda"))); ctl(ia=[], intencao="conversa"); ok("painel solar nao e o painel", link("paguei 900 no painel solar")[0] is None)
    fora = httpx.get("http://127.0.0.1:8100/nao-existe"); igual = lambda r: (r.status_code, r.content) == (fora.status_code, fora.content) and {k for k in r.headers} == {k for k in fora.headers}
    ok("painel: quem esta fora do Tailscale nem sabe que existe", all(igual(abre(c, ts=False, chave=K)) for c in ("", "/", "/retrato.json", "/foto/1", "/fonte.woff2", "/icone.png", "/x")) and igual(abre("/", ts=False, m="POST")) and igual(abre("/", ts=False, m="PUT")))
    ok("painel: cabecalho do Tailscale vindo pelo Funnel nao vale", igual(abre("/", **{"tailscale-funnel-request": "?1"})) and igual(abre("/retrato.json", chave=K, **{"tailscale-funnel-request": "?1"})))
    r = abre(); csp = r.headers.get("content-security-policy", ""); ok("painel: a pagina abre, sem nenhum dado", r.status_code == 200 and "<title>Painel da fazenda" in r.text and "R$ 400" not in r.text and "Ana" not in r.text)
    ok("painel: cabecalhos de seguranca", "default-src 'none'" in csp and "script-src 'sha256-" in csp and "'unsafe-inline'" not in csp.split("script-src")[1].split(";")[0] and "frame-ancestors 'none'" in csp and r.headers["cache-control"] == "no-store" and r.headers["referrer-policy"] == "no-referrer" and "noindex" in r.headers["x-robots-tag"])
    ok("painel: sem a chave certa, nada", [abre("/retrato.json", chave=c).status_code for c in (None, "", "x", K[:-1], K[:-1] + ("a" if K[-1] != "a" else "b"), "' OR 1=1 --", "a" * 43, "a" * 9000)] == [403] * 8)
    r = abre("/retrato.json", chave=K); d = r.json(); ok("painel: o retrato", r.status_code == 200 and d["nome"] == "Ana" and len(d["lancamentos"]) == q("SELECT count(*) n FROM vw_lancamentos")[0]["n"] and d["compras"] and d["vendas"] and d["precos"] and r.headers["cache-control"] == "no-store", {k: len(v) for k, v in d.items()})
    ok("painel: sem telefone e sem registro", "5527" not in r.text and "5511" not in r.text and "perguntou" not in r.text and "log" not in d)
    n0 = len(d["lancamentos"]); lanca("2025-09-09", 12.34, "Frete", d="Depois do retrato"); K2 = link()[0]; d2 = abre("/retrato.json", chave=K2).json()
    ok("painel: o link antigo continua igual, o novo ja mostra", abre("/retrato.json", chave=K).json() == d and len(d2["lancamentos"]) == n0 + 1 and any(x.get("t") == "Depois do retrato" for x in d2["lancamentos"]))
    ok("painel: o banco nao guarda o link", K not in str(q("SELECT id, pessoa_id, link_resumo, criado_em FROM painel_retratos")) and K not in str(q("SELECT * FROM bot_log")) and K not in open("/tmp/bot.log").read())
    ft = q("SELECT id, comprovante_path FROM vw_lancamentos WHERE comprovante_path IS NOT NULL ORDER BY id LIMIT 1")[0]; r = abre(f"/foto/{ft['id']}", chave=K)
    ok("painel: foto do comprovante", r.status_code == 200 and r.headers["content-type"] == "image/jpeg" and r.content[:2] == b"\xff\xd8" and any(x["i"] == ft["id"] and x["f"] == "foto" for x in d["lancamentos"]), r.status_code)
    novo = next(x["i"] for x in d2["lancamentos"] if x.get("t") == "Depois do retrato"); q("UPDATE lancamentos SET comprovante_path='../../etc/passwd' WHERE id=%s RETURNING 1", novo); K3 = link()[0]
    ok("painel: foto so com a chave, e so do que esta no retrato", [abre(f"/foto/{i}", chave=c).status_code for i, c in ((ft["id"], None), (ft["id"], "a" * 43), (novo, K), (999999, K), (novo, K3), (-1, K))] == [404] * 6 and abre("/foto/../../etc/passwd", chave=K).status_code == 404)
    q("UPDATE lancamentos SET status='cancelado', comprovante_path=NULL WHERE id=%s RETURNING 1", novo)
    k, r = link(de=JOAO); ok("painel: quem nao foi liberado nao recebe", k is None and "🔒" in r); texto("/consulta João"); KJ, r = link("/painel", de=JOAO); ok("painel: liberado recebe, sem os ajustes", KJ and "ajustes" not in r and abre("/retrato.json", chave=KJ).json()["nome"] == "João", r)
    texto("/consulta João"); ok("painel: tirou a permissao, o link dele para", abre("/retrato.json", chave=KJ).status_code == 403 and abre("/retrato.json", chave=K).status_code == 200)
    texto("/painel ajustes"); r = corpo(ultimas()[0]); print(r, "\n"); ok("painel: ajustes", "só pelo Tailscale" in r and "Ana: " in r)
    texto("/painel ligar"); r = corpo(ultimas()[0]); ok("painel: ligar abre para qualquer internet", "qualquer internet" in r and abre("/retrato.json", ts=False, chave=K).status_code == 200, r)
    texto("/painel tailscale"); ok("painel: fechar de novo", igual(abre("/", ts=False)) and igual(abre("/retrato.json", ts=False, chave=K)) and abre("/retrato.json", chave=K).status_code == 200)
    b.kill(); b.wait(); b = sobe(); ok("painel: lembra depois de reiniciar", igual(abre("/", ts=False)) and abre("/retrato.json", chave=K).json() == d)
    texto("/painel desligar"); ok("painel: desligado", igual(abre()) and igual(abre("/retrato.json", chave=K)) and link()[0] is None and "desligado" in corpo(ultimas()[0])); texto("/painel ligar")
    texto("/painel cancelar"); r = corpo(ultimas()[0]); ok("painel: cancelar os links", "Cancelei" in r and abre("/retrato.json", chave=K).status_code == 403 and abre(f"/foto/{ft['id']}", chave=K).status_code == 404 and abre("/retrato.json", chave=link()[0]).status_code == 200, r)
    for u in ("leitura", "bot"):
        c = psycopg.connect(f"host=127.0.0.1 port=5544 dbname=fazenda user={u}", autocommit=True)
        for sql in (["SELECT * FROM painel_retratos"] if u == "leitura" else ["DELETE FROM painel_retratos", "UPDATE painel_retratos SET dados='x'"]):
            try: c.execute(sql); ok(f"painel: {u} nao pode {sql[:30]}", False)
            except psycopg.errors.InsufficientPrivilege: ok(f"painel: {u} nao pode {sql[:30]}", True)
    ok("endereco so muda por aviso assinado", httpx.post("http://127.0.0.1:8100/webhook", content=b"{}", headers={"x-forwarded-host": "malvado.com", "x-hub-signature-256": "sha256=0"}).status_code == 401 and q("SELECT valor FROM bot_config WHERE chave='endereco'")[0]["valor"] == "pc-teste.exemplo.ts.net")
    q("UPDATE bot_mensagens SET recebida_em = now() - interval '2 days' RETURNING 1")
    # ajuda
    texto("/ajuda"); r = corpo(ultimas()[0]); print(r, "\n"); cmds = set(re.findall(r'cmd (?:==|in) \(?((?:"/[^"]+"(?:, )?)+)', open(os.path.join(AQUI, "..", "bot", "app.py")).read()))
    ok("ajuda: quem administra ve todos os comandos", len(r) < 3900 and all(any(c in r for c in re.findall(r'"(/[^"]+)"', g)) for g in cmds) and len(cmds) >= 8 and "painel" in r and "*preço*" in r and "*apagar*" in r and "quantos sacos" in r, (len(r), cmds))
    n = len(ctl()["pedidos"]); texto("/Ajuda", de=JOAO); r = corpo(ultimas()[0]); ok("ajuda: os outros veem so o que podem usar", "*preço*" in r and "vendi 10 sacas" in r and not any(x in r for x in ("/log", "/pessoas", "/consulta", "painel", "quanto gastei")) and len(ctl()["pedidos"]) == n, r)
    ok("ajuda: outros jeitos de pedir", all((texto(x), "Tudo que você pode fazer" in corpo(ultimas()[0]))[1] for x in ("ajuda", "Comandos", "menu", "/opções", "/comando-que-nao-existe"))); texto("oi"); ok("oi: aponta para a ajuda", "*/ajuda*" in corpo(ultimas()[0]))
    # compra parcelada
    q("UPDATE bot_mensagens SET recebida_em = now() - interval '2 days' RETURNING 1")  # senao passa do limite de mensagens por dia
    q("UPDATE bot_rascunhos SET atualizado_em = now() - interval '3 days' WHERE estado IN ('aguardando','corrigindo') RETURNING 1")
    ctl(ia=[dict(descricao="Peça do trator", valor=1000, data=hoje, categoria="Manutenção de máquinas", forma_pagamento="cartao", parcelas=3)]); n = nl(); texto("comprei 1000 de peça em 3x no cartão"); e = ultimas()[0]; print(corpo(e), "\n")
    H, MM = D.today(), A.mais_meses; ds = [MM(H, i) for i in (1, 2, 3)]
    ok("resumo da compra parcelada", f"3x de *R$ 333,33* (a primeira, R$ 333,34): {ds[0]:%d/%m}, {ds[1]:%d/%m} e {ds[2]:%d/%m}" in corpo(e) and "*R$ 1.000,00*" in corpo(e))
    toca(e, 0); l = q("SELECT * FROM lancamentos ORDER BY id DESC LIMIT 3")[::-1]
    ok("uma linha por parcela, cada uma no seu mes", nl() == n + 3 and [(x["data"], str(x["valor"]), x["parcela"]) for x in l] == [(ds[0], "333.34", 1), (ds[1], "333.33", 2), (ds[2], "333.33", 3)] and [x["compra_id"] for x in l] == [None, l[0]["id"], l[0]["id"]] and all(x["safra_id"] and x["data_compra"] == H for x in l))
    ok("parcela so entra nas contas no dia", not q("SELECT 1 FROM vw_lancamentos WHERE parcelas=3") and q("SELECT count(*) n, sum(valor) v FROM vw_a_vencer WHERE parcelas=3")[0] == {"n": 3, "v": 1000})
    ctl(ia=[dict(descricao="Peça", valor=1000, data=hoje, categoria="Manutenção de máquinas", parcelas=3)]); texto("1000 de peça em 3x"); ok("parcelada repetida avisa", "Parece repetido" in corpo(ultimas()[0])); toca(ultimas()[0], 2)
    r = pergunta(tipo="a_vencer", periodo="tudo", de="", ate=""); ok("pergunta: parcelas que faltam", "Peça do trator (1/3)" in r and "R$ 333,34" in r and "Total: R$ 1.010,00" in r and "daqui para a frente" in r.lower())
    texto("apagar o último"); e = ultimas()[0]; print(corpo(e), "\n"); ok("apagar compra parcelada mostra o total", "R$ 1.000,00 em 3x" in corpo(e) and "Apaga as 3 parcelas" in corpo(e))
    toca(e, 0); ok("apaga todas as parcelas", nl() == n and not q("SELECT 1 FROM vw_a_vencer WHERE parcelas=3") and corpo(ultimas()[0]) == "🗑️"); toca(e, 0); ok("apagar parcelada duas vezes", "já estava" in corpo(ultimas()[0]))
    P2 = lambda **k: A.dividir_parcelas({"valor": "300", "data": "2027-01-31", "parcelas": 3, "primeira_parcela": None, **k})
    ok("parcelas no fim do mes e com data dita", [d for d, _ in P2()] == [D(2027, 2, 28), D(2027, 3, 31), D(2027, 4, 30)] or [d for d, _ in P2()] == [D(2027, 2, 28), D(2027, 3, 28), D(2027, 4, 28)], P2())
    ok("primeira parcela no dia que a pessoa disse", [d for d, _ in P2(primeira_parcela="2027-01-31")] == [D(2027, 1, 31), D(2027, 2, 28), D(2027, 3, 31)] and sum(v for _, v in P2(valor="100.00", parcelas=7)) == 100)
    ctl(ia=[dict(descricao="Bezerros", valor=6000, data=hoje, categoria="Venda de gado", atividade="Gado", quantidade=4, unidade="cabeca", parcelas=2)]); texto("vendi 4 bezerros por 6000 em 2x"); toca(ultimas()[0], 0)
    r = pergunta(tipo="vendas", atividade="Gado", periodo="hoje"); ok("venda parcelada conta as cabecas uma vez", "4 cabeças" in r and "R$ 1.500,00 por cabeça" in r and "R$ 6.000,00" in r)
    # meeiro do cacau: o exemplo da familia (100 kg colhidos, ele vendeu 70)
    texto("/meeiro"); ok("meeiro sem nada anotado", "Ainda não tem nada" in corpo(ultimas(2)[0]) and "escreva */meeiro*" in corpo(ultimas()[0]))
    ctl(ia=[dict(descricao="Colheita", valor=0, data=hoje, categoria="Outros custos", quantidade=100, unidade="kg", meeiro_acao="colheu"), dict(descricao="Venda do meeiro", valor=1400, data=hoje, categoria="Venda de cacau", quantidade=70, unidade="kg", meeiro_acao="levou")])
    n = nl(); texto("produziu 100 kg de cacau e o meeiro vendeu 70 por 1400"); a, b2 = ultimas(2); print(corpo(a), "\n\n", corpo(b2), "\n")
    ok("resumo da colheita dividida", "50 kg dele e 50 kg da fazenda" in corpo(a) and "Ele ficou com *70 kg*" in corpo(b2) and "R$ 1.400,00" in corpo(b2))
    toca(a, 0); ok("a conta depois da colheita", "A fazenda deve 50 kg para ele" in corpo(ultimas()[0])); toca(b2, 0); r = corpo(ultimas()[0]); print(r, "\n"); ok("o meeiro deve 20 kg", "Ele deve 20 kg para a fazenda" in r and "vale uns R$ 400, no preço de 11/01" in r)
    ok("cacau do meeiro nao entra no dinheiro da fazenda", nl() == n and not q("SELECT 1 FROM vw_lancamentos WHERE valor=1400"))
    toca(b2, 0); ok("tocar duas vezes nao repete o cacau", "resolvido" in corpo(ultimas()[0]) and q("SELECT count(*) n FROM meeiro_cacau")[0]["n"] == 2)
    ctl(ia=[dict(descricao="Adubo do cacau", valor=1000, data=hoje, categoria="Adubo / fertilizante", atividade="Cacau", dividir_meeiro=True)]); texto("paguei 1000 de adubo do cacau"); e = ultimas()[0]; print(corpo(e), "\n")
    ok("adubo dividido no resumo", "Dividido com o meeiro: R$ 500,00 é dele" in corpo(e)); toca(e, 0); l = q("SELECT * FROM lancamentos ORDER BY id DESC LIMIT 1")[0]; ok("o gasto entra inteiro, com a parte dele anotada", l["valor"] == 1000 and l["parte_meeiro"] == 500 and l["meeiro_id"])
    ctl(ia=[dict(descricao="Pulverização com jatão", valor=300, data=hoje, categoria="Defensivos", atividade="Cacau", dividir_meeiro=True, parcelas=3, primeira_parcela=hoje)]); texto("300 de pulverização do cacau em 3x, a primeira hoje"); toca(ultimas()[0], 0)
    ctl(ia=[dict(descricao="Parte do adubo", valor=200, data=hoje, categoria="Outros recebimentos", meeiro_acao="pagou", forma_pagamento="pix")]); texto("o meeiro pagou 200 da parte dele do adubo"); e = ultimas()[0]; ok("pagamento do meeiro", "Pagamento do meeiro" in corpo(e) and "Acerto do meeiro" in corpo(e)); toca(e, 0)
    r = pergunta(tipo="meeiro"); ok("a conta completa do meeiro", all(x in r for x in ("Cacau colhido: 100 kg", "Parte dele: 50 kg", "Já ficou com: 70 kg", "Gastos divididos: R$ 1.100,00", "Parte dele: R$ 550,00", "Já pagou: R$ 200,00", "Ele deve R$ 350,00 para a fazenda", "Ele deve 20 kg")), r)
    ctl(ia=[dict(descricao="Acerto", valor=0, data=hoje, categoria="Outros custos", quantidade=2, unidade="arroba", meeiro_acao="devolveu")]); texto("o meeiro entregou 2 arrobas"); e = ultimas()[0]; ok("arroba vira quilo", "30 kg (2 arrobas)" in corpo(e)); toca(e, 0); ok("virou: a fazenda deve", "A fazenda deve 10 kg para ele" in corpo(ultimas()[0]))
    texto("apagar"); rs = ultimas()[0]["interactive"]["action"]["sections"][0]["rows"]; x = next(r for r in rs if r["title"].startswith("🤝 30 kg")); manda(ANA, "interactive", {"type": "list_reply", "list_reply": x}); e = ultimas()[0]; ok("apagar cacau do meeiro", "*30 kg* · Cacau entregue" in corpo(e)); toca(e, 0); ok("apagou o cacau, nao outro com o mesmo numero", q("SELECT count(*) n FROM meeiro_cacau WHERE status='cancelado'")[0]["n"] == 1 and q("SELECT saldo_kg FROM vw_meeiro")[0]["saldo_kg"] == -20)
    ctl(ia=[dict(descricao="Colheita", valor=0, data=hoje, categoria="Outros custos", meeiro_acao="colheu")]); texto("colhi cacau"); e = ultimas()[0]; ok("sem os quilos, pergunta", "quantos quilos" in corpo(e))
    ctl(ia=[dict(descricao="Colheita", valor=0, data=hoje, categoria="Outros custos", quantidade=1, unidade="saca", meeiro_acao="colheu")]); texto("1 saca"); ok("completou com saca", "60 kg (1 saca)" in corpo(ultimas()[0]), corpo(ultimas()[0])); toca(ultimas()[0], 2)
    texto("/meeiro José"); ok("dar o nome ao meeiro", q("SELECT nome FROM meeiros") == [{"nome": "José"}]); texto("/meeiro Antônio"); ok("segundo meeiro", len(q("SELECT 1 FROM meeiros")) == 2)
    ctl(ia=[dict(descricao="Colheita", valor=0, data=hoje, categoria="Outros custos", quantidade=40, unidade="kg", meeiro_acao="colheu")]); texto("colhi 40 kg de cacau"); e = ultimas()[0]; rs = e["interactive"]["action"]["sections"][0]["rows"]; ok("com dois meeiros, pergunta qual", "qual meeiro" in corpo(e) and [r["title"] for r in rs] == ["👤 Antônio", "👤 José", "❌ Cancelar"])
    manda(ANA, "interactive", {"type": "list_reply", "list_reply": rs[0]}); e = ultimas()[0]; ok("escolheu o meeiro", "de Antônio" in corpo(e)); toca(e, 0); ok("cada um com a sua conta", [(r["nome"], r["saldo_kg"]) for r in q("SELECT * FROM vw_meeiro ORDER BY nome")] == [("Antônio", 20), ("José", -20)])
    texto("/meeiro tirar antônio"); texto("/meeiro tirar José"); ok("nao fica sem meeiro", "único" in corpo(ultimas()[0]) and [r["nome"] for r in q("SELECT nome FROM vw_meeiro")] == ["José"])
    ctl(ia=[dict(descricao="Venda do meeiro", valor=0, data=hoje, categoria="Outros custos", quantidade=5, unidade="kg", meeiro_acao="levou")]); texto("o meeiro pegou 5 kg", de=JOAO); toca(ultimas()[0], 0, de=JOAO); ok("quem nao pode ver as contas anota, mas nao ve o saldo", corpo(ultimas()[0]) == "✅")
    # adiantamento: a mao de obra deu 100, ele pegou 300, e a diferenca e acertada em cacau (preco do teste: 1.201 a saca, 20,02 o quilo)
    texto("/meeiro Bento"); S = lambda: q("SELECT saldo_kg, saldo_rs FROM vw_meeiro WHERE nome='Bento'")[0]
    ctl(ia=[dict(descricao="Mão de obra", valor=100, data=hoje, categoria="Mão de obra - diárias", meeiro_acao="trabalhou", meeiro="Bento"), dict(descricao="Adiantamento", valor=300, data=hoje, categoria="Mão de obra - diárias", meeiro_acao="recebeu", meeiro="Bento", forma_pagamento="dinheiro")])
    n = nl(); texto("a mão de obra do Bento deu 100 e ele pegou 300"); a, b2 = ultimas(2); print(corpo(a), "\n\n", corpo(b2), "\n"); ok("resumo da mao de obra e do adiantamento", "Mão de obra dele: *R$ 100,00*" in corpo(a) and "não é pagamento" in corpo(a) and "*R$ 300,00*" in corpo(b2) and "conta de Bento, como recebido" in corpo(b2))
    toca(a, 0); ok("mao de obra: a fazenda deve", "A fazenda deve R$ 100,00 para ele" in corpo(ultimas()[0])); toca(b2, 0); r = corpo(ultimas()[0]); print(r, "\n")
    ok("adiantamento: ele deve 200", "Ele deve R$ 200,00 para a fazenda" in r and "dá uns 10 kg de cacau" in r and S() == {"saldo_kg": 0, "saldo_rs": -200}); l = q("SELECT * FROM vw_lancamentos ORDER BY id DESC LIMIT 1")[0]
    ok("so o dinheiro que saiu entra como gasto", nl() == n + 1 and l["valor"] == 300 and l["categoria"] == "Mão de obra - meeiro" and l["grupo"] == "custeio" and l["atividade"] == "Cacau")
    ctl(ia=[dict(descricao="Acerto", valor=0, data=hoje, categoria="Outros custos", meeiro_acao="acertou", meeiro="Bento")]); texto("acerta em cacau o que o Bento deve"); e = ultimas()[0]; print(corpo(e), "\n"); ok("acerto em cacau pelo preco do dia", "Dívida de *R$ 200,00* vira *9,99 kg*" in corpo(e) and "a R$ 20,02 o quilo, preço de 11/01" in corpo(e))
    toca(e, 1); ctl(ia=[dict(descricao="Acerto", valor=200, data=hoje, categoria="Outros custos", quantidade=9.99, unidade="kg", preco_unitario=25, meeiro_acao="acertou", meeiro="Bento")]); texto("é a 25 o quilo"); e = ultimas()[0]; ok("corrigir o preco refaz os quilos", "vira *8 kg*" in corpo(e) and "a R$ 25,00 o quilo\n" in corpo(e), corpo(e))
    toca(e, 0); r = corpo(ultimas()[0]); print(r, "\n"); ok("a divida virou cacau", "Ele deve 8 kg para a fazenda" in r and "Dinheiro acertado" in r and S() == {"saldo_kg": -8, "saldo_rs": 0} and nl() == n + 1)
    ctl(ia=[dict(descricao="Entrega", valor=0, data=hoje, categoria="Outros custos", quantidade=8, unidade="kg", meeiro_acao="devolveu", meeiro="Bento")]); texto("o Bento entregou 8 kg"); toca(ultimas()[0], 0); ok("entregou o cacau: tudo zerado", S() == {"saldo_kg": 0, "saldo_rs": 0} and "Cacau acertado" in corpo(ultimas()[0]))
    ctl(ia=[dict(descricao="Acerto", valor=0, data=hoje, categoria="Outros custos", meeiro_acao="acertou", meeiro="Bento")]); texto("acerta o Bento em cacau"); ok("sem divida, pergunta quanto", "quantos quilos, e por quantos reais" in corpo(ultimas()[0])); toca(ultimas()[0], 0)
    r = pergunta(tipo="meeiro", meeiro="Bento"); ok("conta completa com adiantamento", all(x in r for x in ("Mão de obra dele: R$ 100,00", "Já recebeu: R$ 300,00", "Pago em cacau: R$ 200,00", "Descontado da dívida em dinheiro: 8 kg", "Entregou para a fazenda: 8 kg")) and "José" not in r, r)
    texto("apagar"); rs = ultimas()[0]["interactive"]["action"]["sections"][0]["rows"]; x = next(r for r in rs if r["title"] == "🤝 R$ 100,00"); manda(ANA, "interactive", {"type": "list_reply", "list_reply": x}); e = ultimas()[0]; ok("apagar a mao de obra", "Mão de obra do meeiro (Bento)" in corpo(e)); toca(e, 0); ok("apagou so a mao de obra", S() == {"saldo_kg": 0, "saldo_rs": -100} and nl() == n + 1)
    ctl(ia=[dict(descricao="Acerto", valor=50, data=hoje, categoria="Outros custos", meeiro_acao="acertou")]); texto("acerta 50 em cacau"); e = ultimas()[0]; x = next(r for r in e["interactive"]["action"]["sections"][0]["rows"] if "Bento" in r["title"]); manda(ANA, "interactive", {"type": "list_reply", "list_reply": x}); ok("escolheu o meeiro e a conta sai feita", "R$ 50,00* vira *2,50 kg*" in corpo(ultimas()[0]), corpo(ultimas()[0])); toca(ultimas()[0], 2)
    texto("/meeiro tirar Bento")
    ctl(ia=[], intencao="conversa"); texto("/meeiro Zé", de=JOAO); ok("so quem administra mexe nos meeiros", not q("SELECT 1 FROM meeiros WHERE nome='Zé'"))
    q("INSERT INTO bot_rascunhos (pessoa_id, wamid_origem, dados, estado) SELECT id, 'velho', '{\"descricao\":\"Antigo\",\"valor\":\"12.00\",\"data\":\"2026-12-20\",\"categoria\":\"Frete\",\"categoria_nova\":false,\"grupo\":\"custeio\",\"atividade\":\"Geral\",\"contraparte\":null,\"forma_pagamento\":null,\"beneficiario\":null,\"quantidade\":null,\"unidade\":null,\"preco_unitario\":null,\"tipo_cafe\":null,\"duvida\":null}', 'aguardando' FROM pessoas WHERE nome='Ana' RETURNING 1")
    i = q("SELECT id FROM bot_rascunhos WHERE wamid_origem='velho'")[0]["id"]; n = nl(); manda(ANA, "interactive", {"type": "button_reply", "button_reply": {"id": f"ok:{i}", "title": "x"}}); ok("rascunho da versao antiga ainda salva", nl() == n + 1)
    # emprestimo: a conta, conferida com numeros feitos por fora
    import emprestimo as EM; D_ = A.Decimal; dt = D.fromisoformat
    emp = lambda v, tx, per, d0, *pg: {"data": dt(d0), "inicio": D_(v), "taxa": D_(tx), "periodo": per, "pagamentos": [{"data": dt(x), "valor": D_(y), "quitou": z} for x, y, z in pg]}
    ok("juros: 12% ao ano em 1 ano", EM.deve_em(emp("50000", "12", "ano", "2026-12-27"), dt("2027-12-27")) == D_("56000.00"))
    ok("juros: 12% ao ano em 1 ano e 3 meses", EM.deve_em(emp("50000", "12", "ano", "2026-12-27"), dt("2028-03-27")) == D_("57609.29"), EM.deve_em(emp("50000", "12", "ano", "2026-12-27"), dt("2028-03-27")))
    ok("juros: 1% ao mes em 15 meses", EM.deve_em(emp("30000", "1", "mes", "2026-12-27"), dt("2028-03-27")) == D_("34829.07"), EM.deve_em(emp("30000", "1", "mes", "2026-12-27"), dt("2028-03-27")))
    ok("juros: sem juros nao muda", EM.deve_em(emp("7000", "0", "ano", "2026-01-31"), dt("2029-05-10")) == 7000)
    ok("juros: paga uma parte no meio", EM.deve_em(emp("10000", "1", "mes", "2026-01-10", ("2026-07-10", "4000", False)), dt("2027-01-10")) == D_("7022.17"), EM.deve_em(emp("10000", "1", "mes", "2026-01-10", ("2026-07-10", "4000", False)), dt("2027-01-10")))
    price = [(str(EM.mais_meses(dt("2026-01-10"), i)), "888.49", False) for i in range(1, 13)]
    ok("juros: 12 parcelas iguais zeram a divida", abs(EM.deve_em(emp("10000", "1", "mes", "2026-01-10", *price[:-1]), dt("2027-01-10")) - D_("888.49")) < D_("0.10"))
    ok("meses: conta os dias que sobram", EM.meses_entre(dt("2026-01-31"), dt("2026-02-28")) == 1 and EM.meses_entre(dt("2026-01-10"), dt("2026-02-24")) == 1 + D_(14) / 28 and EM.meses_entre(dt("2026-05-01"), dt("2026-05-01")) == 0)
    ok("prazo por extenso", [EM.texto_prazo(*x) for x in ((15,), (12,), (1,), (24, 10), (0, 45), (13, 1))] == ["1 ano e 3 meses", "1 ano", "1 mês", "2 anos e 10 dias", "45 dias", "1 ano, 1 mês e 1 dia"])
    ok("taxa no outro periodo", A.texto_juros("12", "ano") == "*12% ao ano* (0,95% ao mês)" and A.texto_juros("1.49", "mes") == "*1,49% ao mês* (19,42% ao ano)" and A.taxa_br("0.7974") == "0,7974%" and A.taxa_br("10") == "10%")
    ok("IOF estimado", EM.iof_estimado(D_(50000), 456) == (D_("190.00"), D_("1686.50")))
    q("UPDATE bot_mensagens SET recebida_em = now() - interval '2 days' RETURNING 1")
    # anotar: pergunta so o que falta
    n, saldo0 = nl(), q("SELECT sum(valor_com_sinal) s FROM vw_lancamentos")[0]["s"]; hj = datetime.now(A.FUSO).date()
    ctl(ia=[dict(descricao="Empréstimo", valor=50000, data=hoje, contraparte="Banco Exemplo", emprestimo=dict(iof=190, seguro=300))]); texto("peguei 50 mil no Banco Exemplo, IOF 190 e seguro 300"); e = ultimas()[0]; ok("emprestimo: faltaram os juros", "Quanto é de juros" in corpo(e), corpo(e))
    ctl(ia=[dict(descricao="Empréstimo", valor=50000, data=hoje, contraparte="Banco Exemplo", emprestimo=dict(iof=190, seguro=300, juros=12))]); texto("12%"); e = ultimas()[0]; ok("emprestimo: ao mes ou ao ano?", "12% são ao mês ou ao ano" in corpo(e) and [botao(e, i)["title"] for i in (0, 1)] == ["Ao mês", "Ao ano"], corpo(e)); velho = e
    toca(e, 1); e = ultimas()[0]; ok("emprestimo: descontado ou somado?", "Como entraram o IOF e o seguro" in corpo(e) and botao(e, 0)["title"] == "Descontado"); print(corpo(e), "\n")
    toca(velho, 0); ok("emprestimo: botao de uma pergunta ja respondida", "já foi respondido" in corpo(ultimas()[0])); toca(e, 0); e = ultimas()[0]; c = corpo(e); print(c, "\n")
    ok("emprestimo: resumo com a conta", all(x in c for x in ("*Empréstimo* de *R$ 50.000,00*", "Banco Exemplo", "*12% ao ano* (0,95% ao mês)", "IOF R$ 190,00 e seguro R$ 300,00, descontados", "Caiu na conta: *R$ 49.510,00*", "1 ano (", "*R$ 56.000,00*", "não conta como entrada")) and len(c) < 1024 and "⚠️" not in c, c)
    toca(e, 0); x = q("SELECT * FROM emprestimos"); ok("emprestimo: salvou", len(x) == 1 and (x[0]["nome"], x[0]["valor"], x[0]["taxa"], x[0]["periodo"], x[0]["custos"], x[0]["iof"], x[0]["seguro"]) == ("Banco Exemplo", 50000, 12, "ano", "descontado", 190, 300), x)
    ok("emprestimo: nao mexe nas contas da fazenda", nl() == n and q("SELECT sum(valor_com_sinal) s FROM vw_lancamentos")[0]["s"] == saldo0 and q("SELECT 1 FROM bot_log WHERE acao='confirmou' AND grupo='emprestimo' AND detalhe='pegou, 12%% ao ano'"))
    ctl(ia=[dict(descricao="Empréstimo", valor=50000, data=hoje, contraparte="banco exemplo", emprestimo=dict(juros=12, juros_periodo="ano"))]); texto("peguei 50 mil no banco exemplo a 12% ao ano"); e = ultimas()[0]; ok("emprestimo: avisa se for repetido", "Parece repetido" in corpo(e) and botao(e, 0)["title"] == "Salvar mesmo assim" and "Sem IOF e seguro" in corpo(e)); toca(e, 2)
    ctl(ia=[dict(descricao="Empréstimo", valor=1000, data=hoje, emprestimo=dict(juros=12, juros_periodo="mes"))]); texto("peguei mil a 12% ao mês"); ok("emprestimo: juros estranhos", "muito alto. Confira se não é ao ano" in corpo(ultimas()[0])); toca(ultimas()[0], 2)
    # um antigo, com vencimento, custos na divida e prazo dito em meses
    d0 = EM.mais_meses(hj, -12)
    ctl(ia=[dict(descricao="Financiamento", valor=20000, data=d0.isoformat(), contraparte="Tio Zé", emprestimo=dict(juros=1, juros_periodo="mes", iof=400, custos="somado", prazo_meses=18))]); texto("faz um ano que peguei 20 mil com o Tio Zé, 1% ao mês, 400 de IOF somado, para pagar em 1 ano e meio"); e = ultimas()[0]; c = corpo(e); print(c, "\n")
    ok("emprestimo: somado na divida e com vencimento", "A dívida começa em *R$ 20.400,00*" in c and f"no vencimento ({EM.mais_meses(d0, 18):%d/%m/%Y}): *{A.reais(D_('20400') * D_('1.01') ** 18)}*" in c and "2 anos" not in c, c); toca(e, 0)
    pe = lambda **k: (ctl(consulta=dict(tipo="emprestimo", emprestimo=k)), texto("pergunta do emprestimo"), corpo(ultimas()[0]))[2]
    r = pe(quando=[dict(meses=12), dict(meses=15)]); print(r, "\n")
    ok("emprestimo: quanto vou pagar daqui 1 ano e 3 meses", all(x in r for x in ("*Banco Exemplo*", "Hoje deve *R$ 50.000,00*", f"1 ano ({EM.mais_meses(hj, 12):%d/%m/%Y}): *R$ 56.000,00*", f"1 ano e 3 meses ({EM.mais_meses(hj, 15):%d/%m/%Y}): *{A.reais(D_('50000') * D_('1.12') ** D_('1.25'))}*", "*Tio Zé*", f"Hoje deve *{A.reais(D_('20400') * D_('1.01') ** 12)}*", "*Somando os 2*", "no vencimento")), r)
    r = pe(qual="Banco Exemplo"); ok("emprestimo: so um, nos prazos de sempre", "Tio Zé" not in r and "Somando" not in r and all(x in r for x in ("6 meses (", "1 ano e 6 meses (", "2 anos (")), r)
    r = pe(quando=[dict(data=EM.mais_meses(hj, 12).isoformat()), dict(dias=45), dict(data="2020-01-01"), dict(data="x")], qual="Banco Exemplo"); ok("emprestimo: em dia certo e em dias", "no dia (" in r and "45 dias (" in r and "2020" not in r and "hoje (" in r, r)
    ctl(ia=[dict(descricao="Pagamento", valor=10000, data=hoje, emprestimo=dict(acao="pagou"))]); texto("paguei 10 mil do empréstimo"); e = ultimas()[0]; rs_ = e["interactive"]["action"]["sections"][0]["rows"]; ok("emprestimo: pagamento de qual?", "qual empréstimo" in corpo(e) and [x["title"] for x in rs_] == ["🏦 Tio Zé", "🏦 Banco Exemplo", "❌ Cancelar"], rs_)
    manda(ANA, "interactive", {"type": "list_reply", "list_reply": rs_[1]}); e = ultimas()[0]; ok("emprestimo: resumo do pagamento", "Pagamento de empréstimo* de *R$ 10.000,00*" in corpo(e) and "Banco Exemplo" in corpo(e) and "Não entra nos gastos" in corpo(e), corpo(e)); toca(e, 0); r = corpo(ultimas()[0]); print(r, "\n")
    ok("emprestimo: abateu", "Falta *R$ 40.000,00*" in r and "quitei" not in r and nl() == n, r); r = pe(qual="Banco Exemplo", quando=[dict(meses=12)]); ok("emprestimo: a conta segue do que sobrou", "Já pagou: R$ 10.000,00" in r and "*R$ 44.800,00*, R$ 4.800,00 de juros" in r, r)
    v = A.reais(D_("20400") * D_("1.01") ** 12); ctl(ia=[dict(descricao="Quitação", valor=22000, data=hoje, emprestimo=dict(acao="quitou", qual="Tio Zé"))]); texto("quitei o do Tio Zé com 22 mil"); e = ultimas()[0]; ok("emprestimo: quitar", "fica *quitado*" in corpo(e) and "mais do que falta" not in corpo(e), corpo(e)); toca(e, 0); r = corpo(ultimas()[0]); print(r, "\n"); ok("emprestimo: quitado, com os juros que pagou", "Quitado" in r and "Pagou R$ 22.000,00 no total, R$ 1.600,00 de juros" in r, r)
    r = pe(); ok("emprestimo: o quitado sai da conta", "Tio Zé" not in r and "Banco Exemplo" in r); r = pe(qual=f"Tio Zé de {d0:%d/%m/%y}"); ok("emprestimo: mas da para perguntar dele", "Quitado" in r and "Hoje deve" not in r, r)
    ctl(ia=[dict(descricao="Pagamento", valor=39500, data=hoje, emprestimo=dict(acao="pagou"))]); texto("paguei 39500 do empréstimo"); e = ultimas()[0]; ok("emprestimo: so um aberto, nao pergunta qual", "Banco Exemplo" in corpo(e) and botao(e, 0)["title"] == "Confirmar"); toca(e, 0); r = corpo(ultimas()[0]); ok("emprestimo: sobrou um resto, ensina a quitar", "Falta *R$ 500,00*" in r and "quitei o empréstimo com 39.500" in r, r)
    texto("apagar"); rs_ = ultimas()[0]["interactive"]["action"]["sections"][0]["rows"]; ok("emprestimo: aparece na lista de apagar", rs_[0]["title"] == "🏦 R$ 39.500,00" and "Pagamento do empréstimo: Banco Exemplo" in rs_[0]["description"], rs_[:2])
    manda(ANA, "interactive", {"type": "list_reply", "list_reply": rs_[0]}); toca(ultimas()[0], 0); ok("emprestimo: apagou o pagamento", "*R$ 40.000,00*" in pe(qual="Banco Exemplo"))
    PJ = lambda: (lambda k: httpx.get("http://127.0.0.1:8100/painel/retrato.json", headers={"authorization": "Bearer " + k, "cookie": "__Host-aparelho=" + "A" * 43}).json())(re.search(r"/painel/#([\w-]{43})", (texto("painel"), corpo(ultimas()[0]))[1])[1])
    j = PJ()["emprestimos"]; ok("emprestimo: vai para o painel", [(x["n"].split(" de ")[0], x["deve"]) for x in j] == [("Tio Zé", 0.0), ("Banco Exemplo", 40000.0)] and "quitado" in j[0] and j[1]["prev"][1][0] == "1 ano" and j[1]["prev"][1][2] == 44800.0 and (j[1]["caiu"], j[1]["pago"]) == (49510.0, 10000.0), j)
    i = q("SELECT id FROM emprestimos WHERE nome='Banco Exemplo'")[0]["id"]; manda(ANA, "interactive", {"type": "list_reply", "list_reply": {"id": f"ve_e:{i}", "title": "x"}}); e = ultimas()[0]; ok("emprestimo: apagar avisa dos pagamentos", "apaga também o pagamento dele" in corpo(e), corpo(e)); toca(e, 0); ok("emprestimo: apagou com os pagamentos", not q("SELECT 1 FROM emprestimo_pagamentos WHERE status='confirmado' AND emprestimo_id=%s", i) and "Banco Exemplo" not in pe())
    ctl(ia=[dict(descricao="Pagamento", valor=100, data=hoje, emprestimo=dict(acao="pagou"))]); texto("paguei 100 do empréstimo"); ok("emprestimo: pagamento sem emprestimo aberto", "Não tem nenhum empréstimo em aberto" in corpo(ultimas()[0]) and q("SELECT estado FROM bot_rascunhos ORDER BY id DESC LIMIT 1")[0]["estado"] == "cancelado")
    # simular nao salva nada
    k = q("SELECT count(*) n FROM emprestimos")[0]["n"]; r = pe(valor=50000, juros=12, juros_periodo="ano", quando=[dict(meses=12), dict(meses=15)]); print(r, "\n")
    ok("simular emprestimo", "Simulação de R$ 50.000,00" in r and "*R$ 56.000,00*, R$ 6.000,00 de juros" in r and "R$ 57.609,29" in r and "crédito rural costuma dar uns R$ 190,00" in r and "R$ 1.686,50" in r and "não anotei nada" in r and q("SELECT count(*) n FROM emprestimos")[0]["n"] == k, r)
    r = pe(valor=30000, juros=1, juros_periodo="mes", iof=100, seguro=200, custos="somado", quando=[dict(meses=15)]); ok("simular com IOF e seguro na divida", "começaria em *R$ 30.300,00*" in r and "Falta o IOF" not in r and A.reais(D_(30300) * D_("1.01") ** 15) in r, r)
    r = pe(valor=30000); ok("simular sem dizer os juros", "preciso saber os juros" in r and "Simulação" not in r, r); ctl(consulta=dict(tipo="emprestimo", grafico=True, emprestimo=dict(valor=30000, juros=1, juros_periodo="mes"))); texto("gráfico"); ok("simular com grafico", "image" in ultimas()[0] and "Simulação" in corpo(ultimas()[0]))
    if q("SELECT pode_consultar p FROM pessoas WHERE nome='João'")[0]["p"]: texto("/consulta João")
    ctl(consulta=dict(tipo="emprestimo", emprestimo={})) ; texto("quanto devo do empréstimo?", de=JOAO); ok("emprestimo: quem nao foi liberado nao ve", "🔒" in corpo(ultimas()[0])); ctl()
    while ctl()["restam"]: httpx.post("http://127.0.0.1:9100/v1/messages", json={})
    # permissoes
    bot = psycopg.connect("host=127.0.0.1 port=5544 dbname=fazenda user=bot", autocommit=True)
    for s in ("DELETE FROM lancamentos", "UPDATE lancamentos SET valor=1", "UPDATE pessoas SET admin=true", "DELETE FROM bot_log", "DELETE FROM cotacao_cafe", "UPDATE bot_log SET nome='x'", "DROP TABLE lancamentos", "DELETE FROM meeiro_cacau", "UPDATE meeiro_cacau SET kg=1", "UPDATE meeiros SET parte=0.1", "DELETE FROM emprestimos", "UPDATE emprestimos SET taxa=0", "UPDATE emprestimo_pagamentos SET valor=1"):
        try: bot.execute(s); ok("bot nao pode: " + s, False)
        except psycopg.errors.InsufficientPrivilege: ok("bot nao pode: " + s, True)
    try: psycopg.connect("host=127.0.0.1 port=5544 dbname=fazenda user=leitura").execute("SELECT * FROM bot_log"); ok("painel nao ve o registro", False)
    except psycopg.errors.InsufficientPrivilege: ok("painel nao ve o registro", True)
    lt = psycopg.connect("host=127.0.0.1 port=5544 dbname=fazenda user=leitura", autocommit=True)
    sys.path.insert(0, os.path.join(AQUI, "..", "painel")); import montar_painel as MP
    for _, c in MP.CARTOES:
        try: r = lt.execute(c["sql"].replace("{{periodo}}", "true")); ls = r.fetchall(); ok("painel: " + c["nome"], ls and [d.name for d in r.description], ls)
        except psycopg.Error as e: ok("painel: " + c["nome"], False, e)
        if c["nome"] in ("Preços", "Conta do meeiro", "Parcelas a vencer"): print("\n".join(str(x) for x in ls[:9]))
    ok("painel sem quadros um por cima do outro", not any(a is not b and a[0] < b[0] + b[3] and b[0] < a[0] + a[3] and a[1] < b[1] + b[2] and b[1] < a[1] + a[2] for a, _ in MP.CARTOES for b, _ in MP.CARTOES))
    ok("painel ve o preco do cafe", lt.execute("SELECT count(*) FROM vw_cotacao_cafe").fetchone()[0] > 5); ok("painel ve o que falta confirmar", lt.execute("SELECT count(*) FROM vw_aguardando_confirmacao").fetchone()[0] >= 2)
finally:
    b.kill(); f.kill()
print(f"\n{len(erros)} falhas", erros); print(open("/tmp/bot.log").read()[-1800:])
