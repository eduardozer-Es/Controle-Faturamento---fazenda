-- =====================================================================
--  Controle financeiro da fazenda de café (PostgreSQL 15+)
--  Execute uma vez:  psql -U postgres -d fazenda -f schema_fazenda.sql
-- =====================================================================

BEGIN;

-- ---------------------------------------------------------------------
-- 1. Propriedade (uma linha só: usada no custo por hectare)
-- ---------------------------------------------------------------------
CREATE TABLE propriedade (
    id              smallint PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    nome            text          NOT NULL,
    hectares_cafe   numeric(8,2)  NOT NULL CHECK (hectares_cafe > 0)
);

-- ---------------------------------------------------------------------
-- 2. Pessoas (quem pode mandar mensagem pro bot e quem faz retiradas)
-- ---------------------------------------------------------------------
CREATE TABLE pessoas (
    id          serial PRIMARY KEY,
    nome        text NOT NULL,
    whatsapp    text UNIQUE,              -- formato 5527999999999
    papel       text,                     -- familiar, funcionário...
    ativo       boolean NOT NULL DEFAULT true,
    criado_em   timestamptz NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------
-- 3. Safras (ano agrícola do café)
-- ---------------------------------------------------------------------
CREATE TABLE safras (
    id              serial PRIMARY KEY,
    nome            text UNIQUE NOT NULL,          -- ex.: '2026/27'
    inicio          date NOT NULL,
    fim             date NOT NULL,
    producao_sacas  numeric(10,2),                 -- sacas colhidas (preencher no fim da colheita)
    CHECK (fim > inicio)
);

-- ---------------------------------------------------------------------
-- 4. Categorias
--    grupo: receita | custeio | investimento | retirada
-- ---------------------------------------------------------------------
CREATE TABLE categorias (
    id      serial PRIMARY KEY,
    nome    text UNIQUE NOT NULL,
    grupo   text NOT NULL CHECK (grupo IN ('receita','custeio','investimento','retirada')),
    ativo   boolean NOT NULL DEFAULT true
);

-- ---------------------------------------------------------------------
-- 5. Lançamentos (tudo que entra e sai)
-- ---------------------------------------------------------------------
CREATE TABLE lancamentos (
    id                  bigserial PRIMARY KEY,
    data                date          NOT NULL,
    valor               numeric(12,2) NOT NULL CHECK (valor > 0),   -- sempre positivo; o sentido vem da categoria
    categoria_id        int  NOT NULL REFERENCES categorias(id),
    safra_id            int           REFERENCES safras(id),        -- preenchido automaticamente pela data
    lancado_por_id      int  NOT NULL REFERENCES pessoas(id),       -- quem mandou no WhatsApp
    beneficiario_id     int           REFERENCES pessoas(id),       -- obrigatório em retiradas
    contraparte         text,                                       -- fornecedor, comprador, funcionário
    forma_pagamento     text CHECK (forma_pagamento IN
                          ('pix','dinheiro','boleto','cartao','transferencia','cheque','outro')),
    descricao           text,
    status              text NOT NULL DEFAULT 'pendente'
                          CHECK (status IN ('pendente','confirmado','cancelado')),
    -- dados do WhatsApp / IA
    whatsapp_msg_id     text UNIQUE,                                -- evita gravar a mesma mensagem 2x
    comprovante_path    text,                                       -- caminho da foto no disco
    comprovante_hash    text,                                       -- sha256 da imagem
    dados_ia            jsonb,                                      -- JSON bruto que a IA devolveu
    criado_em           timestamptz NOT NULL DEFAULT now(),
    confirmado_em       timestamptz
);

-- mesmo comprovante não pode entrar duas vezes (exceto se o anterior foi cancelado)
CREATE UNIQUE INDEX ux_lanc_comprovante
    ON lancamentos (comprovante_hash)
    WHERE comprovante_hash IS NOT NULL AND status <> 'cancelado';

CREATE INDEX ix_lanc_data      ON lancamentos (data);
CREATE INDEX ix_lanc_safra     ON lancamentos (safra_id);
CREATE INDEX ix_lanc_categoria ON lancamentos (categoria_id);
CREATE INDEX ix_lanc_status    ON lancamentos (status);

-- ---------------------------------------------------------------------
-- 6. Vendas de café (detalhe dos lançamentos de venda)
-- ---------------------------------------------------------------------
CREATE TABLE vendas_cafe (
    id              bigserial PRIMARY KEY,
    lancamento_id   bigint UNIQUE NOT NULL REFERENCES lancamentos(id) ON DELETE CASCADE,
    sacas           numeric(10,2) NOT NULL CHECK (sacas > 0),
    preco_saca      numeric(10,2) NOT NULL CHECK (preco_saca > 0),
    tipo_cafe       text,                -- arábica, conilon, bebida, peneira...
    comprador       text
);

-- ---------------------------------------------------------------------
-- 7. Regras automáticas (triggers)
-- ---------------------------------------------------------------------

-- 7a. Preenche a safra pela data e valida retirada com beneficiário
CREATE OR REPLACE FUNCTION fn_lancamento_regras() RETURNS trigger AS $$
DECLARE
    v_grupo text;
BEGIN
    IF NEW.safra_id IS NULL THEN
        SELECT id INTO NEW.safra_id
          FROM safras
         WHERE NEW.data BETWEEN inicio AND fim
         LIMIT 1;
    END IF;

    SELECT grupo INTO v_grupo FROM categorias WHERE id = NEW.categoria_id;
    IF v_grupo = 'retirada' AND NEW.beneficiario_id IS NULL THEN
        RAISE EXCEPTION 'Retirada precisa informar o beneficiário (quem retirou).';
    END IF;

    IF NEW.status = 'confirmado' AND NEW.confirmado_em IS NULL THEN
        NEW.confirmado_em := now();
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER tg_lancamento_regras
    BEFORE INSERT OR UPDATE ON lancamentos
    FOR EACH ROW EXECUTE FUNCTION fn_lancamento_regras();

-- ---------------------------------------------------------------------
-- 8. Views para o BI (só contam lançamentos confirmados)
-- ---------------------------------------------------------------------

-- 8a. Base: tudo confirmado, já com nomes
CREATE VIEW vw_lancamentos AS
SELECT l.id,
       l.data,
       date_trunc('month', l.data)::date AS mes,
       s.nome            AS safra,
       c.grupo,
       c.nome            AS categoria,
       CASE WHEN c.grupo = 'receita' THEN l.valor ELSE -l.valor END AS valor_com_sinal,
       l.valor,
       p.nome            AS lancado_por,
       b.nome            AS beneficiario,
       l.contraparte,
       l.forma_pagamento,
       l.descricao,
       l.comprovante_path
  FROM lancamentos l
  JOIN categorias c  ON c.id = l.categoria_id
  JOIN pessoas    p  ON p.id = l.lancado_por_id
  LEFT JOIN pessoas b ON b.id = l.beneficiario_id
  LEFT JOIN safras  s ON s.id = l.safra_id
 WHERE l.status = 'confirmado';

-- 8b. Resumo mensal
CREATE VIEW vw_resumo_mensal AS
SELECT mes,
       SUM(valor) FILTER (WHERE grupo = 'receita')      AS entradas,
       SUM(valor) FILTER (WHERE grupo = 'custeio')      AS custeio,
       SUM(valor) FILTER (WHERE grupo = 'investimento') AS investimento,
       SUM(valor) FILTER (WHERE grupo = 'retirada')     AS retiradas,
       SUM(valor_com_sinal)                             AS saldo_mes,
       SUM(SUM(valor_com_sinal)) OVER (ORDER BY mes)    AS saldo_acumulado
  FROM vw_lancamentos
 GROUP BY mes
 ORDER BY mes;

-- 8c. Gastos por categoria em cada safra
CREATE VIEW vw_gastos_categoria AS
SELECT safra, grupo, categoria, SUM(valor) AS total, COUNT(*) AS qtd_lancamentos
  FROM vw_lancamentos
 WHERE grupo <> 'receita'
 GROUP BY safra, grupo, categoria
 ORDER BY safra, total DESC;

-- 8d. Retiradas por pessoa
CREATE VIEW vw_retiradas_pessoa AS
SELECT safra, beneficiario AS pessoa, SUM(valor) AS total_retirado
  FROM vw_lancamentos
 WHERE grupo = 'retirada'
 GROUP BY safra, beneficiario
 ORDER BY safra, total_retirado DESC;

-- 8e. Resultado da safra: custo por saca, por hectare e margem
CREATE VIEW vw_resultado_safra AS
WITH tot AS (
    SELECT l.safra_id,
           SUM(l.valor) FILTER (WHERE c.grupo = 'receita')      AS receita,
           SUM(l.valor) FILTER (WHERE c.grupo = 'custeio')      AS custeio,
           SUM(l.valor) FILTER (WHERE c.grupo = 'investimento') AS investimento,
           SUM(l.valor) FILTER (WHERE c.grupo = 'retirada')     AS retiradas
      FROM lancamentos l
      JOIN categorias c ON c.id = l.categoria_id
     WHERE l.status = 'confirmado'
     GROUP BY l.safra_id
), vendas AS (
    SELECT l.safra_id,
           SUM(v.sacas)                              AS sacas_vendidas,
           SUM(v.sacas * v.preco_saca) / NULLIF(SUM(v.sacas),0) AS preco_medio_saca
      FROM vendas_cafe v
      JOIN lancamentos l ON l.id = v.lancamento_id
     WHERE l.status = 'confirmado'
     GROUP BY l.safra_id
)
SELECT s.nome                                         AS safra,
       COALESCE(t.receita,0)                          AS receita,
       COALESCE(t.custeio,0)                          AS custeio,
       COALESCE(t.investimento,0)                     AS investimento,
       COALESCE(t.retiradas,0)                        AS retiradas,
       COALESCE(t.receita,0) - COALESCE(t.custeio,0)  AS margem_operacional,
       s.producao_sacas,
       v.sacas_vendidas,
       ROUND(v.preco_medio_saca, 2)                   AS preco_medio_saca,
       ROUND(t.custeio / NULLIF(s.producao_sacas,0), 2)  AS custo_por_saca,
       ROUND(t.custeio / NULLIF(p.hectares_cafe,0), 2)   AS custo_por_hectare
  FROM safras s
  LEFT JOIN tot    t ON t.safra_id = s.id
  LEFT JOIN vendas v ON v.safra_id = s.id
  CROSS JOIN propriedade p
 ORDER BY s.inicio;

-- 8f. Pendentes (pra cobrar confirmação)
CREATE VIEW vw_pendentes AS
SELECT l.id, l.data, l.valor, c.nome AS categoria, p.nome AS lancado_por, l.criado_em
  FROM lancamentos l
  JOIN categorias c ON c.id = l.categoria_id
  JOIN pessoas    p ON p.id = l.lancado_por_id
 WHERE l.status = 'pendente'
 ORDER BY l.criado_em;

-- =====================================================================
-- 9. CONFERÊNCIA: o período está completo e correto?
-- =====================================================================

-- 9a. Contas (banco e dinheiro em caixa) e em qual conta saiu cada lançamento
CREATE TABLE contas (
    id              serial PRIMARY KEY,
    nome            text UNIQUE NOT NULL,          -- 'Sicoob', 'Caixa (dinheiro)'...
    tipo            text NOT NULL CHECK (tipo IN ('banco','dinheiro')),
    saldo_inicial   numeric(12,2) NOT NULL DEFAULT 0,
    data_inicio     date NOT NULL                  -- dia em que o sistema começou a valer pra essa conta
);

ALTER TABLE lancamentos ADD COLUMN conta_id int REFERENCES contas(id);
ALTER TABLE categorias  ADD COLUMN recorrente boolean NOT NULL DEFAULT false;  -- esperado todo mês

-- 9b. Extrato do banco (importado do arquivo OFX/CSV que o banco gera)
CREATE TABLE extrato_bancario (
    id              bigserial PRIMARY KEY,
    conta_id        int NOT NULL REFERENCES contas(id),
    data            date NOT NULL,
    valor           numeric(12,2) NOT NULL,        -- positivo = entrou, negativo = saiu
    descricao       text,
    id_transacao    text,                          -- FITID do OFX (evita importar 2x)
    lancamento_id   bigint UNIQUE REFERENCES lancamentos(id),   -- preenchido na conciliação
    importado_em    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (conta_id, id_transacao)
);

-- 9c. Fechamento: saldo real que vocês conferiram no fim do mês
CREATE TABLE fechamentos (
    conta_id        int  NOT NULL REFERENCES contas(id),
    mes             date NOT NULL,                 -- primeiro dia do mês
    saldo_informado numeric(12,2) NOT NULL,        -- saldo do banco ou dinheiro contado
    conferido_por   int REFERENCES pessoas(id),
    PRIMARY KEY (conta_id, mes)
);

-- 9d. Conciliação automática: liga cada linha do extrato a um lançamento
--      com o mesmo valor e data próxima. Rodar depois de cada importação:
--      SELECT fn_conciliar();
CREATE OR REPLACE FUNCTION fn_conciliar(p_dias int DEFAULT 3) RETURNS int AS $$
DECLARE
    e   record;
    v_l bigint;
    n   int := 0;
BEGIN
    FOR e IN SELECT * FROM extrato_bancario WHERE lancamento_id IS NULL ORDER BY data LOOP
        SELECT l.id INTO v_l
          FROM lancamentos l
          JOIN categorias c ON c.id = l.categoria_id
         WHERE l.status = 'confirmado'
           AND l.valor = abs(e.valor)
           AND (c.grupo = 'receita') = (e.valor > 0)
           AND (l.conta_id = e.conta_id OR l.conta_id IS NULL)
           AND abs(l.data - e.data) <= p_dias
           AND NOT EXISTS (SELECT 1 FROM extrato_bancario x WHERE x.lancamento_id = l.id)
         ORDER BY abs(l.data - e.data), l.id
         LIMIT 1;

        IF v_l IS NOT NULL THEN
            UPDATE extrato_bancario SET lancamento_id = v_l WHERE id = e.id;
            UPDATE lancamentos SET conta_id = e.conta_id WHERE id = v_l AND conta_id IS NULL;
            n := n + 1;
        END IF;
    END LOOP;
    RETURN n;
END;
$$ LANGUAGE plpgsql;

-- 9e. FALTANDO: saiu/entrou no banco mas ninguém mandou no WhatsApp
CREATE VIEW vw_extrato_sem_lancamento AS
SELECT e.id, ct.nome AS conta, e.data, e.valor, e.descricao
  FROM extrato_bancario e
  JOIN contas ct ON ct.id = e.conta_id
 WHERE e.lancamento_id IS NULL
 ORDER BY e.data;

-- 9f. SOBRANDO / ERRADO: lançamento bancário que não aparece no extrato
--      (valor digitado errado, duplicado, ou pago por outra conta)
CREATE VIEW vw_lancamento_sem_extrato AS
SELECT l.id, l.data, l.valor, c.nome AS categoria, l.forma_pagamento, l.contraparte
  FROM lancamentos l
  JOIN categorias c ON c.id = l.categoria_id
 WHERE l.status = 'confirmado'
   AND l.forma_pagamento IN ('pix','boleto','transferencia','cartao')
   AND l.data <= (SELECT max(data) FROM extrato_bancario)
   AND NOT EXISTS (SELECT 1 FROM extrato_bancario e WHERE e.lancamento_id = l.id)
 ORDER BY l.data;

-- 9g. DUPLICADOS PROVÁVEIS: mesmo valor, datas até 2 dias, mesma categoria ou fornecedor
CREATE VIEW vw_possiveis_duplicados AS
SELECT a.id AS lancamento_a, b.id AS lancamento_b,
       a.data AS data_a, b.data AS data_b, a.valor,
       ca.nome AS categoria, a.contraparte
  FROM lancamentos a
  JOIN lancamentos b ON b.id > a.id
                    AND b.valor = a.valor
                    AND abs(b.data - a.data) <= 2
                    AND (b.categoria_id = a.categoria_id
                         OR lower(b.contraparte) = lower(a.contraparte))
  JOIN categorias ca ON ca.id = a.categoria_id
 WHERE a.status <> 'cancelado' AND b.status <> 'cancelado';

-- 9h. RECORRENTES FALTANDO: conta de luz, salário etc. que não apareceu no mês
CREATE VIEW vw_recorrentes_faltando AS
WITH meses AS (
    SELECT generate_series(
             date_trunc('month', (SELECT min(data) FROM lancamentos)),
             date_trunc('month', current_date) - interval '1 month',
             interval '1 month')::date AS mes
)
SELECT m.mes, c.nome AS categoria
  FROM meses m
  CROSS JOIN categorias c
 WHERE c.recorrente AND c.ativo
   AND NOT EXISTS (
        SELECT 1 FROM lancamentos l
         WHERE l.categoria_id = c.id
           AND l.status = 'confirmado'
           AND date_trunc('month', l.data) = m.mes)
 ORDER BY m.mes, c.nome;

-- 9i. FECHAMENTO: saldo calculado pelo sistema x saldo real conferido
--      diferença ≠ 0  →  o mês tem lançamento faltando ou errado
CREATE VIEW vw_fechamento AS
SELECT ct.nome AS conta,
       f.mes,
       f.saldo_informado,
       ct.saldo_inicial + COALESCE((
           SELECT SUM(CASE WHEN c.grupo = 'receita' THEN l.valor ELSE -l.valor END)
             FROM lancamentos l
             JOIN categorias c ON c.id = l.categoria_id
            WHERE l.conta_id = ct.id
              AND l.status = 'confirmado'
              AND l.data >= ct.data_inicio
              AND l.data <  f.mes + interval '1 month'), 0) AS saldo_calculado
  FROM fechamentos f
  JOIN contas ct ON ct.id = f.conta_id;

CREATE VIEW vw_fechamento_diferenca AS
SELECT *, saldo_informado - saldo_calculado AS diferenca,
       CASE WHEN saldo_informado = saldo_calculado THEN 'OK' ELSE 'CONFERIR' END AS situacao
  FROM vw_fechamento
 ORDER BY mes, conta;

-- 9j. Painel de saúde do mês (um cartão por indicador no BI)
CREATE VIEW vw_saude_mensal AS
WITH meses AS (
    SELECT DISTINCT date_trunc('month', data)::date AS mes FROM lancamentos
    UNION
    SELECT DISTINCT date_trunc('month', data)::date FROM extrato_bancario
)
SELECT m.mes,
       (SELECT count(*) FROM lancamentos l
         WHERE date_trunc('month', l.data) = m.mes AND l.status = 'confirmado') AS lancamentos,
       (SELECT count(DISTINCT l.data) FROM lancamentos l
         WHERE date_trunc('month', l.data) = m.mes AND l.status = 'confirmado') AS dias_com_lancamento,
       (SELECT count(*) FROM lancamentos l
         WHERE date_trunc('month', l.data) = m.mes AND l.status = 'pendente')   AS pendentes,
       (SELECT count(*) FROM vw_extrato_sem_lancamento x
         WHERE date_trunc('month', x.data) = m.mes)                            AS extrato_sem_lancamento,
       (SELECT count(*) FROM vw_lancamento_sem_extrato x
         WHERE date_trunc('month', x.data) = m.mes)                            AS lancamento_sem_extrato,
       (SELECT count(*) FROM vw_possiveis_duplicados d
         WHERE date_trunc('month', d.data_a) = m.mes)                          AS possiveis_duplicados,
       (SELECT count(*) FROM vw_recorrentes_faltando r WHERE r.mes = m.mes)    AS recorrentes_faltando,
       (SELECT COALESCE(sum(abs(diferenca)),0) FROM vw_fechamento_diferenca f
         WHERE f.mes = m.mes)                                                  AS diferenca_fechamento
  FROM meses m
 ORDER BY m.mes;

-- ---------------------------------------------------------------------
-- 10. Dados iniciais (ajuste nomes, números e datas)
-- ---------------------------------------------------------------------
INSERT INTO propriedade (nome, hectares_cafe) VALUES ('Fazenda', 10);

INSERT INTO categorias (nome, grupo) VALUES
  -- receitas
  ('Venda de café',              'receita'),
  ('Outros recebimentos',        'receita'),
  -- custeio
  ('Adubo / fertilizante',       'custeio'),
  ('Defensivos',                 'custeio'),
  ('Mão de obra - diárias',      'custeio'),
  ('Mão de obra - colheita',     'custeio'),
  ('Salários e encargos',        'custeio'),
  ('Combustível',                'custeio'),
  ('Manutenção de máquinas',     'custeio'),
  ('Energia elétrica',           'custeio'),
  ('Frete',                      'custeio'),
  ('Beneficiamento / sacaria',   'custeio'),
  ('Impostos / Funrural',        'custeio'),
  ('Outros custos',              'custeio'),
  -- investimento
  ('Máquinas e equipamentos',    'investimento'),
  ('Mudas / plantio',            'investimento'),
  ('Benfeitorias',               'investimento'),
  -- retirada
  ('Retirada',                   'retirada');

-- Categorias que precisam aparecer todo mês (ajuste)
UPDATE categorias SET recorrente = true
 WHERE nome IN ('Energia elétrica', 'Salários e encargos');

-- Contas (ajuste banco, saldo e data em que começaram a usar o sistema)
INSERT INTO contas (nome, tipo, saldo_inicial, data_inicio) VALUES
  ('Banco principal',  'banco',    0, '2026-07-01'),
  ('Caixa (dinheiro)', 'dinheiro', 0, '2026-07-01');

-- Exemplo de safra (ajuste ao calendário de vocês)
INSERT INTO safras (nome, inicio, fim) VALUES
  ('2026/27', '2026-07-01', '2027-06-30');

-- Exemplo de pessoas (troque pelos nomes e números reais)
-- INSERT INTO pessoas (nome, whatsapp, papel) VALUES
--   ('Maria', '5527999990001', null),
--   ('João',  '5527999990002', null);

COMMIT;

-- Quem pode criar categoria, e registro de quem criou
ALTER TABLE pessoas    ADD COLUMN admin boolean NOT NULL DEFAULT false;
ALTER TABLE categorias ADD COLUMN criada_por int REFERENCES pessoas(id);
ALTER TABLE categorias ADD COLUMN criada_em timestamptz NOT NULL DEFAULT now();
