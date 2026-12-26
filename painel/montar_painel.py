#!/usr/bin/env python3
"""Monta (ou atualiza) o painel "Fazenda" no Metabase. Pode rodar mais de uma vez: ele troca os graficos, nao repete.

Uso, no servidor:  python3 ~/projeto-faturamento/painel/montar_painel.py
     python3 .../montar_painel.py wifi       cria tambem o link para ver sem login (usado por ligar_wifi.sh)
     python3 .../montar_painel.py sem-wifi   apaga esse link

Pede o e-mail e a senha do Metabase. Usa so para entrar e nao guarda.
"""
import getpass
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

URL = os.getenv("METABASE_URL", "http://127.0.0.1:3000")
PASTA, PAINEL = "Fazenda", "Painel da fazenda"
FILTRO = "f4ze7da1"  # identificador do filtro de periodo
# cada coisa tem sempre a mesma cor, em todos os graficos (conferidas para daltonismo, tela clara e escura)
ENTROU, GASTOS, RETIRADAS = "#338ced", "#e76624", "#00a888"
CONILON, ARABICA = "#d28e05", "#7a5fe0"
REAL = {"number_style": "currency", "currency": "BRL", "currency_style": "symbol", "number_separators": ",.", "decimals": 2}
SEM_CENTAVO = {**REAL, "decimals": 0}


def colunas(**k):
    return {"column_settings": {json.dumps(["name", n.replace("_", " ")], separators=(",", ":"), ensure_ascii=False): v
                                for n, v in k.items()}}


def barras(dimensao, series, **extra):
    """series = {nome da coluna: cor}"""
    return {"graph.dimensions": [dimensao], "graph.metrics": list(series),
            "series_settings": {n: {"color": c, "title": n} for n, c in series.items()},
            "graph.x_axis.title_text": "", "graph.y_axis.title_text": "", "graph.x_axis.labels_enabled": False,
            "graph.y_axis.labels_enabled": False, **colunas(**{n.replace(" ", "_"): SEM_CENTAVO for n in series}), **extra}


