"""Desenha os graficos que o bot manda junto com a resposta. Devolve um PNG pronto para o WhatsApp."""
import io
import math
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

LARGURA, MARGEM, NITIDEZ = 1080, 56, 2   # desenha no dobro do tamanho e reduz, para as bordas ficarem lisas
FUNDO, TINTA, CINZA, GRADE, EIXO = "#ffffff", "#191919", "#666666", "#e7e7e7", "#b5b5b5"
AZUL, LARANJA, VERDE, OCRE, ROXO = "#257de0", "#e76624", "#00a888", "#d28e05", "#7a5fe0"
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


@lru_cache
def fonte(tamanho, forte=False):
    return ImageFont.truetype(str(Path(__file__).with_name(f"Inter-{'SemiBold' if forte else 'Regular'}.otf")), tamanho * NITIDEZ)


def curto(v):
    """12345 vira "12,3 mil". So para o desenho: o texto da resposta tem o valor inteiro."""
    v = float(v)
    for corte, nome in ((1e6, " mi"), (1e3, " mil")):
        if abs(v) >= corte * 0.9995:
            n = v / corte
            s = f"{n:.0f}" if abs(n) >= 99.95 else f"{n:.1f}"
            return s.removesuffix(".0").replace(".", ",") + nome
    return f"{v:.2f}".rstrip("0").rstrip(".").replace(".", ",") if v % 1 and abs(v) < 100 else f"{v:.0f}"


def marcas(menor, maior, quantas=5):
    """Valores redondos para as linhas de grade."""
    if maior <= menor:
        maior = menor + 1
    bruto = (maior - menor) / quantas
    base = 10 ** math.floor(math.log10(bruto))
    passo = next(m * base for m in (1, 2, 2.5, 5, 10) if m * base >= bruto * 0.999)
    ini, fim = math.floor(menor / passo + 1e-9), math.ceil(maior / passo - 1e-9)
    return [n * passo for n in range(ini, fim + 1)]


class Folha:
    def __init__(self, titulo, sub, altura):
        self.linhas = self.quebrar(titulo, fonte(44, True), LARGURA - 2 * MARGEM)[:2]
        self.topo = MARGEM + 56 * len(self.linhas) + (52 if sub else 10)
        self.altura = int(self.topo + altura + MARGEM)
        self.im = Image.new("RGB", (LARGURA * NITIDEZ, self.altura * NITIDEZ), FUNDO)
        self.d = ImageDraw.Draw(self.im)
        for i, parte in enumerate(self.linhas):
            self.texto(MARGEM, MARGEM + 56 * i + 22, parte, 44, forte=True)
        if sub:
            self.texto(MARGEM, MARGEM + 56 * len(self.linhas) + 16, self.caber(sub, fonte(30), LARGURA - 2 * MARGEM), 30, CINZA)

    @staticmethod
    def mede(texto, f):
        return f.getlength(texto) / NITIDEZ

    def quebrar(self, texto, f, largura):
        linhas = [""]
        for palavra in str(texto).split():
            tenta = (linhas[-1] + " " + palavra).strip()
            if linhas[-1] and self.mede(tenta, f) > largura:
                linhas.append(palavra)
            else:
                linhas[-1] = tenta
        return [self.caber(li, f, largura) for li in linhas]

    def caber(self, texto, f, largura):
        if self.mede(texto, f) <= largura:
            return texto
        while texto and self.mede(texto + "…", f) > largura:
            texto = texto[:-1]
        return texto.rstrip() + "…"

    def texto(self, x, y, texto, tamanho, cor=TINTA, forte=False, ancora="lm"):
        self.d.text((x * NITIDEZ, y * NITIDEZ), str(texto), font=fonte(tamanho, forte), fill=cor, anchor=ancora)

    def caixa(self, x0, y0, x1, y1, cor, raio=0, cantos=None):
        if x1 - x0 < 0.5 or y1 - y0 < 0.5:
            return
        raio = min(raio, (x1 - x0) / 2, (y1 - y0) / 2)
        self.d.rounded_rectangle([round(v * NITIDEZ) for v in (x0, y0, x1, y1)], round(raio * NITIDEZ), fill=cor, corners=cantos)

    def risco(self, x0, y0, x1, y1, cor, grossura=1.5):
        self.d.line([v * NITIDEZ for v in (x0, y0, x1, y1)], fill=cor, width=round(grossura * NITIDEZ))

    def legenda(self, y, series):
        x = MARGEM
        for nome, cor in series:
            self.caixa(x, y - 11, x + 22, y + 11, cor, 5)
            self.texto(x + 34, y, nome, 28, CINZA)
            x += 34 + self.mede(nome, fonte(28)) + 36

    def grade(self, y, valores, x0, forma):
        for v in valores:
            self.risco(x0, y(v), LARGURA - MARGEM, y(v), EIXO if v == 0 else GRADE)
            self.texto(x0 - 14, y(v), forma(v), 26, CINZA, ancora="rm")

    def png(self):
        b = io.BytesIO()
        self.im.resize((LARGURA, self.altura), Image.LANCZOS).save(b, "PNG")
        return b.getvalue()


