# Controle de Faturamento da Fazenda

Controle financeiro de uma fazenda familiar pelo WhatsApp. A pessoa manda a foto do comprovante ou escreve "paguei 350 de diesel no pix"; uma IA lê e organiza os dados; o bot mostra o que entendeu e **só salva depois da confirmação**. Os resultados aparecem em um painel por atividade (café, cacau e gado), por categoria e por pessoa.

Está instalado em uma fazenda de verdade, em um PC simples dentro da propriedade, em fase de teste com a família. Os nomes, valores e imagens daqui são inventados.

![Três conversas com o bot: foto de comprovante, venda corrigida por texto e aviso de lançamento repetido](docs/conversa.png)
<sub>Ilustração das conversas, com os textos que o bot envia.</sub>

## O problema

Quem está na lavoura não vai abrir uma planilha para anotar um gasto. A entrada de dados tinha que ser onde todo mundo já está: o WhatsApp. E, como é dinheiro da família, precisava ficar claro **quem lançou, corrigiu ou apagou** cada coisa.

## Como funciona

```mermaid
flowchart LR
    P([Pessoa]) <-->|foto ou texto| W[WhatsApp Cloud API]
    W -->|webhook assinado| T[Tailscale Funnel]
    T --> B[Bot em Python]
    B <-->|leitura estruturada| C[Modelo de IA com visão]
    B --> D[(PostgreSQL)]
    D --> M[Metabase]
    M --> L([Painel no Wi-Fi, só leitura])
```

![Painel com resumo, evolução mensal, gastos por categoria, resultado por atividade e retiradas](docs/painel.png)
<sub>Reprodução do painel com os dados de <code>demo/dados_inventados.sql</code>. O real é montado no Metabase por <code>painel/montar_painel.py</code>.</sub>

## Decisões que fizeram diferença

- **Nada entra sem confirmação.** A IA preenche um rascunho; quem grava é a pessoa, tocando no botão. Um erro de leitura vira uma correção de uma linha, não um número errado no relatório.
- **A IA não escreve no banco.** Ela devolve JSON em um esquema fechado, e o código confere cada campo: valor, data, categoria e se quantidade × preço bate com o total. O texto dentro das fotos é tratado como dado, nunca como instrução.
- **Aguenta queda de luz e de internet.** Cada mensagem vai para uma fila no Postgres antes de ser processada. Se o PC desligar no meio, o bot retoma de onde parou, sem duplicar.
- **Barra repetidos em três níveis:** mesma mensagem reenviada, mesma foto (SHA-256) e lançamento parecido (valor, data e fornecedor).
- **Cada parte só faz o que precisa.** O usuário do bot no banco não consegue apagar nem alterar valores, o do painel só lê, e o registro de ações só aceita linhas novas.
- **Poucas portas abertas.** Só o bot fica público, e recusa aviso sem a assinatura HMAC da Meta. O painel abre pela VPN ou, no Wi-Fi, por uma entrada que só permite leitura.
- **Barato.** Uma mensagem de texto custa cerca de US$ 0,0004 de IA, e o servidor é um PC que já existia.

## Tecnologias

Python 3.13 (FastAPI, psycopg), PostgreSQL 17, Metabase, Docker Compose, WhatsApp Cloud API, API de LLM com visão e saída estruturada, Tailscale, nginx, rclone e Bash.

## Testes

`testes/` sobe um Postgres temporário e simula conversas inteiras contra versões de mentira do WhatsApp e da IA. São 72 verificações: correção, venda, categoria nova com aprovação, comprovante repetido, queda de luz no meio, serviço fora do ar e permissões do banco.

```bash
pip install -r bot/requirements.txt     # precisa também do PostgreSQL 16 ou mais novo
sudo env "PATH=$PATH" bash testes/testar.sh
```

## O que tem em cada pasta

| Pasta | O que é |
|---|---|
| `bot/` | O programa do bot |
| `banco/` | Tabelas, regras e visões, na ordem em que são criadas |
| `painel/` | Cria o painel no Metabase pela API |
| `scripts/` | Instalação, atualização com volta de versão e cópia de segurança |
| `wifi/` | Entrada só de leitura do painel |
| `demo/` | Um ano de lançamentos inventados |
| `testes/` | Conversas simuladas |

## Rodar no seu servidor

Precisa de um Ubuntu Server com Tailscale, um app na Meta com WhatsApp e uma chave de uma API de LLM que leia imagens e use o formato `/v1/messages`. O endereço e o modelo ficam em `scripts/config.sh`.

```bash
cp scripts/config.exemplo.sh scripts/config.sh   # preencha com os dados do seu app e da API de IA
bash scripts/instalar_base.sh                    # Docker, banco, Metabase e backup
bash scripts/instalar_bot.sh                     # pede as chaves e liga o bot
python3 painel/montar_painel.py                  # monta o painel
```

As chaves ficam só no servidor, em `~/fazenda/.env`, fora do repositório.

## Limites de hoje

- Não entende áudio; o bot sugere usar o ditado do teclado.
- Não responde perguntas como "quanto gastei de adubo?". Isso está no painel.
- A conciliação com o extrato do banco já existe no Postgres, mas ainda não tem importação automática.
