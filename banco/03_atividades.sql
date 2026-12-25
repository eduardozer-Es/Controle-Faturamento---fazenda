-- Atividades da fazenda: Café, Cacau, Gado e Geral. Pode rodar mais de uma vez.
BEGIN;

CREATE TABLE IF NOT EXISTS atividades (
    id        serial PRIMARY KEY,
    nome      text UNIQUE NOT NULL,
    hectares  numeric(8,2) CHECK (hectares > 0),
    ativo     boolean NOT NULL DEFAULT true
);
INSERT INTO atividades (nome) VALUES ('Café'), ('Cacau'), ('Gado'), ('Geral')
    ON CONFLICT (nome) DO NOTHING;

-- atividade padrão da categoria (ex.: Venda de cacau -> Cacau); vazio = serve para qualquer uma
ALTER TABLE categorias  ADD COLUMN IF NOT EXISTS atividade_id int REFERENCES atividades(id);
ALTER TABLE lancamentos ADD COLUMN IF NOT EXISTS atividade_id int REFERENCES atividades(id);

INSERT INTO categorias (nome, grupo, atividade_id)
SELECT v.nome, v.grupo, a.id
  FROM (VALUES
    ('Venda de cacau',               'receita',      'Cacau'),
    ('Venda de gado',                'receita',      'Gado'),
    ('Ração / sal mineral',          'custeio',      'Gado'),
    ('Vacina / veterinário',         'custeio',      'Gado'),
    ('Pasto e cerca',                'custeio',      'Gado'),
    ('Compra de gado',               'investimento', 'Gado')
  ) AS v(nome, grupo, atividade)
  JOIN atividades a ON a.nome = v.atividade
ON CONFLICT (nome) DO NOTHING;
UPDATE categorias SET atividade_id = (SELECT id FROM atividades WHERE nome = 'Café')
 WHERE nome = 'Venda de café' AND atividade_id IS NULL;

-- Vendas de cacau e gado (café continua em vendas_cafe)
CREATE TABLE IF NOT EXISTS vendas_outras (
    id              bigserial PRIMARY KEY,
    lancamento_id   bigint UNIQUE NOT NULL REFERENCES lancamentos(id) ON DELETE CASCADE,
    quantidade      numeric(12,2) NOT NULL CHECK (quantidade > 0),
    unidade         text NOT NULL CHECK (unidade IN ('kg','arroba','cabeca','saca')),
    preco_unitario  numeric(12,2) NOT NULL CHECK (preco_unitario > 0),
    comprador       text
);

CREATE OR REPLACE FUNCTION fn_lancamento_regras() RETURNS trigger AS $$
DECLARE
    v_grupo text;
    v_ativ  int;
BEGIN
    IF NEW.safra_id IS NULL THEN
        SELECT id INTO NEW.safra_id FROM safras
         WHERE NEW.data BETWEEN inicio AND fim LIMIT 1;
    END IF;

    SELECT grupo, atividade_id INTO v_grupo, v_ativ FROM categorias WHERE id = NEW.categoria_id;
    IF v_grupo = 'retirada' AND NEW.beneficiario_id IS NULL THEN
        RAISE EXCEPTION 'Retirada precisa informar o beneficiário (quem retirou).';
    END IF;

    IF NEW.atividade_id IS NULL THEN
        NEW.atividade_id := COALESCE(v_ativ, (SELECT id FROM atividades WHERE nome = 'Geral'));
    END IF;

    IF NEW.status = 'confirmado' AND NEW.confirmado_em IS NULL THEN
        NEW.confirmado_em := now();
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
UPDATE lancamentos SET atividade_id = NULL WHERE atividade_id IS NULL;  -- o gatilho preenche os antigos