def barras(titulo, sub, linhas, cor=AZUL):
    """Uma barra deitada por linha: [(nome, valor, texto do valor)]. O nome fica em cima, para caber no celular."""
    passo = 104
    f = Folha(titulo, sub, passo * len(linhas) - 14)
    maior, cheia = max(float(v) for _, v, _ in linhas) or 1, LARGURA - 2 * MARGEM
    for i, (nome, valor, escrito) in enumerate(linhas):
        y = f.topo + 12 + i * passo
        f.texto(LARGURA - MARGEM, y + 18, escrito, 32, forte=True, ancora="rm")
        f.texto(MARGEM, y + 18, f.caber(str(nome), fonte(32), cheia - f.mede(escrito, fonte(32, True)) - 30), 32)
        f.caixa(MARGEM, y + 44, MARGEM + cheia, y + 72, "#f1f2f4", 6)
        f.caixa(MARGEM, y + 44, MARGEM + max(cheia * float(valor) / maior, 6 if valor else 0), y + 72, cor, 6)
    return f.png()


def rotulos_dos_meses(f, y, meses, centro, vao):
    pula = 1 if vao >= 58 else 2 if vao >= 30 else 3
    ano = None
    for i, m in enumerate(meses):
        if (len(meses) - 1 - i) % pula:
            continue
        f.texto(centro(i), y, MESES[m.month - 1], 28, CINZA, ancora="mm")
        if m.year != ano:
            f.texto(centro(i), y + 34, m.year, 24, CINZA, ancora="mm")
            ano = m.year


