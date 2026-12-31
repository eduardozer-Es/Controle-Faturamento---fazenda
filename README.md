# Controle de Faturamento da Fazenda

Controle financeiro de uma fazenda familiar pelo WhatsApp. A pessoa manda a foto do comprovante, um áudio ou escreve "paguei 350 de diesel no pix"; uma IA lê e organiza os dados; o bot mostra o que entendeu e **só salva depois da confirmação**. Os resultados aparecem em um painel por atividade (café, cacau e gado), por categoria e por pessoa. O bot também responde perguntas sobre as contas, com gráfico, manda o link de um painel que abre no celular, cuida da conta do meeiro do cacau e manda todo dia o preço do café, do cacau e do boi.

Está instalado em uma fazenda de verdade, em um PC simples dentro da propriedade, em fase de teste com a família. **As atualizações são feitas em cima das necessidades e dos pedidos de quem usa** ([veja como o projeto evoluiu](#como-o-projeto-evoluiu)). Os nomes, valores e imagens daqui são inventados.

![Três conversas com o bot: foto de comprovante, venda corrigida por texto, compra parcelada e aviso de lançamento repetido](docs/conversa.png)
<sub>Ilustração das conversas, com os textos que o bot envia.</sub>

![O painel no celular: início, um lançamento com a foto da nota, compras com quantidade e a conta do meeiro](docs/painel-celular.png)
<sub>O painel, aberto pelo link que o bot manda. Dados inventados.</sub>

## O problema

Quem está na lavoura não vai abrir uma planilha para anotar um gasto. A entrada de dados tinha que ser onde todo mundo já está: o WhatsApp. E, como é dinheiro da família, precisava ficar claro **quem lançou, corrigiu ou apagou** cada coisa.

## Como o projeto evoluiu

A primeira versão só lia comprovante e texto. Desde então, cada atualização partiu de uma necessidade do dia a dia da fazenda ou de um pedido de quem usa:

| Pedido ou necessidade | O que foi feito |
|---|---|
| Falar é mais fácil que digitar no meio da lavoura | Áudio transcrito no próprio servidor |
| Saber o preço do café todo dia, sem procurar | Coleta diária e mensagem às 11h, com um botão para receber de novo amanhã |
| "E o preço do cacau e do boi?" | Mais duas fontes, no mesmo aviso e no painel |
| Apagar um lançamento errado que não é o último | Lista para tocar em qual apagar |
| Mensagens mais fáceis de ler | Um símbolo para cada categoria, forma de pagamento e botão |
| Perguntar "quanto gastei de adubo?" sem abrir o painel | Perguntas pelo WhatsApp, por texto ou áudio |
| Compra em 3 vezes tem que cair no mês certo | Uma parcela por mês, que só entra nas contas no dia dela |
| O meeiro ficou com mais cacau do que a parte dele | Conta em quilos, com a divisão da colheita e dos gastos |
| O meeiro pega adiantamento maior que a mão de obra e acerta em cacau | Dívida em dinheiro convertida em quilos, pelo preço do dia ou pelo combinado |
| O servidor fica longe, e a luz cai | Aviso no celular quando o servidor, a internet, o bot ou o banco param |
| "Quantos sacos de adubo a gente comprou, e por quanto?" | Quantidade, unidade e preço de cada produto, lidos da mensagem ou da nota |
| Perguntar qualquer coisa, e ver o gráfico junto com o valor | Perguntas livres, comparação entre períodos e gráfico na resposta |
| Um painel bonito, que abre nos dados móveis, sem instalar nada | Página própria, por link do WhatsApp, com a foto de cada comprovante |
| Não perder as contas se o servidor queimar ou sumir | Cópia do banco e das fotos no Google Drive, trancada com senha, conferida depois de enviada |
| Preocupação com a segurança do painel | Só leitura, só para números autorizados, com o link preso ao aparelho |
| "O link fica lá para sempre?" | Validade de 30 dias, e depois a cópia das contas é apagada |
| "Peguei um empréstimo. Quanto vou pagar daqui a 1 ano e 3 meses?" | Empréstimos com juros compostos, IOF e seguro, a dívida em qualquer data, e simulação antes de pegar |
| Esquecer os comandos | `/ajuda`, que mostra a cada pessoa o que ela pode fazer |

As mudanças estão no histórico de commits, cada uma com os testes dela.

## Como funciona

```mermaid
flowchart LR
    P([Pessoa]) <-->|foto, áudio ou texto| W[WhatsApp Cloud API]
    W -->|webhook assinado| T[Tailscale Funnel]
    T --> B[Bot em Python]
    B <-->|leitura estruturada| C[Modelo de IA com visão]
    B <-->|áudio vira texto no próprio servidor| V[faster-whisper]
    S[Sites de preço] -->|café, cacau e boi, todo dia| B
    B --> D[(PostgreSQL)]
    B -->|link pelo WhatsApp| R([Painel no celular, retrato das contas])
    D --> M[Metabase]
    M --> L([Painel no Wi-Fi, só leitura])
    B -.->|sinal de vida a cada 5 min| H[Healthchecks.io]
    H -.->|aviso se parar| A([Celular de quem cuida])
```

![Três conversas com o bot: áudio transcrito, preços do dia e apagar escolhendo na lista](docs/conversa2.png)

![Três conversas com o bot: pergunta com gráfico, quantidade comprada e comparação entre meses, e a conta do meeiro](docs/conversa3.png)

![Três conversas com o bot: anotar um empréstimo, perguntar quanto vai pagar em duas datas e abater um pagamento, e simular antes de pegar](docs/conversa4.png)
<sub>Também ilustrações, com o texto que o bot monta a partir dos dados de exemplo. Preços, nomes e valores são inventados.</sub>

![O painel no computador: gastos mês a mês, preço do café, categorias, atividades, parcelas, ritmo do mês, retiradas e empréstimos](docs/painel-web.png)
<sub>O painel próprio, no computador, com os dados de exemplo. Fica em <code>bot/painel.py</code> e <code>bot/painel_web/</code>.</sub>

![Painel com resumo, evolução mensal, preços, gastos por categoria, resultado por atividade, retiradas, conta do meeiro e parcelas a vencer](docs/painel.png)
<sub>O painel interno, no Metabase. Reprodução com os dados de <code>demo/dados_inventados.sql</code>. O real é montado no Metabase por <code>painel/montar_painel.py</code>.</sub>

## Decisões que fizeram diferença

- **Nada entra sem confirmação.** A IA preenche um rascunho; quem grava é a pessoa, tocando no botão. Um erro de leitura vira uma correção de uma linha, não um número errado no relatório.
- **A IA não escreve no banco.** Ela devolve JSON em um esquema fechado, e o código confere cada campo: valor, data, categoria e se quantidade × preço bate com o total. O texto dentro das fotos é tratado como dado, nunca como instrução.
- **A IA também não faz conta.** Em uma pergunta como "com o que mais gastei este ano?", o modelo só preenche os filtros de um formulário fechado: assunto, período e pessoa. Quem soma é o PostgreSQL, com consultas prontas. A resposta mostra os filtros no título, para dar para conferir.
- **SQL gerado por IA, mas numa caixa fechada.** Quando a pergunta não cabe no formulário (média, proporção, "gastos acima de mil"), o modelo escreve um `SELECT`. Ele roda com um usuário que só lê algumas visões, em transação de só leitura, com limite de tempo e sempre desfeita no fim. Esse usuário não enxerga telefones, mensagens nem o registro de ações. O modelo recebe o nome das colunas, nunca os valores, e a resposta diz como a conta foi feita.
- **O painel é um retrato.** Cada pedido guarda as contas daquele momento e gera um link que vale 30 dias. A chave tem 256 bits, fica depois do `#`, que o navegador não envia na visita, e o banco guarda só o resumo dela. O link se prende aos aparelhos que abrirem no primeiro dia (até 3), então encaminhar depois não adianta. Tirar a permissão de alguém para os links dessa pessoa na hora. Quando o prazo acaba, a cópia guardada é apagada por uma função do banco que só alcança as vencidas, porque o bot não tem permissão para mexer nelas.
- **Aguenta queda de luz e de internet.** Cada mensagem vai para uma fila no Postgres antes de ser processada. Se o PC desligar no meio, o bot retoma de onde parou, sem duplicar.
- **Barra repetidos em três níveis:** mesma mensagem reenviada, mesma foto (SHA-256) e lançamento parecido (valor, data e fornecedor).
- **Cada parte só faz o que precisa.** O usuário do bot no banco não consegue apagar nem alterar valores, o do painel só lê, e o registro de ações só aceita linhas novas.
- **A coleta não inventa número.** O café vem do Centro do Comércio de Café de Vitória, o cacau do Mercado do Cacau e o boi do Incaper. O bot confere a data, as colunas e a faixa de valores, e grava um preço por dia, sem duplicar. Se uma página mudar de formato, ele continua mostrando o último preço dela, com a data, as outras seguem normais e o comando `/cafe` mostra o erro para quem administra.
- **Quilo é quilo, dinheiro é dinheiro.** A conta do meeiro guarda os dois separados. Só vira uma coisa na outra quando alguém pede o acerto, com o preço usado aparecendo antes de salvar.
- **Empréstimo não é faturamento.** O dinheiro que entra e o que se paga ficam fora dos gastos e das entradas, numa conta só da dívida. Nada de saldo guardado: o banco tem só o que foi combinado e o que foi pago, e a dívida é calculada na hora, para qualquer data, em `bot/emprestimo.py`. A IA lê a taxa e o prazo da mensagem; os juros quem calcula é o código, com `Decimal`.
- **Backup que não foi testado não é backup.** Todo dia às 3h o servidor guarda o banco (30 dias) e manda o banco e as fotos para o Google Drive (90 dias). As cópias são trancadas com senha antes de sair, e o acesso só enxerga os arquivos que o próprio backup criou. Ao ligar, ele baixa a cópia de volta, abre com a senha e compara byte a byte com a original. Se faltar arquivo no destino, ele se conserta na próxima vez, e se ficar mais de dois dias sem funcionar, o bot avisa quem administra.
- **Alguém de fora percebe a queda.** Um servidor desligado não consegue avisar que desligou. Por isso ele dá um sinal de vida a cada 5 minutos, e um serviço externo avisa quando o sinal para. Nenhum dado da fazenda vai no sinal.
- **O áudio não sai do servidor.** A transcrição roda localmente, em um processo separado: se o modelo travar, o bot continua respondendo. O arquivo de voz não é guardado.
- **Poucas portas abertas.** Só o bot fica público, e recusa aviso sem a assinatura HMAC da Meta. A página do painel não mostra nada sem uma chave válida, só roda o próprio script (CSP com hash) e pode ficar restrita à VPN: aí, para o resto da internet, ela responde como um endereço que não existe. O Metabase abre só pela VPN ou, no Wi-Fi, por uma entrada que só permite leitura.
- **Barato.** Uma mensagem de texto custa cerca de US$ 0,0004 de IA, e o servidor é um PC que já existia.

## Tecnologias

Python 3.13 (FastAPI, psycopg, faster-whisper), PostgreSQL 17, Metabase, Docker Compose, WhatsApp Cloud API, API de LLM com visão e saída estruturada, Tailscale, Healthchecks.io, nginx, Duplicati e Bash.

## Testes

`testes/` sobe um Postgres temporário e simula conversas inteiras contra versões de mentira do WhatsApp, da IA, do modelo de voz e dos sites de preço. São 398 verificações: correção, venda, categoria nova com aprovação, comprovante repetido, áudio, perguntas, gráficos, quantidade comprada, parcelas, conta do meeiro, empréstimos com os juros conferidos por fora, preços em feriado e fim de semana, queda de luz no meio, serviço fora do ar, permissões do banco e tentativas de abrir o painel ou ler o banco sem poder.

```bash
pip install -r bot/requirements.txt     # precisa também do PostgreSQL 16 ou mais novo
sudo env "PATH=$PATH" bash testes/testar.sh
```

## O que tem em cada pasta

| Pasta | O que é |
|---|---|
| `bot/` | O programa do bot, os gráficos (`grafico.py`), a conta dos empréstimos (`emprestimo.py`) e o painel (`painel.py` e `painel_web/`) |
| `banco/` | Tabelas, regras e visões, na ordem em que são criadas |
| `painel/` | Cria o painel no Metabase pela API |
| `scripts/` | Instalação, atualização com volta de versão, cópia de segurança e aviso de queda |
| `wifi/` | Entrada só de leitura do painel |
| `demo/` | Um ano de lançamentos, 90 dias de preços, quantidades compradas e vendidas, uma compra parcelada, a conta de um meeiro e dois empréstimos, tudo inventado |
| `testes/` | Conversas simuladas |

## Rodar no seu servidor

Precisa de um Ubuntu Server com Tailscale, um app na Meta com WhatsApp e uma chave de uma API de LLM que leia imagens e use o formato `/v1/messages`. O endereço e o modelo ficam em `scripts/config.sh`.

```bash
cp scripts/config.exemplo.sh scripts/config.sh   # preencha com os dados do seu app e da API de IA
bash scripts/instalar_base.sh                    # Docker, banco, Metabase e backup
bash scripts/instalar_bot.sh                     # pede as chaves e liga o bot
python3 painel/montar_painel.py                  # monta o painel
bash scripts/ligar_aviso.sh                      # opcional: avisa no celular se o servidor parar
bash scripts/ligar_drive.sh                      # opcional: manda a cópia de segurança para o Google Drive
```

As chaves ficam só no servidor, em `~/fazenda/.env`, fora do repositório.

## Limites de hoje

- O áudio é recente: falta medir quanto o modelo de voz acerta com a fala da família no dia a dia.
- As perguntas, as quantidades, as parcelas, a conta do meeiro, os empréstimos e o painel também são novos. Os testes usam uma IA de mentira, então falta medir quanto a de verdade acerta no uso real.
- O painel sai do ar quando a fazenda fica sem luz ou sem internet, porque roda no servidor de lá.
- A conta do meeiro só trata cacau, e uma colheita é dividida ao meio.
- Os empréstimos são só de taxa fixa: contrato que acompanha CDI, IPCA ou TR, multa e juros de atraso não entram na conta.
- A conciliação com o extrato do banco já existe no Postgres, mas ainda não tem importação automática.