QUILO = "translate(to_char({}, 'FM999,999,990.##'), ',.', '.,') || ' kg'"  # 1.234,5 kg
DINHEIRO = "'R$ ' || translate(to_char({}, 'FM999,999,990.00'), ',.', '.,')"
MES = "(ARRAY['jan','fev','mar','abr','mai','jun','jul','ago','set','out','nov','dez'])[extract(month FROM m)::int] || '/' || to_char(m, 'YY')"
# (largura da tela = 24; linha, coluna, largura, altura)
CARTOES = [
    # uma tabela so, em vez de quatro quadros: no celular cada quadro ocuparia um terco da tela
    ((0, 0, 8, 6), {
        "nome": "Resumo", "tipo": "table", "filtro": True,
        "sql": """WITH t AS (SELECT * FROM vw_lancamentos WHERE {{periodo}})
SELECT nome AS "Resumo", total AS "Total" FROM (
  SELECT 1 AS n, 'Entrou' AS nome, COALESCE(SUM(valor) FILTER (WHERE grupo = 'receita'), 0) AS total FROM t
  UNION ALL SELECT 2, 'Gastos da fazenda', COALESCE(SUM(valor) FILTER (WHERE grupo IN ('custeio', 'investimento')), 0) FROM t
  UNION ALL SELECT 3, 'Retiradas', COALESCE(SUM(valor) FILTER (WHERE grupo = 'retirada'), 0) FROM t
  UNION ALL SELECT 4, 'Saldo', COALESCE(SUM(valor_com_sinal), 0) FROM t
) r ORDER BY n""",
        "ver": colunas(Total=REAL)}),
    ((0, 8, 16, 6), {
        "nome": "Mês a mês", "sobre": "Últimos 12 meses. Não muda com o filtro de período.", "tipo": "bar", "filtro": False,
        "sql": f"""SELECT {MES} AS "Mês",
       COALESCE(SUM(valor) FILTER (WHERE grupo = 'receita'), 0) AS "Entrou",
       COALESCE(SUM(valor) FILTER (WHERE grupo IN ('custeio', 'investimento')), 0) AS "Gastos",
       COALESCE(SUM(valor) FILTER (WHERE grupo = 'retirada'), 0) AS "Retiradas"
  FROM generate_series(
         GREATEST(date_trunc('month', current_date) - interval '11 months',
                  (SELECT date_trunc('month', COALESCE(min(data), current_date)) FROM vw_lancamentos)),
         date_trunc('month', current_date), interval '1 month') AS m
  LEFT JOIN vw_lancamentos l ON l.mes = m::date
 GROUP BY m ORDER BY m""",
        "ver": barras("Mês", {"Entrou": ENTROU, "Gastos": GASTOS, "Retiradas": RETIRADAS},
                      **{"graph.x_axis.scale": "ordinal", "graph.show_values": False})}),
    ((6, 0, 8, 6), {
        "nome": "Preços", "sobre": "Café e cacau: saca de 60 kg. Boi: arroba. Fontes: CCCV, Mercado do Cacau e Incaper. Não muda com o filtro de período.",
        "tipo": "table", "filtro": False,
        "sql": """SELECT tipo AS "Produto", preco AS "Preço", preco - preco_anterior AS "Mudou", dia AS "Dia" FROM (
  SELECT ordem, tipo, preco, preco_anterior, dia, row_number() OVER (PARTITION BY tipo ORDER BY dia DESC) AS n FROM vw_cotacao_cafe
  UNION ALL
  SELECT ordem, nome, preco, preco_anterior, dia, row_number() OVER (PARTITION BY produto ORDER BY dia DESC) FROM vw_cotacao_outras WHERE produto <> 'vaca'
) p WHERE n = 1 ORDER BY ordem""",
        "ver": colunas(Preço=REAL, Mudou=REAL, Dia={"date_style": "D/M/YYYY"})}),
    ((6, 8, 16, 6), {
        "nome": "Café nos últimos 90 dias", "sobre": "Preço da saca de 60 kg em cada dia. Não muda com o filtro de período.", "tipo": "line", "filtro": False,
        "sql": """SELECT dia AS "Dia", max(preco) FILTER (WHERE tipo = 'Conilon') AS "Conilon",
       max(preco) FILTER (WHERE tipo = 'Arábica') AS "Arábica"
  FROM vw_cotacao_cafe WHERE dia > current_date - 90 GROUP BY 1 ORDER BY 1""",
        "ver": barras("Dia", {"Conilon": CONILON, "Arábica": ARABICA},
                      **{"graph.x_axis.scale": "timeseries", "graph.show_values": False, "graph.y_axis.unpin_from_zero": True})}),
    ((12, 0, 12, 8), {
        "nome": "Gastos por categoria", "tipo": "row", "filtro": True,
        "sql": """SELECT categoria AS "Categoria", SUM(valor) AS "Gastos"
  FROM vw_lancamentos WHERE grupo IN ('custeio', 'investimento') AND {{periodo}}
 GROUP BY 1 ORDER BY 2 DESC LIMIT 15""",
        "ver": barras("Categoria", {"Gastos": GASTOS}, **{"graph.show_values": True})}),
    ((12, 12, 12, 8), {
        "nome": "Resultado por atividade", "sobre": "Geral é o que serve à fazenda toda. Retiradas não entram aqui.",
        "tipo": "bar", "filtro": True,
        "sql": """SELECT atividade AS "Atividade",
       COALESCE(SUM(valor) FILTER (WHERE grupo = 'receita'), 0) AS "Entrou",
       COALESCE(SUM(valor) FILTER (WHERE grupo IN ('custeio', 'investimento')), 0) AS "Gastos"
  FROM vw_lancamentos WHERE grupo <> 'retirada' AND {{periodo}}
 GROUP BY 1 ORDER BY 1""",
        "ver": barras("Atividade", {"Entrou": ENTROU, "Gastos": GASTOS},
                      **{"graph.x_axis.scale": "ordinal", "graph.show_values": True})}),
    ((20, 0, 12, 6), {
        "nome": "Retiradas por pessoa", "sobre": "Casa são os gastos da casa: mercado, farmácia etc.", "tipo": "row", "filtro": True,
        "sql": """SELECT beneficiario AS "Pessoa", SUM(valor) AS "Retiradas"
  FROM vw_lancamentos WHERE grupo = 'retirada' AND {{periodo}}
 GROUP BY 1 ORDER BY 2 DESC""",
        "ver": barras("Pessoa", {"Retiradas": RETIRADAS}, **{"graph.show_values": True})}),
    ((20, 12, 12, 6), {
        "nome": "Esperando confirmação", "sobre": "Alguém mandou para o bot e não tocou em Confirmar. Ainda não entrou nas contas.",
        "tipo": "table", "filtro": False,
        "sql": """SELECT criado_em::date AS "Data", pessoa AS "Quem mandou", valor AS "Valor", descricao AS "O que foi"
  FROM vw_aguardando_confirmacao ORDER BY criado_em DESC LIMIT 100""",
        "ver": colunas(Valor=REAL, Data={"date_style": "D/M/YYYY"})}),
    ((26, 0, 12, 9), {
        "nome": "Conta do meeiro", "sobre": "Cacau dividido e gastos divididos com o meeiro. Não muda com o filtro de período.", "tipo": "table", "filtro": False,
        "sql": f"""SELECT m.nome AS "Meeiro", i.item AS "Conta", i.quanto AS "Quanto"
  FROM vw_meeiro m CROSS JOIN LATERAL (VALUES
    (1, 'Cacau colhido', {QUILO.format('colheu')}), (2, 'Parte dele', {QUILO.format('parte_kg')}),
    (3, 'Já ficou com', {QUILO.format('levou')}), (4, 'Entregou', {QUILO.format('devolveu')}),
    (5, 'Acerto em cacau', CASE WHEN saldo_kg < 0 THEN 'Ele deve ' || {QUILO.format('-saldo_kg')}
                                WHEN saldo_kg > 0 THEN 'A fazenda deve ' || {QUILO.format('saldo_kg')} ELSE 'Acertado' END),
    (6, 'Parte dele nos gastos', {DINHEIRO.format('parte_rs')}), (7, 'Mão de obra dele', {DINHEIRO.format('trabalho')}),
    (8, 'Já recebeu', {DINHEIRO.format('recebeu')}), (9, 'Já pagou', {DINHEIRO.format('pagou')}),
    (10, 'Pago em cacau', {DINHEIRO.format('acertou_rs')}),
    (11, 'Acerto em dinheiro', CASE WHEN saldo_rs < 0 THEN 'Ele deve ' || {DINHEIRO.format('-saldo_rs')}
                                    WHEN saldo_rs > 0 THEN 'A fazenda deve ' || {DINHEIRO.format('saldo_rs')} ELSE 'Acertado' END)
  ) AS i (n, item, quanto) ORDER BY m.nome, i.n""",
        "ver": {}}),
    ((26, 12, 12, 9), {
        "nome": "Parcelas a vencer", "sobre": "Cada uma entra nas contas no dia dela. Não muda com o filtro de período.", "tipo": "table", "filtro": False,
        "sql": """SELECT data AS "Data", valor AS "Valor",
       COALESCE(descricao, categoria) || COALESCE(' (' || parcela || '/' || parcelas || ')', '') AS "O que foi", contraparte AS "Loja ou comprador"
  FROM vw_a_vencer ORDER BY data, id LIMIT 100""",
        "ver": colunas(Valor=REAL, Data={"date_style": "D/M/YYYY"})}),
    ((35, 0, 24, 10), {
        "nome": "Últimos lançamentos", "tipo": "table", "filtro": True,
        "sql": """SELECT data AS "Data", valor_com_sinal AS "Valor", categoria AS "Categoria",
       descricao || COALESCE(' (' || parcela || '/' || parcelas || ')', '') AS "O que foi",
       lancado_por AS "Quem mandou", beneficiario AS "Retirada de", contraparte AS "Loja ou comprador",
       atividade AS "Atividade", forma_pagamento AS "Pagamento"
  FROM vw_lancamentos WHERE {{periodo}} ORDER BY data DESC, id DESC LIMIT 500""",
        "ver": colunas(Valor=REAL, Data={"date_style": "D/M/YYYY"})}),
]


