import hashlib, hmac, json, os, subprocess, sys, tempfile, time, httpx, psycopg
from psycopg.rows import dict_row
AQUI = os.path.dirname(os.path.abspath(__file__))
pasta = tempfile.mkdtemp()
env = {**os.environ, "BANCO": "host=127.0.0.1 port=5544 dbname=fazenda user=bot", "WHATSAPP_TOKEN": "TOKEN", "WHATSAPP_NUMERO_ID": "149",
       "META_APP_SECRET": "segredo", "WEBHOOK_SENHA": "senha", "IA_CHAVE": "k", "IA_MODELO": "modelo-de-teste", "IA_CABECALHO": "versao-da-api: 1", "IA_EMPRESA": "Empresa de IA", "IA_URL": "http://127.0.0.1:9100",
       "GRAPH_URL": "http://127.0.0.1:9100/graph", "PASTA_COMPROVANTES": pasta, "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1"}
os.environ.update(NO_PROXY="127.0.0.1", no_proxy="127.0.0.1")
logf = open("/tmp/bot.log", "w")
def sobe():
    p = subprocess.Popen([sys.executable, "-m", "uvicorn", "app:app", "--port", "8100", "--no-access-log"], cwd=os.path.join(AQUI, "..", "bot"), env=env, stdout=logf, stderr=logf)
    for _ in range(60):
        try:
            if httpx.get("http://127.0.0.1:8100/saude").text == "ok": return p
        except httpx.HTTPError: time.sleep(.25)
    raise SystemExit(open("/tmp/bot.log").read())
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
    r = httpx.post("http://127.0.0.1:8100/webhook", content=raw, headers={"x-hub-signature-256": "sha256=" + hmac.new(assina.encode(), raw, hashlib.sha256).hexdigest()})
    if espera:
        for _ in range(200):
            if not q("SELECT 1 FROM bot_mensagens WHERE estado IN ('novo','processando')"): break
            time.sleep(.05)
    return r.status_code
texto = lambda t, de=ANA, **k: manda(de, "text", {"body": t}, **k)
def ultimas(n=1): return ctl()["enviadas"][-n:]
def corpo(e): return e.get("text", {}).get("body") or e.get("interactive", {}).get("body", {}).get("text") or e.get("reaction", {}).get("emoji")
def botao(e, i): return e["interactive"]["action"]["buttons"][i]["reply"]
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
    ctl(ia=[dict(descricao="Uso pessoal", valor=500, data=hoje, categoria="Retirada")]); texto("tiraram 500"); e = ultimas()[0]; nomes = [b["reply"]["title"] for b in e["interactive"]["action"]["buttons"]]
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
    ctl(ia=[], intencao="desfazer"); texto("apagar o último", de=ANA); e = ultimas()[0]; n = nl(); toca(e, 0); ok("apagar o ultimo", nl() == n - 1 and corpo(ultimas()[0]) == "🗑️")
    ctl(ia=[], intencao="pergunta"); texto("quanto gastei esse mes?"); ok("pergunta", "painel" in corpo(ultimas()[0]))
    manda(ANA, "audio", {"id": "a"}); ok("audio", "microfone do teclado" in corpo(ultimas()[0]))
    # data de outra safra
    ctl(ia=[dict(descricao="Adubo", valor=10, data="2027-08-02", categoria="Frete")]); texto("x"); e = ultimas()[0]; ok("data futura avisa", "futuro" in corpo(e)); toca(e, 0); ok("cria a safra nova", q("SELECT safra FROM vw_lancamentos ORDER BY id DESC LIMIT 1")[0]["safra"] == "2027/28")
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
    # permissoes
    bot = psycopg.connect("host=127.0.0.1 port=5544 dbname=fazenda user=bot", autocommit=True)
    for s in ("DELETE FROM lancamentos", "UPDATE lancamentos SET valor=1", "UPDATE pessoas SET admin=true", "DELETE FROM bot_log", "UPDATE bot_log SET nome='x'", "DROP TABLE lancamentos"):
        try: bot.execute(s); ok("bot nao pode: " + s, False)
        except psycopg.errors.InsufficientPrivilege: ok("bot nao pode: " + s, True)
    try: psycopg.connect("host=127.0.0.1 port=5544 dbname=fazenda user=leitura").execute("SELECT * FROM bot_log"); ok("painel nao ve o registro", False)
    except psycopg.errors.InsufficientPrivilege: ok("painel nao ve o registro", True)
    lt = psycopg.connect("host=127.0.0.1 port=5544 dbname=fazenda user=leitura", autocommit=True); ok("painel ve o que falta confirmar", lt.execute("SELECT count(*) FROM vw_aguardando_confirmacao").fetchone()[0] >= 2)
finally:
    b.kill(); f.kill()
print(f"\n{len(erros)} falhas", erros); print(open("/tmp/bot.log").read()[-1800:])
