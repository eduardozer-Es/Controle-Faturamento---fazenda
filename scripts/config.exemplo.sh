# Copie para scripts/config.sh e preencha com os numeros do SEU app na Meta (developers.facebook.com).
APP_ID=000000000000000        # ID do aplicativo
NUMERO_ID=000000000000000     # identificacao do numero de telefone
CONTA_ID=000000000000000      # identificacao da conta do WhatsApp Business
GRAPH=https://graph.facebook.com/v24.0

# Servico de IA que le as mensagens e as fotos. Precisa aceitar imagem, saida em JSON com esquema
# e o formato /v1/messages. Os valores estao na documentacao do servico que voce escolher.
IA_URL=https://endereco-da-api
IA_MODELO=nome-do-modelo
IA_CABECALHO=""               # cabecalho de versao, se a API exigir.  Ex.: "nome-do-cabecalho: valor"
IA_EMPRESA="nome da empresa"  # aparece na pagina de privacidade do bot
