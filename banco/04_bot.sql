-- Tabelas e permissoes do bot do WhatsApp. Pode rodar mais de uma vez.
BEGIN;
DO $$ BEGIN CREATE ROLE bot LOGIN; EXCEPTION WHEN duplicate_object THEN NULL; END $$;

-- Fila: cada mensagem recebida entra aqui antes de ser processada (sobrevive a queda de luz)
CREATE TABLE IF NOT EXISTS bot_mensagens (
    wamid           text PRIMARY KEY,
    seq             bigserial UNIQUE,
    pessoa_id       int NOT NULL REFERENCES pessoas(id),
    de              text NOT NULL,
    conteudo        jsonb NOT NULL,
    estado          text NOT NULL DEFAULT 'novo'
                      CHECK (estado IN ('novo','processando','ok','erro')),
    tentativas      int NOT NULL DEFAULT 0,
    tokens_entrada  int NOT NULL DEFAULT 0,
    tokens_saida    int NOT NULL DEFAULT 0,
    recebida_em     timestamptz NOT NULL DEFAULT now()
);

-- Rascunho: o que a IA entendeu, esperando a pessoa confirmar. So vira lancamento depois do "Confirmar".
CREATE TABLE IF NOT EXISTS bot_rascunhos (
    id                bigserial PRIMARY KEY,
    pessoa_id         int NOT NULL REFERENCES pessoas(id),
    wamid_origem      text NOT NULL,
    item              int NOT NULL DEFAULT 1,
    texto             text,
    dados             jsonb NOT NULL,
    estado            text NOT NULL DEFAULT 'aguardando'
                        CHECK (estado IN ('aguardando','corrigindo','aguardando_admin','salvo','cancelado')),
    wamid_resumo      text,
    comprovante_path  text,
    comprovante_hash  text,
    lancamento_id     bigint REFERENCES lancamentos(id),
    avisado_em        timestamptz,
    criado_em         timestamptz NOT NULL DEFAULT now(),
    atualizado_em     timestamptz NOT NULL DEFAULT now(),
    UNIQUE (wamid_origem, item)
);
CREATE INDEX IF NOT EXISTS ix_rasc_pessoa ON bot_rascunhos (pessoa_id, estado);

-- Para o Metabase: o que foi mandado e ninguem confirmou
CREATE OR REPLACE VIEW vw_aguardando_confirmacao AS
SELECT r.id, r.criado_em, p.nome AS pessoa, r.dados->>'descricao' AS descricao,
       (r.dados->>'valor')::numeric AS valor, r.dados->>'categoria' AS categoria, r.estado
  FROM bot_rascunhos r JOIN pessoas p ON p.id = r.pessoa_id
 WHERE r.estado IN ('aguardando','corrigindo','aguardando_admin')
 ORDER BY r.criado_em;
GRANT SELECT ON vw_aguardando_confirmacao TO leitura;

-- Registro de quem fez o que. So quem administra ve, pelo comando /log no WhatsApp:
-- o usuario "leitura" do Metabase nao tem permissao, e o bot so acrescenta (nao muda nem apaga).
CREATE TABLE IF NOT EXISTS bot_log (
    id               bigserial PRIMARY KEY,
    quando           timestamptz NOT NULL DEFAULT now(),
    pessoa_id        int NOT NULL REFERENCES pessoas(id),
    nome             text NOT NULL,
    numero           text,
    acao             text NOT NULL,
    grupo            text,
    categoria        text,
    valor            numeric(12,2),
    data_lancamento  date,
    descricao        text,
    beneficiario     text,
    rascunho_id      bigint,
    lancamento_id    bigint,
    detalhe          text
);
REVOKE ALL ON bot_log FROM PUBLIC, leitura;

-- Situacao do sistema (hora do ultimo backup). Quem escreve e o backup.sh; o bot so le.
CREATE TABLE IF NOT EXISTS sistema_estado (
    chave   text PRIMARY KEY,
    valor   text,
    quando  timestamptz NOT NULL DEFAULT now()
);