class ErroMetabase(Exception):
    pass


sessao = {}


def api(metodo, caminho, corpo=None):
    pedido = urllib.request.Request(URL + "/api" + caminho, method=metodo, headers={"Content-Type": "application/json", **sessao},
                                    data=None if corpo is None else json.dumps(corpo).encode())
    try:
        with urllib.request.urlopen(pedido, timeout=120) as r:
            texto = r.read()
    except urllib.error.HTTPError as e:
        raise ErroMetabase(f"{metodo} {caminho}: erro {e.code} - {e.read().decode(errors='replace')[:400]}") from None
    except urllib.error.URLError as e:
        raise ErroMetabase(f"O Metabase nao respondeu em {URL}: {e.reason}") from None
    try:
        return json.loads(texto) if texto else None
    except ValueError:
        return texto.decode(errors="replace")


def lista(r):
    return r["data"] if isinstance(r, dict) and "data" in r else r


def entrar():
    for _ in range(5):
        email = input("E-mail do Metabase: ").strip()
        senha = getpass.getpass("Senha do Metabase (nada aparece na tela): ")
        try:
            r = api("POST", "/session", {"username": email, "password": senha})
        except ErroMetabase as e:
            print("Nao entrou. Confira o e-mail e a senha." if "erro 4" in str(e) else str(e))
            continue
        if isinstance(r, dict) and r.get("id"):
            sessao["X-Metabase-Session"] = r["id"]
            return
        print("O Metabase pediu uma confirmacao que este programa nao sabe fazer. Mande print.")
    sys.exit(1)