def colunas(titulo, sub, grupos, series, forma=curto):
    """Colunas em pe: grupos = [(mes ou nome, [valor de cada serie])], series = [(nome, cor)]."""
    leg = 56 if len(series) > 1 else 0
    alto = 600
    f = Folha(titulo, sub, leg + alto + 92)
    if leg:
        f.legenda(f.topo + 14, series)
    todos = [float(v or 0) for _, vs in grupos for v in vs]
    ms = marcas(min(0, *todos), max(0, *todos))
    x0 = MARGEM + max(f.mede(forma(v), fonte(26)) for v in ms) + 18
    y0, y1 = f.topo + leg + 40, f.topo + leg + alto

    def y(v):
        return y1 - (v - ms[0]) / (ms[-1] - ms[0]) * (y1 - y0)
    f.grade(y, ms, x0, forma)
    vao = (LARGURA - MARGEM - x0) / len(grupos)
    larga = min(96, (vao * 0.74 - 4 * (len(series) - 1)) / len(series))
    todos_rotulos = len(grupos) * len(series) <= 8
    maior = max(todos)
    for i, (_, vs) in enumerate(grupos):
        x = x0 + vao * i + (vao - larga * len(series) - 4 * (len(series) - 1)) / 2
        for (_, cor), v in zip(series, vs, strict=True):
            v = float(v or 0)
            topo, pe = sorted((y(v), y(0)))
            f.caixa(x, topo, x + larga, pe, cor, 7, (v > 0, v > 0, v < 0, v < 0))
            if v and (todos_rotulos or len(series) == 1 and v == maior):
                f.texto(x + larga / 2, topo - 20 if v > 0 else pe + 20, forma(v), 26, forte=True, ancora="mm")
            x += larga + 4

    def centro(i):
        return x0 + vao * (i + 0.5)
    if hasattr(grupos[0][0], "month"):
        rotulos_dos_meses(f, y1 + 32, [g for g, _ in grupos], centro, vao)
    else:
        for i, (nome, _) in enumerate(grupos):
            f.texto(centro(i), y1 + 32, f.caber(str(nome), fonte(28), vao - 8), 28, CINZA, ancora="mm")
    return f.png()


def linha(titulo, sub, dias, series, forma=curto):
    """Linhas no tempo: series = [(nome, cor, [valor ou None])]. A escala nao comeca do zero: serve para preco."""
    leg = 56 if len(series) > 1 else 0
    alto = 600
    f = Folha(titulo, sub, leg + alto + 64)
    if leg:
        f.legenda(f.topo + 14, [(n, c) for n, c, _ in series])
    todos = [float(v) for _, _, vs in series for v in vs if v is not None]
    folga = (max(todos) - min(todos)) * 0.08 or abs(max(todos)) * 0.05 or 1
    ms = marcas(max(min(todos) - folga, 0) if min(todos) >= 0 else min(todos) - folga, max(todos) + folga)
    x0 = MARGEM + max(f.mede(forma(v), fonte(26)) for v in ms) + 18
    y0, y1 = f.topo + leg + 24, f.topo + leg + alto
    pontas = [next(v for v in reversed(vs) if v is not None) for _, _, vs in series]
    x1 = LARGURA - MARGEM - max(f.mede(forma(v), fonte(28, True)) for v in pontas) - 22
    ordem = [d.toordinal() for d in dias]
    vao = max(ordem[-1] - ordem[0], 1)

    def x(i):
        return x0 + 10 + (x1 - x0 - 10) * (ordem[i] - ordem[0]) / vao

    def y(v):
        return y1 - (float(v) - ms[0]) / (ms[-1] - ms[0]) * (y1 - y0)
    f.grade(y, ms, x0, forma)
    usados = []
    for (_, cor, vs), ultimo in zip(series, pontas, strict=True):
        pts = [(x(i) * NITIDEZ, y(v) * NITIDEZ) for i, v in enumerate(vs) if v is not None]
        if len(pts) > 1:
            f.d.line(pts, fill=cor, width=5 * NITIDEZ, joint="curve")
        px, py = pts[-1][0] / NITIDEZ, pts[-1][1] / NITIDEZ
        f.d.ellipse([v * NITIDEZ for v in (px - 9, py - 9, px + 9, py + 9)], fill=cor, outline=FUNDO, width=3 * NITIDEZ)
        ty = py
        while any(abs(ty - u) < 32 for u in usados):
            ty += 8
        usados.append(ty)
        f.texto(px + 20, ty, forma(ultimo), 28, forte=True)
    quantos = min(5, len(dias))
    postos = sorted({round(k * (len(dias) - 1) / max(quantos - 1, 1)) for k in range(quantos)})
    for k in postos:
        f.texto(x(k), y1 + 34, f"{dias[k]:%d/%m}" if vao <= 330 else f"{MESES[dias[k].month - 1]}/{dias[k]:%y}", 26, CINZA,
                ancora="lm" if k == 0 else "mm")
    return f.png()