-- Preco do cafe (saca de 60 kg), lido da pagina do Centro do Comercio de Cafe de Vitoria (CCCV)
CREATE TABLE IF NOT EXISTS cotacao_cafe (
    dia           date PRIMARY KEY,
    conilon       numeric(10,2),
    arabica_dura  numeric(10,2),
    arabica_rio   numeric(10,2),
    visto_em      timestamptz NOT NULL DEFAULT now()   -- quando o bot viu este preco pela primeira vez
);
-- Uma linha por tipo e dia, ja com o preco anterior ao lado. "Arabica" e o de bebida dura; o rio fica guardado, mas nao aparece
CREATE OR REPLACE VIEW vw_cotacao_cafe AS
SELECT t.ordem, t.tipo, c.dia, t.preco, lag(t.preco) OVER w AS preco_anterior, lag(c.dia) OVER w AS dia_anterior
  FROM cotacao_cafe c
 CROSS JOIN LATERAL (VALUES (1, 'Conilon', c.conilon), (2, 'Arábica', c.arabica_dura)) AS t (ordem, tipo, preco)
 WHERE t.preco IS NOT NULL
WINDOW w AS (PARTITION BY t.tipo ORDER BY c.dia);
GRANT SELECT ON vw_cotacao_cafe TO leitura;

-- Aviso do dia: quem ja recebeu, e os dias em que ele ja saiu (para nunca mandar duas vezes)
CREATE TABLE IF NOT EXISTS cotacao_envios (
    pessoa_id  int NOT NULL REFERENCES pessoas(id),
    dia        date NOT NULL,
    PRIMARY KEY (pessoa_id, dia)
);
CREATE TABLE IF NOT EXISTS cotacao_rodadas (
    dia        date PRIMARY KEY,
    preco_de   date NOT NULL
);
ALTER TABLE pessoas ADD COLUMN IF NOT EXISTS recebe_cafe boolean NOT NULL DEFAULT true;
-- Quem pode perguntar as contas pelo WhatsApp. Quem administra sempre pode, e libera os outros com /consulta
ALTER TABLE pessoas ADD COLUMN IF NOT EXISTS pode_consultar boolean NOT NULL DEFAULT false;

-- Ajustes que quem administra muda pelo WhatsApp (hoje, so a hora do aviso do cafe)
CREATE TABLE IF NOT EXISTS bot_config (
    chave   text PRIMARY KEY,
    valor   text NOT NULL,
    quando  timestamptz NOT NULL DEFAULT now()
);

-- Preco do cacau (ES, saca de 60 kg) e do boi (media do Incaper, arroba). O do cafe continua em cotacao_cafe
CREATE TABLE IF NOT EXISTS cotacao_outras (
    produto   text NOT NULL CHECK (produto IN ('cacau','boi_castrado','boi_inteiro','vaca')),
    dia       date NOT NULL,
    preco     numeric(10,2) NOT NULL CHECK (preco > 0),
    visto_em  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (produto, dia)
);
CREATE OR REPLACE VIEW vw_cotacao_outras AS
SELECT n.ordem, c.produto, n.nome, n.unidade, c.dia, c.preco, lag(c.preco) OVER w AS preco_anterior, lag(c.dia) OVER w AS dia_anterior
  FROM cotacao_outras c
  JOIN (VALUES ('cacau', 3, 'Cacau', 'saca'), ('boi_castrado', 4, 'Boi castrado', 'arroba'),
               ('boi_inteiro', 5, 'Boi inteiro', 'arroba'), ('vaca', 6, 'Vaca', 'arroba')) AS n (produto, ordem, nome, unidade) USING (produto)
WINDOW w AS (PARTITION BY c.produto ORDER BY c.dia);
GRANT SELECT ON vw_cotacao_outras TO leitura;