def endereco():
    """Nome deste PC no Tailscale, para mostrar o link certo no fim."""
    try:
        r = subprocess.run(["tailscale", "status", "--json"], capture_output=True, timeout=15)
        return "http://" + json.loads(r.stdout)["Self"]["DNSName"].rstrip(".") + ":3000"
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        return URL


def consulta(banco, campo, c):
    nativa = {"query": c["sql"]}
    if c["filtro"]:
        nativa["template-tags"] = {"periodo": {
            "id": "7a1f3c52-0c1e-4e8a-9b57-1f0fa2e6d001", "name": "periodo", "display-name": "Período", "type": "dimension",
            "dimension": ["field", campo, None], "widget-type": "date/all-options"}}
    return {"database": banco, "type": "native", "native": nativa}


def conferir(cartao, c):
    """Roda o grafico de verdade, com o filtro em "este mes", e devolve quantas linhas vieram."""
    params = [{"id": FILTRO, "type": "date/all-options", "value": "thismonth",
               "target": ["dimension", ["template-tag", "periodo"]]}] if c["filtro"] else []
    r = api("POST", f"/card/{cartao}/query", {"parameters": params})
    if r.get("status") != "completed":
        raise ErroMetabase(f"O grafico \"{c['nome']}\" deu erro: {str(r.get('error'))[:300]}")
    return len(r["data"]["rows"])


