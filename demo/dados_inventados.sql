-- Um ano de lancamentos INVENTADOS, para ver o painel funcionando sem usar dados de ninguem.
-- Rode em um banco de teste, depois dos arquivos de banco/:  psql -d fazenda -f demo/dados_inventados.sql
BEGIN;
INSERT INTO pessoas (nome) SELECT v FROM (VALUES ('Ana'), ('João'), ('Maria'), ('Casa')) AS p(v)
 WHERE NOT EXISTS (SELECT 1 FROM pessoas WHERE nome = v);
UPDATE propriedade SET nome = 'Fazenda de exemplo', hectares_cafe = 10;
INSERT INTO safras (nome, inicio, fim) VALUES ('2025/26', '2025-07-01', '2026-06-30') ON CONFLICT DO NOTHING;

-- (categoria, atividade, meses em que acontece, valor medio, dia, descricao, loja, pagamento, quem mandou, retirada de)
WITH modelo(cat, ativ, meses, valor, dia, descr, loja, pag, quem, benef) AS (VALUES
  ('Salários e encargos',      'Geral', '{1,2,3,4,5,6,7,8,9,10,11,12}'::int[], 2650, 5,  'Salário do mês',            NULL,                  'pix',      'Ana',   NULL),
  ('Energia elétrica',         'Geral', '{1,2,3,4,5,6,7,8,9,10,11,12}',          410, 12, 'Conta de luz',              'Companhia de energia','boleto',   'Ana',   NULL),
  ('Combustível',              'Geral', '{1,2,3,4,5,6,7,8,9,10,11,12}',          520, 8,  'Diesel do trator',          'Posto Central',       'pix',      'João',  NULL),
  ('Combustível',              'Café',  '{4,5,6,7,8}',                           690, 21, 'Diesel do secador',         'Posto Central',       'pix',      'João',  NULL),
  ('Adubo / fertilizante',     'Café',  '{2,10,12}',                            6200, 14, 'Adubo 20-05-20',            'Agro Vale',           'boleto',   'Ana',   NULL),
  ('Adubo / fertilizante',     'Cacau', '{3,11}',                               1850, 17, 'Adubo do cacau',            'Agro Vale',           'boleto',   'Ana',   NULL),
  ('Defensivos',               'Café',  '{1,3,11}',                             1400, 19, 'Defensivo da lavoura',      'Agro Vale',           'cartao',   'Ana',   NULL),
  ('Mão de obra - colheita',   'Café',  '{5,6,7,8}',                            7400, 28, 'Turma da colheita',         NULL,                  'dinheiro', 'João',  NULL),
  ('Mão de obra - diárias',    'Cacau', '{2,4,6,9,11}',                          900, 23, 'Poda e quebra do cacau',    NULL,                  'pix',      'João',  NULL),
  ('Manutenção de máquinas',   'Geral', '{3,9,12}',                             1250, 10, 'Revisão do trator',         'Oficina do Beto',     'pix',      'João',  NULL),
  ('Ração / sal mineral',      'Gado',  '{1,3,5,7,9,11}',                        780, 9,  'Sal mineral',               'Casa do Produtor',    'pix',      'Maria', NULL),
  ('Vacina / veterinário',     'Gado',  '{5,11}',                                640, 15, 'Vacina do rebanho',         'Casa do Produtor',    'cartao',   'Maria', NULL),
  ('Venda de café',            'Café',  '{7,8,9,10,11}',                       21500, 26, 'Venda de café conilon',     'Cooperativa',         'pix',      'Ana',   NULL),
  ('Venda de cacau',           'Cacau', '{2,4,6,8,10,12}',                      5200, 20, 'Venda de cacau seco',       'Armazém Boa Safra',   'pix',      'Ana',   NULL),
  ('Venda de gado',            'Gado',  '{3,9}',                                9600, 18, 'Venda de bezerros',         'Leilão da cidade',    'transferencia','Maria',NULL),
  ('Retirada',                 NULL,    '{1,2,3,4,5,6,7,8,9,10,11,12}',          980, 16, 'Compras de mercado',        'Supermercado Bom Dia','cartao',   'Maria', 'Casa'),
  ('Retirada',                 NULL,    '{3,6,9,12}',                           1500, 22, 'Uso pessoal',               NULL,                  'pix',      'João',  'João'),
  ('Retirada',                 NULL,    '{4,8,12}',                             1200, 11, 'Uso pessoal',               NULL,                  'pix',      'Maria', 'Maria')
)
INSERT INTO lancamentos (data, valor, categoria_id, atividade_id, lancado_por_id, beneficiario_id, contraparte, forma_pagamento, descricao, status)
SELECT make_date(2026, m, dia), round((valor * (0.85 + ((m * 37 + valor::int + dia * 11) % 31) / 100.0))::numeric, 2),
       c.id, a.id, q.id, b.id, loja, pag, descr, 'confirmado'
  FROM modelo
  CROSS JOIN LATERAL unnest(meses) AS m
  JOIN categorias c ON c.nome = cat
  LEFT JOIN atividades a ON a.nome = ativ
  JOIN LATERAL (SELECT id FROM pessoas WHERE nome = quem  ORDER BY id LIMIT 1) q ON true
  LEFT JOIN LATERAL (SELECT id FROM pessoas WHERE nome = benef ORDER BY id LIMIT 1) b ON true;