-- Meeiros do cacau: a colheita e dividida, e o acerto da diferenca e em quilos
CREATE TABLE IF NOT EXISTS meeiros (
    id     serial PRIMARY KEY,
    nome   text UNIQUE NOT NULL,
    parte  numeric(4,3) NOT NULL DEFAULT 0.5 CHECK (parte > 0 AND parte < 1),   -- 0.5 = metade e dele
    ativo  boolean NOT NULL DEFAULT true
);
INSERT INTO meeiros (nome) SELECT 'Meeiro' WHERE NOT EXISTS (SELECT 1 FROM meeiros);
CREATE TABLE IF NOT EXISTS meeiro_cacau (
    id              bigserial PRIMARY KEY,
    meeiro_id       int NOT NULL REFERENCES meeiros(id),
    data            date NOT NULL,
    acao            text NOT NULL CHECK (acao IN ('colheu','levou','devolveu')),
    kg              numeric(10,2) NOT NULL CHECK (kg > 0),       -- em colheu, o total antes de dividir
    parte           numeric(4,3) NOT NULL,                       -- a parte dele naquele dia
    valor           numeric(12,2),                               -- por quanto ele vendeu, se disseram (so informacao)
    descricao       text,
    lancado_por_id  int NOT NULL REFERENCES pessoas(id),
    status          text NOT NULL DEFAULT 'confirmado' CHECK (status IN ('confirmado','cancelado')),
    rascunho_id     bigint UNIQUE,
    criado_em       timestamptz NOT NULL DEFAULT now()
);

-- trabalhou = mao de obra dele, que a fazenda deve (so valor); acertou = divida em dinheiro que virou cacau (valor e quilos)
ALTER TABLE meeiro_cacau ALTER COLUMN kg DROP NOT NULL;
ALTER TABLE meeiro_cacau DROP CONSTRAINT IF EXISTS meeiro_cacau_acao_check;
ALTER TABLE meeiro_cacau ADD CONSTRAINT meeiro_cacau_acao_check CHECK (
    (acao IN ('colheu','levou','devolveu') AND kg IS NOT NULL) OR (acao = 'trabalhou' AND kg IS NULL AND valor > 0)
    OR (acao = 'acertou' AND kg IS NOT NULL AND valor > 0));

-- Compra parcelada: uma linha por parcela, cada uma no seu mes. A primeira tem parcela = 1; as outras apontam para ela em compra_id
ALTER TABLE lancamentos ADD COLUMN IF NOT EXISTS compra_id    bigint REFERENCES lancamentos(id);
ALTER TABLE lancamentos ADD COLUMN IF NOT EXISTS parcela      int;
ALTER TABLE lancamentos ADD COLUMN IF NOT EXISTS parcelas     int;
ALTER TABLE lancamentos ADD COLUMN IF NOT EXISTS data_compra  date;
-- Gasto dividido com o meeiro: o valor inteiro fica no lancamento, e parte_meeiro diz quanto e dele.
-- Quando ele paga, entra como receita na categoria "Acerto do meeiro"; quando ele recebe, como custo em "Mão de obra - meeiro"
ALTER TABLE lancamentos ADD COLUMN IF NOT EXISTS meeiro_id     int REFERENCES meeiros(id);
ALTER TABLE lancamentos ADD COLUMN IF NOT EXISTS parte_meeiro  numeric(12,2) CHECK (parte_meeiro > 0);
CREATE INDEX IF NOT EXISTS ix_lanc_compra ON lancamentos (compra_id);
INSERT INTO categorias (nome, grupo, atividade_id)
SELECT v.nome, v.grupo, a.id FROM (VALUES ('Acerto do meeiro', 'receita'), ('Mão de obra - meeiro', 'custeio')) AS v (nome, grupo), atividades a WHERE a.nome = 'Cacau'
    ON CONFLICT (nome) DO NOTHING;