def main():
    print("=== 1/4 Entrar no Metabase ===")
    entrar()
    banco = next((b for b in lista(api("GET", "/database")) if b.get("engine") == "postgres" and b["name"] == "Fazenda"), None) or \
        next((b for b in lista(api("GET", "/database")) if b.get("engine") == "postgres"), None)
    if not banco:
        sys.exit("Nao achei o banco da fazenda no Metabase. Mande print de Admin > Databases.")
    print(f"OK: entrou. Banco: {banco['name']}")

    print("\n=== 2/4 Atualizando a lista de tabelas ===")
    api("POST", f"/database/{banco['id']}/sync_schema")
    campo = None
    for _ in range(30):
        for t in api("GET", f"/database/{banco['id']}/metadata?include_hidden=true")["tables"]:
            if t["name"] == "vw_lancamentos":
                campo = next((f["id"] for f in t["fields"] if f["name"] == "data"), None)
        if campo:
            break
        time.sleep(3)
    if not campo:
        sys.exit("O Metabase ainda nao enxerga a tabela vw_lancamentos. Espere uns minutos e rode de novo.")
    print("OK")

    print("\n=== 3/4 Montando os graficos ===")
    pasta = next((p for p in lista(api("GET", "/collection")) if p.get("name") == PASTA and not p.get("archived")), None) or \
        api("POST", "/collection", {"name": PASTA})
    itens = lista(api("GET", f"/collection/{pasta['id']}/items"))
    ja = {(i["model"], i["name"]): i["id"] for i in itens}
    na_tela = []
    for n, ((linha, col, larg, alt), c) in enumerate(CARTOES, 1):
        corpo = {"name": c["nome"], "description": c.get("sobre"), "display": c["tipo"], "collection_id": pasta["id"],
                 "dataset_query": consulta(banco["id"], campo, c), "visualization_settings": c["ver"]}
        velho = ja.get(("card", c["nome"]))
        cartao = velho or api("POST", "/card", corpo)["id"]
        if velho:
            api("PUT", f"/card/{velho}", corpo)
        print(f"OK: {c['nome']} ({conferir(cartao, c)} linhas)")
        na_tela.append({"id": -n, "card_id": cartao, "row": linha, "col": col, "size_x": larg, "size_y": alt, "series": [],
                        "visualization_settings": {}, "parameter_mappings": [{
                            "parameter_id": FILTRO, "card_id": cartao,
                            "target": ["dimension", ["template-tag", "periodo"]]}] if c["filtro"] else []})
    painel = ja.get(("dashboard", PAINEL)) or api("POST", "/dashboard", {"name": PAINEL, "collection_id": pasta["id"]})["id"]
    api("PUT", f"/dashboard/{painel}", {
        "name": PAINEL, "width": "full", "dashcards": na_tela, "tabs": [],
        "parameters": [{"id": FILTRO, "name": "Período", "slug": "periodo", "type": "date/all-options",
                        "sectionId": "date", "default": "thismonth"}]})
    feito = api("GET", f"/dashboard/{painel}")
    if len(feito.get("dashcards", [])) != len(CARTOES):
        raise ErroMetabase("O painel nao ficou com todos os graficos.")
    print(f"OK: painel com {len(CARTOES)} partes e filtro de periodo")

    # graficos de versoes antigas do painel, que nao sao mais usados
    for nome in ("Entrou", "Gastos da fazenda", "Retiradas", "Saldo", "Preço do café"):
        if ("card", nome) in ja:
            api("PUT", f"/card/{ja['card', nome]}", {"archived": True})

    print("\n=== 4/4 Deixando o Metabase em portugues e com o painel na tela inicial ===")
    for chave, valor in (("site-locale", "pt_BR"), ("custom-homepage-dashboard", painel), ("custom-homepage", True)):
        try:
            api("PUT", f"/setting/{chave}", {"value": valor})
        except ErroMetabase as e:
            print(f"(nao mudei {chave}: {e})")
    modo = sys.argv[1] if len(sys.argv) > 1 else ""
    if modo == "wifi":
        api("PUT", "/setting/enable-public-sharing", {"value": True})
        uuid = api("POST", f"/dashboard/{painel}/public_link")["uuid"]
        with open(os.path.expanduser("~/fazenda/wifi/link"), "w") as f:
            f.write(uuid)
        print("OK: link para ver sem login criado")
    elif modo == "sem-wifi" and feito.get("public_uuid"):
        api("DELETE", f"/dashboard/{painel}/public_link")
        print("OK: link apagado. Quem tinha o endereco antigo nao abre mais.")
    try:
        api("DELETE", "/session")
    except ErroMetabase:
        pass
    print(f"\nPRONTO. Abra o painel com o Tailscale ligado:\n   {endereco()}/dashboard/{painel}")


if __name__ == "__main__":
    try:
        main()
    except ErroMetabase as e:
        print("\n### PAROU COM ERRO. Mande print desta tela.\n" + str(e))
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit("\nCancelado.")