-- Preco do cafe INVENTADO, nos dias uteis dos ultimos 90 dias (o de verdade vem do CCCV, pelo bot)
INSERT INTO cotacao_cafe (dia, conilon, arabica_dura)
SELECT d::date,
       round((812 + 34 * sin(n / 11.0) + 9 * sin(n * 1.7) + n * 0.25)::numeric),
       round((1540 + 72 * sin(n / 14.0 + 1) + 14 * sin(n * 2.3) + n * 0.9)::numeric)
  FROM (SELECT d, row_number() OVER (ORDER BY d) AS n
          FROM generate_series(current_date - 89, current_date, interval '1 day') AS g(d)
         WHERE extract(isodow FROM d) < 6) AS uteis
ON CONFLICT (dia) DO NOTHING;
-- Cacau e boi INVENTADOS (os de verdade vem do Mercado do Cacau e do Incaper, pelo bot)
INSERT INTO cotacao_outras (produto, dia, preco)
SELECT p.produto, d::date, round((p.base * (1 + 0.05 * sin(n / 9.0 + p.fase) + 0.008 * sin(n * 1.9 + p.fase)))::numeric, p.casas)
  FROM (SELECT d, row_number() OVER (ORDER BY d) AS n
          FROM generate_series(current_date - 89, current_date, interval '1 day') AS g(d)
         WHERE extract(isodow FROM d) < 6) AS uteis
 CROSS JOIN (VALUES ('cacau', 1180, 0, 0), ('boi_castrado', 372, 1, 2), ('boi_inteiro', 365, 1, 2)) AS p (produto, base, fase, casas)
ON CONFLICT DO NOTHING;

-- Conta de um meeiro INVENTADO: colheita dividida, adubo dividido, mao de obra e adiantamento
UPDATE meeiros SET nome = 'Bento' WHERE nome = 'Meeiro';
INSERT INTO meeiro_cacau (meeiro_id, data, acao, kg, parte, valor, lancado_por_id)
SELECT m.id, current_date - v.dias, v.acao, v.kg, 0.5, v.valor, p.id
  FROM meeiros m, (SELECT min(id) AS id FROM pessoas WHERE nome = 'João') p,
       (VALUES (40, 'colheu', 240, NULL), (30, 'levou', 90, 1700), (12, 'colheu', 160, NULL), (9, 'levou', 145, 2800), (8, 'trabalhou', NULL, 450)) AS v (dias, acao, kg, valor)
 WHERE m.nome = 'Bento';
INSERT INTO lancamentos (data, valor, categoria_id, atividade_id, lancado_por_id, forma_pagamento, descricao, contraparte, status, meeiro_id, parte_meeiro)
SELECT current_date - v.dias, v.valor, c.id, a.id, p.id, 'pix', v.descr, v.loja, 'confirmado', m.id, v.parte
  FROM meeiros m, atividades a, (SELECT min(id) AS id FROM pessoas WHERE nome = 'João') p,
       (VALUES (25, 640, 'Adubo / fertilizante', 'Adubo do cacau', 'Agro Vale', 320), (8, 600, 'Mão de obra - meeiro', 'Adiantamento', NULL, NULL)) AS v (dias, valor, cat, descr, loja, parte)
  JOIN categorias c ON c.nome = v.cat
 WHERE m.nome = 'Bento' AND a.nome = 'Cacau';

