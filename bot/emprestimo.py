"""Conta dos emprestimos: quanto se deve em qualquer dia, com juros compostos.

Aqui so tem conta e leitura do banco. Quem conversa com a pessoa e o app.py. O emprestimo fica fora das contas da fazenda:
o dinheiro que entra nao e faturamento, e o que se paga nao e gasto. A divida aparece separada.

O tempo e contado em meses cheios mais a fracao do mes que sobra. Taxa ao ano vira a mensal que da o mesmo no fim do ano.
"""
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

CENTAVO = Decimal("0.01")
PRAZOS = (6, 12, 18, 24)   # meses mostrados quando a pessoa nao diz para quando quer a conta
# IOF de pessoa fisica pela regra de 2026 (Decreto 6.306/2007): 0,38% fixo, mais 0,0082% ao dia por ate 365 dias.
# No credito rural a parte por dia e zero. So serve de estimativa: o que vale e o contrato.
IOF_FIXO, IOF_DIA = Decimal("0.0038"), Decimal("0.000082")


def centavos(v):
    return Decimal(v).quantize(CENTAVO, ROUND_HALF_UP)


def mais_meses(d, n):
    m = d.month - 1 + n
    ini = date(d.year + m // 12, m % 12 + 1, 1)
    ultimo = (ini + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    return ini.replace(day=min(d.day, ultimo.day))


def meses_entre(a, b):
    """De 10/01 a 25/02 e 1 mes e 15 dos 28 dias que vao de 10/02 a 10/03. Antes do comeco, zero."""
    if b <= a:
        return Decimal(0)
    n = (b.year - a.year) * 12 + b.month - a.month
    if mais_meses(a, n) > b:
        n -= 1
    ini, fim = mais_meses(a, n), mais_meses(a, n + 1)
    return n + Decimal((b - ini).days) / (fim - ini).days


def fator(taxa, periodo, meses):
    """Por quanto a divida se multiplica em tantos meses."""
    return (1 + Decimal(taxa) / 100) ** (Decimal(meses) if periodo == "mes" else Decimal(meses) / 12)


def equivalente(taxa, periodo):
    """A mesma taxa no outro periodo: 1% ao mes e 12,68% ao ano; 12% ao ano e 0,95% ao mes."""
    return (fator(taxa, periodo, 12 if periodo == "mes" else 1) - 1) * 100


def comeco(valor, custos, como):
    """(com quanto a divida comeca, quanto caiu na conta)."""
    return valor + (custos if como == "somado" else 0), valor - (custos if como == "descontado" else 0)


def deve_em(e, dia):
    """Quanto falta pagar naquele dia, contando os pagamentos feitos ate ele."""
    saldo, antes = Decimal(e["inicio"]), Decimal(0)
    for p in e["pagamentos"]:
        if p["data"] > dia:
            break
        agora = meses_entre(e["data"], p["data"])
        saldo = saldo * fator(e["taxa"], e["periodo"], agora - antes) - p["valor"]
        antes = agora
        if p["quitou"] or saldo < CENTAVO:
            return Decimal(0)
    return centavos(saldo * fator(e["taxa"], e["periodo"], meses_entre(e["data"], dia) - antes))


def carregar(con, hoje):
    """Todos os emprestimos, do mais antigo para o mais novo, ja com o que se deve hoje."""
    pagos = {}
    for p in con.execute("""SELECT emprestimo_id, data, valor, quitou FROM emprestimo_pagamentos
                             WHERE status='confirmado' ORDER BY data, id"""):
        pagos.setdefault(p["emprestimo_id"], []).append(p)
    todos = con.execute("""SELECT id, nome, data, valor, taxa, periodo, iof, seguro, custos AS como, vencimento
                             FROM emprestimos WHERE status='confirmado' ORDER BY data, id""").fetchall()
    for e in todos:
        e["pagamentos"], e["custos"] = pagos.get(e["id"], []), e["iof"] + e["seguro"]
        e["inicio"], e["caiu"] = comeco(e["valor"], e["custos"], e["como"])
        e["pago"] = sum((p["valor"] for p in e["pagamentos"]), Decimal(0))
        e["deve"] = deve_em(e, max(hoje, e["data"]))
        e["quitado"] = e["pagamentos"][-1]["data"] if e["pagamentos"] and not e["deve"] else None
    nomes = [e["nome"].casefold() for e in todos if not e["quitado"]]
    for e in todos:  # dois do mesmo banco: a data diz qual e qual
        e["rotulo"] = e["nome"] + (f" de {e['data']:%d/%m/%y}" if e["quitado"] or nomes.count(e["nome"].casefold()) > 1 else "")
    return todos


def abertos(con, hoje):
    return [e for e in carregar(con, hoje) if not e["quitado"]]


def dia_do_prazo(hoje, meses=0, dias=0):
    return mais_meses(hoje, int(meses)) + timedelta(days=int(dias))


def texto_prazo(meses, dias=0):
    """15 vira "1 ano e 3 meses"."""
    a, m = divmod(int(meses), 12)
    partes = ([f"{a} ano{'s' if a > 1 else ''}"] if a else []) + ([f"{m} {'meses' if m > 1 else 'mês'}"] if m else []) \
        + ([f"{int(dias)} dia{'s' if int(dias) > 1 else ''}"] if dias else [])
    return " e ".join([", ".join(partes[:-1]), partes[-1]]) if len(partes) > 1 else "".join(partes) or "hoje"


def iof_estimado(valor, dias):
    """(no credito rural, no emprestimo comum)."""
    return centavos(valor * IOF_FIXO), centavos(valor * (IOF_FIXO + IOF_DIA * min(int(dias), 365)))


def para_painel(con, hoje):
    """O quadro do painel: cada emprestimo, com quanto vai dever mais para a frente se nao pagar nada ate la."""
    def f(v):
        return float(v)
    saida = []
    for e in carregar(con, hoje):
        r = {"n": e["rotulo"], "d": e["data"].isoformat(), "v": f(e["valor"]), "tx": f(e["taxa"]), "p": e["periodo"],
             "caiu": f(e["caiu"]), "ini": f(e["inicio"]), "custos": f(e["custos"]), "pago": f(e["pago"]), "deve": f(e["deve"])}
        if e["quitado"]:
            r["quitado"] = e["quitado"].isoformat()
        else:
            r["prev"] = [[texto_prazo(m), mais_meses(hoje, m).isoformat(), f(deve_em(e, mais_meses(hoje, m)))] for m in PRAZOS]
            if e["vencimento"]:
                r["venc"] = [e["vencimento"].isoformat(), f(deve_em(e, max(e["vencimento"], hoje)))]
        saida.append(r)
    return saida