-- O que tem data para a frente (parcela a vencer) so entra nas contas quando o dia chega
CREATE OR REPLACE FUNCTION fn_hoje() RETURNS date LANGUAGE sql STABLE AS $$ SELECT (now() AT TIME ZONE 'America/Sao_Paulo')::date $$;
CREATE OR REPLACE VIEW vw_lancamentos AS
SELECT l.id, l.data, date_trunc('month', l.data)::date AS mes, s.nome AS safra, c.grupo,
       c.nome AS categoria,
       CASE WHEN c.grupo = 'receita' THEN l.valor ELSE -l.valor END AS valor_com_sinal,
       l.valor, p.nome AS lancado_por, b.nome AS beneficiario, l.contraparte,
       l.forma_pagamento, l.descricao, l.comprovante_path,
       a.nome AS atividade, l.parcela, l.parcelas, l.data_compra
  FROM lancamentos l
  JOIN categorias c  ON c.id = l.categoria_id
  JOIN pessoas    p  ON p.id = l.lancado_por_id
  LEFT JOIN pessoas b    ON b.id = l.beneficiario_id
  LEFT JOIN safras  s    ON s.id = l.safra_id
  LEFT JOIN atividades a ON a.id = l.atividade_id
 WHERE l.status = 'confirmado' AND l.data <= fn_hoje();
CREATE OR REPLACE VIEW vw_a_vencer AS
SELECT l.id, l.data, l.valor, c.grupo, c.nome AS categoria, a.nome AS atividade, l.descricao, l.contraparte,
       l.parcela, l.parcelas, l.data_compra, l.forma_pagamento, p.nome AS lancado_por, b.nome AS beneficiario
  FROM lancamentos l
  JOIN categorias c ON c.id = l.categoria_id
  JOIN pessoas    p ON p.id = l.lancado_por_id
  LEFT JOIN pessoas b ON b.id = l.beneficiario_id
  LEFT JOIN atividades a ON a.id = l.atividade_id
 WHERE l.status = 'confirmado' AND l.data > fn_hoje();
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
     WHERE l.status = 'confirmado' AND l.data <= fn_hoje()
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

-- Conta do meeiro. Saldo positivo = a fazenda deve para ele; negativo = ele deve para a fazenda
CREATE OR REPLACE VIEW vw_meeiro AS
SELECT m.id, m.nome, k.colheu, k.parte_kg, k.levou, k.devolveu, k.parte_kg - k.levou + k.devolveu - k.acertou_kg AS saldo_kg,
       g.gastos, g.parte_rs, g.pagou, g.pagou - g.parte_rs + k.trabalho - g.recebeu + k.acertou_rs AS saldo_rs,
       k.trabalho, g.recebeu, k.acertou_kg, k.acertou_rs
  FROM meeiros m
 CROSS JOIN LATERAL (
    SELECT COALESCE(SUM(kg) FILTER (WHERE acao = 'colheu'), 0) AS colheu,
           COALESCE(ROUND(SUM(kg * parte) FILTER (WHERE acao = 'colheu'), 2), 0) AS parte_kg,
           COALESCE(SUM(kg) FILTER (WHERE acao = 'levou'), 0) AS levou,
           COALESCE(SUM(kg) FILTER (WHERE acao = 'devolveu'), 0) AS devolveu,
           COALESCE(SUM(kg) FILTER (WHERE acao = 'acertou'), 0) AS acertou_kg,
           COALESCE(SUM(valor) FILTER (WHERE acao = 'acertou'), 0) AS acertou_rs,
           COALESCE(SUM(valor) FILTER (WHERE acao = 'trabalhou'), 0) AS trabalho
      FROM meeiro_cacau WHERE meeiro_id = m.id AND status = 'confirmado') k
 CROSS JOIN LATERAL (
    SELECT COALESCE(SUM(l.valor) FILTER (WHERE l.parte_meeiro IS NOT NULL), 0) AS gastos,
           COALESCE(SUM(l.parte_meeiro), 0) AS parte_rs,
           COALESCE(SUM(l.valor) FILTER (WHERE l.parte_meeiro IS NULL AND c.grupo = 'receita'), 0) AS pagou,
           COALESCE(SUM(l.valor) FILTER (WHERE l.parte_meeiro IS NULL AND c.grupo <> 'receita'), 0) AS recebeu
      FROM lancamentos l JOIN categorias c ON c.id = l.categoria_id
     WHERE l.meeiro_id = m.id AND l.status = 'confirmado' AND l.data <= fn_hoje()) g
 WHERE m.ativo;
