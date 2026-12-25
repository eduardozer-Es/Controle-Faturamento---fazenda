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

-- O bot le e insere, mas nao apaga nada
GRANT USAGE ON SCHEMA public TO bot;
GRANT SELECT ON pessoas, categorias, safras, atividades, contas, lancamentos, vendas_cafe, vendas_outras TO bot;
GRANT INSERT ON pessoas, categorias, safras, lancamentos, vendas_cafe, vendas_outras TO bot;
GRANT UPDATE (status) ON lancamentos TO bot;
GRANT UPDATE (ativo) ON categorias TO bot;
GRANT UPDATE (whatsapp, ativo) ON pessoas TO bot;
GRANT SELECT, INSERT, UPDATE ON bot_mensagens, bot_rascunhos TO bot;
GRANT SELECT, INSERT ON bot_log TO bot;
GRANT SELECT ON sistema_estado TO bot;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO bot;

-- quem administra: nome e numero vem do .env (ADMIN_NOME e ADMIN_NUMERO), nunca daqui
INSERT INTO pessoas (nome, whatsapp, admin) VALUES (:'admin_nome', :'admin_numero', true)
    ON CONFLICT (whatsapp) DO UPDATE SET admin = true, ativo = true;
-- "Casa" recebe os gastos da casa da familia (mercado, farmacia...), separados do custo da fazenda
INSERT INTO pessoas (nome) SELECT 'Casa' WHERE NOT EXISTS (SELECT 1 FROM pessoas WHERE nome = 'Casa');
COMMIT;
