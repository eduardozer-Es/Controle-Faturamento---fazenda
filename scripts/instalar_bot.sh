#!/bin/bash
# Instala o bot do WhatsApp. Pode rodar mais de uma vez. Precisa do instalar_base.sh antes.
# Uso:  bash scripts/instalar_bot.sh          instala tudo
#       bash scripts/instalar_bot.sh ligar      repete so a parte do endereco publico e da Meta
#       bash scripts/instalar_bot.sh atualizar  troca so o programa do bot, sem pedir as chaves
set -Eeuo pipefail
trap 'echo; echo "### PAROU COM ERRO na linha $LINENO. Mande print desta tela."' ERR
[ "$(id -u)" -ne 0 ] || { echo "Rode sem sudo: bash scripts/instalar_bot.sh"; exit 1; }

DIR="$HOME/fazenda"
REPO=$(cd "$(dirname "$0")/.." && pwd)
BOT_ORIGEM=${BOT_ORIGEM:-$REPO/bot}   # atualizar.sh muda isto quando volta para uma versao antiga
[ -f "$REPO/scripts/config.sh" ] || { echo "Copie scripts/config.exemplo.sh para scripts/config.sh e preencha."; exit 1; }
. "$REPO/scripts/config.sh"
[ -f "$DIR/docker-compose.yml" ] || { echo "Rode no servidor, depois do instalar_base.sh."; exit 1; }
cd "$DIR"
passo() { echo; echo "=== $* ==="; }
le()    { grep -m1 "^$1=" .env | cut -d= -f2- || true; }
grava() { ( umask 077; { grep -v "^$1=" .env || true; echo "$1=$2"; } > .env.novo ); mv .env.novo .env; }