-- Compra parcelada INVENTADA: a primeira ja caiu, as outras ainda vao vencer
WITH primeira AS (
  INSERT INTO lancamentos (data, valor, categoria_id, lancado_por_id, forma_pagamento, descricao, contraparte, status, parcela, parcelas, data_compra)
  SELECT current_date - 5, 480, c.id, p.id, 'cartao', 'Bomba de irrigação', 'Casa do Produtor', 'confirmado', 1, 4, current_date - 35
    FROM categorias c, (SELECT min(id) AS id FROM pessoas WHERE nome = 'Ana') p WHERE c.nome = 'Máquinas e equipamentos'
  RETURNING *)
INSERT INTO lancamentos (data, valor, categoria_id, lancado_por_id, forma_pagamento, descricao, contraparte, status, parcela, parcelas, data_compra, compra_id)
SELECT (data + make_interval(months => n - 1))::date, valor, categoria_id, lancado_por_id, forma_pagamento, descricao, contraparte, status, n, parcelas, data_compra, id
  FROM primeira, generate_series(2, 4) AS n;
-- Quantidades INVENTADAS: o que foi comprado e vendido em cada lancamento
INSERT INTO compras (lancamento_id, produto, quantidade, unidade, valor)
SELECT l.id, x.produto, round(l.valor / x.preco), x.unidade, l.valor
  FROM lancamentos l
  JOIN (VALUES ('Adubo 20-05-20', 'Adubo 20-05-20 saco 50 kg', 'saco', 186), ('Adubo do cacau', 'Adubo do cacau saco 50 kg', 'saco', 172),
               ('Diesel do trator', 'Óleo diesel', 'litro', 6.18), ('Diesel do secador', 'Óleo diesel', 'litro', 6.18),
               ('Sal mineral', 'Sal mineral saco 25 kg', 'saco', 98), ('Poda e quebra do cacau', 'Poda do cacau', 'diária', 120),
               ('Vacina do rebanho', 'Vacina aftosa', 'dose', 3.2)) AS x (descr, produto, unidade, preco) ON x.descr = l.descricao
 WHERE l.valor > x.preco;
INSERT INTO vendas_cafe (lancamento_id, sacas, preco_saca, tipo_cafe)
SELECT id, round(valor / 845), round(valor / round(valor / 845), 2), 'Conilon' FROM lancamentos WHERE descricao = 'Venda de café conilon' ON CONFLICT DO NOTHING;
INSERT INTO vendas_outras (lancamento_id, quantidade, unidade, preco_unitario)
SELECT id, round(valor / preco), unidade, round(valor / round(valor / preco), 2)
  FROM lancamentos JOIN (VALUES ('Venda de cacau seco', 20, 'kg'), ('Venda de bezerros', 2000, 'cabeca')) AS x (descr, preco, unidade) ON descr = descricao
ON CONFLICT DO NOTHING;
-- Emprestimos INVENTADOS, fora das contas da fazenda: um que ja teve pagamento e tem vencimento, e outro mais novo
WITH e AS (
  INSERT INTO emprestimos (nome, data, valor, taxa, periodo, iof, seguro, custos, vencimento, descricao, lancado_por_id)
  SELECT 'Banco Exemplo', (current_date - interval '9 months')::date, 40000, 10.5, 'ano', 152, 280, 'descontado', (current_date + interval '15 months')::date, 'Custeio da safra', min(id)
    FROM pessoas WHERE nome = 'Ana' RETURNING id, lancado_por_id)
INSERT INTO emprestimo_pagamentos (emprestimo_id, data, valor, lancado_por_id) SELECT id, (current_date - interval '3 months')::date, 8000, lancado_por_id FROM e;
INSERT INTO emprestimos (nome, data, valor, taxa, periodo, descricao, lancado_por_id)
SELECT 'Cooperativa Exemplo', (current_date - interval '2 months')::date, 12000, 1.2, 'mes', 'Secador', min(id) FROM pessoas WHERE nome = 'João';
COMMIT;