CREATE OR REPLACE VIEW vw_lancamentos AS
SELECT l.id, l.data, date_trunc('month', l.data)::date AS mes, s.nome AS safra, c.grupo,
       c.nome AS categoria,
       CASE WHEN c.grupo = 'receita' THEN l.valor ELSE -l.valor END AS valor_com_sinal,
       l.valor, p.nome AS lancado_por, b.nome AS beneficiario, l.contraparte,
       l.forma_pagamento, l.descricao, l.comprovante_path,
       a.nome AS atividade
  FROM lancamentos l
  JOIN categorias c  ON c.id = l.categoria_id
  JOIN pessoas    p  ON p.id = l.lancado_por_id
  LEFT JOIN pessoas b    ON b.id = l.beneficiario_id
  LEFT JOIN safras  s    ON s.id = l.safra_id
  LEFT JOIN atividades a ON a.id = l.atividade_id
 WHERE l.status = 'confirmado';

-- Resultado de cada atividade por ano
CREATE OR REPLACE VIEW vw_resultado_atividade AS
SELECT extract(year FROM data)::int AS ano, atividade,
       COALESCE(SUM(valor) FILTER (WHERE grupo = 'receita'), 0)      AS receita,
       COALESCE(SUM(valor) FILTER (WHERE grupo = 'custeio'), 0)      AS custeio,
       COALESCE(SUM(valor) FILTER (WHERE grupo = 'investimento'), 0) AS investimento,
       COALESCE(SUM(valor) FILTER (WHERE grupo = 'receita'), 0)
     - COALESCE(SUM(valor) FILTER (WHERE grupo = 'custeio'), 0)      AS margem_operacional
  FROM vw_lancamentos
 WHERE grupo <> 'retirada'
 GROUP BY 1, 2
 ORDER BY 1, 2;

-- Resultado da safra passa a contar só o Café (retiradas continuam sendo da fazenda toda)
CREATE OR REPLACE VIEW vw_resultado_safra AS
WITH tot AS (
    SELECT l.safra_id,
           SUM(l.valor) FILTER (WHERE c.grupo = 'receita'      AND a.nome = 'Café') AS receita,
           SUM(l.valor) FILTER (WHERE c.grupo = 'custeio'      AND a.nome = 'Café') AS custeio,
           SUM(l.valor) FILTER (WHERE c.grupo = 'investimento' AND a.nome = 'Café') AS investimento,
           SUM(l.valor) FILTER (WHERE c.grupo = 'retirada')                         AS retiradas
      FROM lancamentos l
      JOIN categorias c ON c.id = l.categoria_id
      LEFT JOIN atividades a ON a.id = l.atividade_id
     WHERE l.status = 'confirmado'
     GROUP BY l.safra_id
), vendas AS (
    SELECT l.safra_id, SUM(v.sacas) AS sacas_vendidas,
           SUM(v.sacas * v.preco_saca) / NULLIF(SUM(v.sacas),0) AS preco_medio_saca
      FROM vendas_cafe v
      JOIN lancamentos l ON l.id = v.lancamento_id
     WHERE l.status = 'confirmado'
     GROUP BY l.safra_id
)
SELECT s.nome AS safra,
       COALESCE(t.receita,0) AS receita, COALESCE(t.custeio,0) AS custeio,
       COALESCE(t.investimento,0) AS investimento, COALESCE(t.retiradas,0) AS retiradas,
       COALESCE(t.receita,0) - COALESCE(t.custeio,0) AS margem_operacional,
       s.producao_sacas, v.sacas_vendidas,
       ROUND(v.preco_medio_saca, 2) AS preco_medio_saca,
       ROUND(t.custeio / NULLIF(s.producao_sacas,0), 2) AS custo_por_saca,
       ROUND(t.custeio / NULLIF(p.hectares_cafe,0), 2)  AS custo_por_hectare
  FROM safras s
  LEFT JOIN tot    t ON t.safra_id = s.id
  LEFT JOIN vendas v ON v.safra_id = s.id
  CROSS JOIN propriedade p
 ORDER BY s.inicio;

GRANT SELECT ON vw_resultado_atividade TO leitura;
COMMIT;