# pede NOME "texto" "regra": le escondido, tira espacos e conserta quando cola repetido
pede() {
  local atual v n k p rep
  atual=$(le "$1")
  while :; do
    echo; echo "$2"
    [ -z "$atual" ] || echo "(ja tem uma guardada: aperte so Enter para manter)"
    read -rsp "Cole com o botao direito e aperte Enter (nada aparece na tela): " v; echo
    v=$(printf %s "$v" | tr -d '[:space:]')
    if [ -z "$v" ] && [ -n "$atual" ]; then echo "Mantida."; return 0; fi
    for k in 4 3 2; do
      n=${#v}
      if [ "$n" -gt 0 ] && [ $((n % k)) -eq 0 ]; then
        p=${v:0:$((n / k))}; rep=$(printf "%.0s$p" $(seq $k))
        [ "$rep" != "$v" ] || { v=$p; echo "(colou $k vezes, usei uma so)"; }
      fi
    done
    if [[ $v =~ $3 ]]; then echo "Recebi ${#v} caracteres. Formato certo."; grava "$1" "$v"; return 0; fi
    echo "Nao parece certo (recebi ${#v} caracteres). $4"
  done
}
# api TOKEN argumentos-do-curl: chama a Meta sem mostrar o token
api() { local t=$1; shift; printf 'header = "Authorization: Bearer %s"\n' "$t" | curl -4 -sS -m 40 --config - "$@"; }
campo() { python3 -I -c 'import sys,json
try: d=json.load(sys.stdin)
except Exception: d={}
for k in sys.argv[1].split("."): d=d.get(k,"") if isinstance(d,dict) else ""
print(d)' "$1"; }

if [ "${1:-}" != ligar ]; then

if [ "${1:-}" = atualizar ] && [ -n "$(le IA_CHAVE)" ] && [ -n "$(le META_APP_SECRET)" ] && [ -n "$(le WHATSAPP_TOKEN)" ]; then
  echo "Atualizando o bot. As chaves continuam as mesmas."
else
passo "1/6 Chaves (ficam so neste PC)"
[ -n "$(le BOT_DB_PASSWORD)" ] || grava BOT_DB_PASSWORD "$(openssl rand -hex 16)"
[ -n "$(le WEBHOOK_SENHA)" ]   || grava WEBHOOK_SENHA "$(openssl rand -hex 16)"
grava BOT_USUARIO "$(id -u):$(id -g)"
grava WHATSAPP_NUMERO_ID "$NUMERO_ID"
for v in IA_URL IA_MODELO IA_CABECALHO IA_EMPRESA; do grava $v "${!v}"; done
while :; do
  pede IA_CHAVE "CHAVE DA API DE IA" '^[A-Za-z0-9._-]{20,}$' "Copie a chave inteira."
  R=$(printf 'header = "x-api-key: %s"\n' "$(le IA_CHAVE)" | curl -4 -sS -m 40 --config - -o /dev/null -w '%{http_code}' \
      ${IA_CABECALHO:+-H "$IA_CABECALHO"} "$IA_URL/v1/models/$IA_MODELO")
  [ "$R" != 200 ] || { echo "OK: a API de IA aceitou a chave."; break; }
  echo "A API de IA NAO aceitou esta chave (codigo $R). Cole de novo."; grava IA_CHAVE ""
done
while :; do
  pede META_APP_SECRET "CHAVE SECRETA DO APP da Meta (32 letras e numeros)" '^[0-9a-f]{32}$' "Sao 32 caracteres, em Configuracoes do app > Basico."
  R=$(api "$APP_ID|$(le META_APP_SECRET)" "$GRAPH/$APP_ID?fields=name")
  [ "$(campo id <<<"$R")" != "$APP_ID" ] || { echo "OK: app $(campo name <<<"$R")."; break; }
  echo "A Meta NAO aceitou: $(campo error.message <<<"$R")"; grava META_APP_SECRET ""
done
while :; do
  pede WHATSAPP_TOKEN "TOKEN DEFINITIVO do WhatsApp (comeca com EAA)" '^EAA[A-Za-z0-9]{60,}$' "Ele comeca com EAA."
  T=$(le WHATSAPP_TOKEN)
  R=$(printf 'data-urlencode = "input_token=%s"\n' "$T" | { cat; printf 'header = "Authorization: Bearer %s"\n' "$APP_ID|$(le META_APP_SECRET)"; } \
      | curl -4 -sS -m 40 --get --config - "$GRAPH/debug_token")
  N=$(api "$T" "$GRAPH/$NUMERO_ID?fields=display_phone_number")
  if [ "$(campo data.is_valid <<<"$R")" = True ] && [ -n "$(campo display_phone_number <<<"$N")" ]; then
    echo "OK: numero $(campo display_phone_number <<<"$N")."
    V=$(campo data.expires_at <<<"$R")
    if [ "$V" = 0 ]; then echo "OK: este token nao vence."
    else echo "ATENCAO: este token vence em $(date -d "@$V" '+%d/%m/%Y %H:%M'). Serve para testar, mas depois troque pelo definitivo."; fi
    break
  fi
  echo "A Meta NAO aceitou este token: $(campo error.message <<<"$N")"; grava WHATSAPP_TOKEN ""
done

fi

passo "2/6 Copia de seguranca antes de mexer"
cp "$REPO/scripts/backup.sh" "$DIR/backup.sh"; chmod 755 "$DIR/backup.sh"
sudo "$DIR/backup.sh" so-local </dev/null
echo "Feita."

passo "3/6 Preparando o banco"
mkdir -p bot comprovantes modelos
cp "$BOT_ORIGEM"/{app.py,Dockerfile,requirements.txt} bot/
cp "$BOT_ORIGEM"/*.ogg bot/ 2>/dev/null || true   # versoes antigas nao tem
cp "$REPO/docker-compose.override.yml" .
mkdir -p wifi; cp "$REPO/wifi/nginx.conf" wifi/
if [ -z "$(le ADMIN_NUMERO)" ]; then   # primeira vez: usa o administrador que ja existe no banco, ou pergunta
  ADM=$(sudo docker exec -i fazenda-postgres-1 psql -U postgres -d fazenda -Atc "SELECT nome || '|' || whatsapp FROM pessoas WHERE admin AND ativo AND whatsapp IS NOT NULL ORDER BY id LIMIT 1" </dev/null)
  if [ -z "$ADM" ]; then
    read -rp "Nome de quem administra o sistema: " A; read -rp "WhatsApp com DDD (ex.: 27999998888): " B
    B=${B//[!0-9]/}; [ ${#B} -gt 11 ] || B=55$B; ADM="$A|$B"
  fi
  grava ADMIN_NOME "$(cut -d'|' -f1 <<<"$ADM" | tr -d "'\\\\")"; grava ADMIN_NUMERO "$(cut -d'|' -f2 <<<"$ADM" | tr -dc 0-9)"
fi
SAIDA=$( { echo "\\set senha '$(le BOT_DB_PASSWORD)'"; echo "\\set admin_nome '$(le ADMIN_NOME)'"
    echo "\\set admin_numero '$(le ADMIN_NUMERO)'"; cat "$REPO/banco/04_bot.sql"; echo "ALTER ROLE bot PASSWORD :'senha';"; } \
  | sudo docker exec -i fazenda-postgres-1 psql -q -v ON_ERROR_STOP=1 -U postgres -d fazenda 2>&1 ) \
  || { echo "$SAIDA" | grep -v NOTICE; echo "O banco nao aceitou a atualizacao. Mande print desta tela."; exit 1; }
CONTA=$(sudo docker exec -i fazenda-postgres-1 psql -U postgres -d fazenda -Atc "SELECT count(*) FROM categorias WHERE ativo" </dev/null)
QUEM=$(sudo docker exec -i fazenda-postgres-1 psql -U postgres -d fazenda -Atc "SELECT nome FROM pessoas WHERE admin AND ativo" </dev/null)
echo "OK: $CONTA categorias. Administrador: $QUEM"

passo "4/6 Montando e ligando o bot (pode demorar alguns minutos)"
sudo docker compose up -d --build bot </dev/null
for _ in $(seq 30); do curl -fs http://127.0.0.1:8000/saude >/dev/null 2>&1 && break; sleep 2; printf .; done; echo
if [ "$(curl -fs http://127.0.0.1:8000/saude || true)" != ok ]; then
  echo "O bot nao ligou. Mande print do que aparece abaixo:"; sudo docker compose logs --tail 25 bot </dev/null; exit 1
fi
echo "OK: bot ligado. Fazendo uma leitura de teste com a IA..."; echo
sudo docker compose exec -T bot python app.py teste </dev/null || echo "A leitura de teste falhou. Mande print desta tela."
if [ "${1:-}" = atualizar ]; then echo; echo "PRONTO. Bot atualizado."; exit 0; fi

fi

passo "5/6 Endereco publico (Tailscale Funnel)"
echo "Se aparecer um link https://login.tailscale.com/..., abra no navegador e autorize. Depois volte aqui."
sudo tailscale funnel --bg --https=443 8000 </dev/null
CASA=$(tailscale status --json | campo Self.DNSName); CASA=${CASA%.}
URL="https://$CASA"
echo; echo "Esperando $URL abrir na internet (pode levar ate 10 minutos)"
ABRIU=nao
for _ in $(seq 60); do
  if [ "$(curl -4 -fs -m 10 --doh-url https://1.1.1.1/dns-query "$URL/saude" 2>/dev/null || true)" = ok ]; then ABRIU=sim; break; fi
  sleep 10; printf .
done; echo
if [ "$ABRIU" = nao ]; then
  echo "Ainda nao abriu. Espere uns minutos e digite:  bash scripts/instalar_bot.sh ligar"; exit 0
fi
echo "OK: endereco no ar."

passo "6/6 Avisando a Meta para onde mandar as mensagens"
SENHA=$(le WEBHOOK_SENHA)
R1=$(api "$APP_ID|$(le META_APP_SECRET)" -X POST "$GRAPH/$APP_ID/subscriptions" --data-urlencode "object=whatsapp_business_account" \
     --data-urlencode "callback_url=$URL/webhook" --data-urlencode "fields=messages" --data-urlencode "verify_token=$SENHA")
R2=$(api "$(le WHATSAPP_TOKEN)" -X POST "$GRAPH/$CONTA_ID/subscribed_apps")
if [ "$(campo success <<<"$R1")" = True ]; then echo "OK: endereco cadastrado na Meta."
else
  echo "A Meta nao aceitou o cadastro automatico: $(campo error.message <<<"$R1")"
  echo "Faca na mao em Etapa 2 > Configurar webhooks:"
  echo "   URL de callback:  $URL/webhook"
  echo "   Verificar token:  $SENHA"
fi
if [ "$(campo success <<<"$R2")" = True ]; then echo "OK: mensagens do numero ligadas ao app."
else echo "Nao liguei as mensagens: $(campo error.message <<<"$R2"). Ligue a chave 'Assinar webhooks' na Etapa 2."; fi

echo
echo "PRONTO. Falta so publicar o app na Meta. Endereco da politica de privacidade:"
echo "   $URL/privacidade"