GRANT SELECT ON vw_a_vencer, vw_meeiro, vw_lancamentos, vw_resultado_safra TO leitura;

-- O que foi comprado em cada lancamento: quantos sacos, litros, diarias. So entra quando a mensagem ou a nota diz a quantidade
CREATE TABLE IF NOT EXISTS compras (
    id             bigserial PRIMARY KEY,
    lancamento_id  bigint NOT NULL REFERENCES lancamentos(id),   -- em compra parcelada, a primeira parcela
    produto        text NOT NULL,
    quantidade     numeric(12,2) NOT NULL CHECK (quantidade > 0),
    unidade        text NOT NULL,
    valor          numeric(12,2) CHECK (valor > 0)               -- quanto deu este produto; vazio se a nota nao diz
);
CREATE INDEX IF NOT EXISTS ix_compras_lanc ON compras (lancamento_id);

-- Emprestimos que a familia pegou. Ficam fora das contas da fazenda: nem o que entra e faturamento, nem o que se paga e gasto.
-- A divida e os juros compostos sao calculados na hora, em bot/emprestimo.py; aqui so fica o que foi combinado e o que foi pago
CREATE TABLE IF NOT EXISTS emprestimos (
    id              bigserial PRIMARY KEY,
    nome            text NOT NULL,                                       -- banco, cooperativa ou pessoa
    data            date NOT NULL,
    valor           numeric(12,2) NOT NULL CHECK (valor > 0),            -- o que foi pedido, antes de IOF e seguro
    taxa            numeric(9,4) NOT NULL CHECK (taxa >= 0),             -- em porcentagem
    periodo         text NOT NULL CHECK (periodo IN ('mes','ano')),
    iof             numeric(12,2) NOT NULL DEFAULT 0 CHECK (iof >= 0),
    seguro          numeric(12,2) NOT NULL DEFAULT 0 CHECK (seguro >= 0),
    custos          text CHECK (custos IN ('descontado','somado')),      -- IOF e seguro: sairam do que caiu, ou foram para a divida
    vencimento      date,
    descricao       text,
    lancado_por_id  int NOT NULL REFERENCES pessoas(id),
    status          text NOT NULL DEFAULT 'confirmado' CHECK (status IN ('confirmado','cancelado')),
    rascunho_id     bigint UNIQUE,
    criado_em       timestamptz NOT NULL DEFAULT now(),
    CHECK (iof + seguro < valor)
);
CREATE TABLE IF NOT EXISTS emprestimo_pagamentos (
    id              bigserial PRIMARY KEY,
    emprestimo_id   bigint NOT NULL REFERENCES emprestimos(id),
    data            date NOT NULL,
    valor           numeric(12,2) NOT NULL CHECK (valor > 0),
    quitou          boolean NOT NULL DEFAULT false,                      -- acabou a divida, mesmo que a nossa conta de uma diferenca
    lancado_por_id  int NOT NULL REFERENCES pessoas(id),
    status          text NOT NULL DEFAULT 'confirmado' CHECK (status IN ('confirmado','cancelado')),
    rascunho_id     bigint UNIQUE,
    criado_em       timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_emprestimo_pagamentos ON emprestimo_pagamentos (emprestimo_id);

-- Perguntas livres: a IA escreve a consulta, e ela roda como "pergunta", que so enxerga as visoes daqui.
-- Fora do alcance: o registro de quem fez o que, os numeros de telefone, as mensagens e qualquer gravacao.
DO $$ BEGIN CREATE ROLE pergunta NOLOGIN; EXCEPTION WHEN duplicate_object THEN NULL; END $$;
CREATE SCHEMA IF NOT EXISTS consulta;
CREATE OR REPLACE FUNCTION consulta.sem_acento(t text) RETURNS text LANGUAGE sql IMMUTABLE AS
$$ SELECT translate(lower(t), 'áàâãäéêëíïóôõöúüç', 'aaaaaeeeiioooouuc') $$;
CREATE OR REPLACE VIEW consulta.lancamentos AS
SELECT id, data, mes, safra, grupo, categoria, atividade, valor, descricao, contraparte AS loja, forma_pagamento,
       beneficiario AS retirada_de, lancado_por, parcela, parcelas, data_compra
  FROM public.vw_lancamentos;
CREATE OR REPLACE VIEW consulta.a_vencer AS
SELECT id, data, grupo, categoria, atividade, valor, descricao, contraparte AS loja, forma_pagamento, parcela, parcelas, data_compra
  FROM public.vw_a_vencer;
CREATE OR REPLACE VIEW consulta.compras AS
SELECT k.lancamento_id, coalesce(l.data_compra, l.data) AS data, k.produto, k.quantidade, k.unidade, k.valor,
       round(k.valor / k.quantidade, 2) AS preco_unitario, c.grupo, c.nome AS categoria, a.nome AS atividade,
       l.contraparte AS loja, l.descricao, l.forma_pagamento, p.nome AS lancado_por
  FROM public.compras k
  JOIN public.lancamentos l ON l.id = k.lancamento_id
  JOIN public.categorias c ON c.id = l.categoria_id
  JOIN public.pessoas p ON p.id = l.lancado_por_id
  LEFT JOIN public.atividades a ON a.id = l.atividade_id
 WHERE l.status = 'confirmado' AND coalesce(l.data_compra, l.data) <= public.fn_hoje();
CREATE OR REPLACE VIEW consulta.vendas AS
SELECT x.lancamento_id, coalesce(l.data_compra, l.data) AS data, a.nome AS atividade, x.produto, x.quantidade, x.unidade,
       round(CASE WHEN l.parcelas > 1 THEN x.quantidade * x.preco ELSE l.valor END, 2) AS valor, x.preco AS preco_unitario,
       coalesce(x.comprador, l.contraparte) AS comprador
  FROM (SELECT lancamento_id, coalesce(nullif(initcap(trim(tipo_cafe)), ''), 'Café') AS produto, sacas AS quantidade,
               'saca' AS unidade, preco_saca AS preco, comprador FROM public.vendas_cafe
        UNION ALL
        SELECT v.lancamento_id, a.nome, v.quantidade, v.unidade, v.preco_unitario, v.comprador
          FROM public.vendas_outras v JOIN public.lancamentos l ON l.id = v.lancamento_id
          LEFT JOIN public.atividades a ON a.id = l.atividade_id) x
  JOIN public.lancamentos l ON l.id = x.lancamento_id
  LEFT JOIN public.atividades a ON a.id = l.atividade_id
 WHERE l.status = 'confirmado' AND coalesce(l.data_compra, l.data) <= public.fn_hoje();
CREATE OR REPLACE VIEW consulta.meeiro AS
SELECT k.data, m.nome AS meeiro, k.acao, k.kg, k.parte, k.valor
  FROM public.meeiro_cacau k JOIN public.meeiros m ON m.id = k.meeiro_id WHERE k.status = 'confirmado';
CREATE OR REPLACE VIEW consulta.precos AS
SELECT dia, tipo AS produto, 'saca' AS unidade, preco FROM public.vw_cotacao_cafe
UNION ALL SELECT dia, nome, unidade, preco FROM public.vw_cotacao_outras WHERE produto <> 'vaca';
GRANT USAGE ON SCHEMA consulta TO pergunta, bot;
GRANT SELECT ON ALL TABLES IN SCHEMA consulta TO pergunta, bot;
GRANT pergunta TO bot;   -- o bot troca para este usuario antes de rodar a consulta

-- Retratos do painel: as contas do momento em que a pessoa escreveu "painel". Nao mudam, abrem por 30 dias e podem ser cancelados.
-- link_resumo nao e o link: quem ler esta tabela (ou a copia de seguranca) nao consegue abrir o painel com ele
CREATE TABLE IF NOT EXISTS painel_retratos (
    id            bigserial PRIMARY KEY,
    pessoa_id     int NOT NULL REFERENCES pessoas(id),
    link_resumo   text NOT NULL UNIQUE,
    dados         bytea NOT NULL,                          -- JSON comprimido
    criado_em     timestamptz NOT NULL DEFAULT now(),
    cancelado_em  timestamptz
);
-- cada link abre em ate 3 aparelhos, que so podem entrar no primeiro dia: encaminhado depois, nao serve para mais ninguem
ALTER TABLE painel_retratos ADD COLUMN IF NOT EXISTS aparelhos text[] NOT NULL DEFAULT '{}';
REVOKE ALL ON painel_retratos FROM PUBLIC, leitura;
-- Depois de 30 dias o link nao abre mais, e a copia das contas que estava nele e apagada. Os lancamentos nao mudam.
-- O bot nao pode mexer nos retratos: ele so chama esta funcao, que so alcanca os vencidos
CREATE OR REPLACE FUNCTION fn_apagar_retratos() RETURNS void LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, public AS
$$ UPDATE public.painel_retratos SET dados = ''::bytea WHERE dados <> ''::bytea AND criado_em <= now() - interval '30 days' $$;
REVOKE ALL ON FUNCTION fn_apagar_retratos() FROM PUBLIC;

-- O bot le e insere, mas nao apaga nada
GRANT USAGE ON SCHEMA public TO bot;
GRANT SELECT ON pessoas, categorias, safras, atividades, contas, lancamentos, vendas_cafe, vendas_outras TO bot;
GRANT INSERT ON pessoas, categorias, safras, lancamentos, vendas_cafe, vendas_outras TO bot;
GRANT UPDATE (status) ON lancamentos TO bot;
GRANT UPDATE (ativo) ON categorias TO bot;
GRANT UPDATE (whatsapp, ativo, recebe_cafe, pode_consultar) ON pessoas TO bot;
GRANT SELECT, INSERT, UPDATE ON bot_mensagens, bot_rascunhos TO bot;
GRANT SELECT, INSERT ON bot_log TO bot;
GRANT SELECT ON sistema_estado, vw_cotacao_cafe, vw_cotacao_outras, vw_lancamentos, vw_a_vencer, vw_meeiro TO bot;
GRANT SELECT, INSERT ON meeiros, meeiro_cacau, compras TO bot;
GRANT UPDATE (nome, ativo) ON meeiros TO bot;
GRANT UPDATE (status) ON meeiro_cacau TO bot;
GRANT SELECT, INSERT ON emprestimos, emprestimo_pagamentos TO bot;
GRANT UPDATE (status) ON emprestimos, emprestimo_pagamentos TO bot;
GRANT SELECT, INSERT, UPDATE ON cotacao_cafe, cotacao_outras, bot_config TO bot;
GRANT SELECT, INSERT ON cotacao_envios, cotacao_rodadas TO bot;
GRANT SELECT, INSERT ON painel_retratos TO bot;
GRANT UPDATE (cancelado_em, aparelhos) ON painel_retratos TO bot;
GRANT EXECUTE ON FUNCTION fn_apagar_retratos() TO bot;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO bot;

-- quem administra: nome e numero vem do .env (ADMIN_NOME e ADMIN_NUMERO), nunca daqui
INSERT INTO pessoas (nome, whatsapp, admin) VALUES (:'admin_nome', :'admin_numero', true)
    ON CONFLICT (whatsapp) DO UPDATE SET admin = true, ativo = true;
-- "Casa" recebe os gastos da casa da familia (mercado, farmacia...), separados do custo da fazenda
INSERT INTO pessoas (nome) SELECT 'Casa' WHERE NOT EXISTS (SELECT 1 FROM pessoas WHERE nome = 'Casa');
COMMIT;
