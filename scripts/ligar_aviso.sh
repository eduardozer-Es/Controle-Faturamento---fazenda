#!/bin/bash
# Avisa voce no celular (Telegram, WhatsApp ou e-mail, pelo site Healthchecks.io) quando a fazenda sai do ar.
#   bash scripts/ligar_aviso.sh            pede o link do site e liga
#   bash scripts/ligar_aviso.sh testar     faz chegar um aviso de verdade agora
#   bash scripts/ligar_aviso.sh desligar   desliga
set -Eeuo pipefail
trap 'echo; echo "### PAROU COM ERRO na linha $LINENO. Mande print desta tela."' ERR
[ "$(id -u)" -ne 0 ] || { echo "Rode sem sudo."; exit 1; }
AQUI=$(cd "$(dirname "$0")" && pwd)
ARQ="$HOME/fazenda/aviso.link"; AGENDA=/etc/cron.d/fazenda-aviso
sinal() { env -i HOME="$HOME" PATH="${PATH_DO_AVISO:-/usr/bin:/bin}" bash "$AQUI/estou_vivo.sh"; }   # do jeito que o agendador roda

case "${1:-}" in
desligar)
  sudo rm -f "$AGENDA"; rm -f "$ARQ"
  echo "PRONTO. Este PC parou de dar sinal. No site, pause ou apague o check, senao ele avisa que a fazenda caiu."; exit 0;;
testar)
  [ -s "$ARQ" ] || { echo "O aviso ainda nao foi ligado. Rode antes: bash scripts/ligar_aviso.sh"; exit 1; }
  curl -4 -fsS -m 20 "$(cat "$ARQ")/fail" >/dev/null
  echo "Mandei um aviso de queda de mentira. Deve chegar em um ou dois minutos."
  echo "Em ate 5 minutos chega outro, dizendo que voltou."; exit 0;;
"") ;;
*) echo "Nao conheco '$1'. Use: testar ou desligar."; exit 1;;
esac

echo "Cole o link do Healthchecks.io (comeca com https://hc-ping.com/) e aperte Enter:"
while read -r LINK; do
  LINK=$(tr -d '[:space:]' <<<"$LINK"); LINK=${LINK%/}
  if [[ $LINK =~ ^https://hc-ping\.com/[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$ ]] ||
     [[ $LINK =~ ^https://hc-ping\.com/[A-Za-z0-9_-]{22}/[a-z0-9_-]+$ ]]; then break; fi
  echo "Esse link nao parece o certo. No site, abra o check e copie o que comeca com https://hc-ping.com/ . Cole de novo:"
  LINK=
done
[ -n "${LINK:-}" ] || { echo "Nao recebi o link. Nada mudou."; exit 1; }
VELHO=$(cat "$ARQ" 2>/dev/null || true)
( umask 077; printf '%s\n' "$LINK" > "$ARQ" )
if ! sinal; then
  if [ -n "$VELHO" ]; then printf '%s\n' "$VELHO" > "$ARQ"; else rm -f "$ARQ"; fi
  echo "Nao liguei o aviso. Mande print desta tela."; exit 1
fi
printf '%s\n' "*/5 * * * * $(id -un) $AQUI/estou_vivo.sh >/dev/null 2>&1" | sudo tee "$AGENDA" >/dev/null
sudo chmod 644 "$AGENDA"
systemctl is-active -q cron || { echo "ATENCAO: o agendador (cron) esta parado. Mande print."; exit 1; }
echo
echo "PRONTO. Este PC da sinal a cada 5 minutos."
echo "No site, confira: Period = 5 minutes e Grace Time = 10 minutes. Assim o aviso chega uns 15 minutos depois da queda."
echo "Para ver o aviso chegando:  bash ~/projeto-faturamento/scripts/ligar_aviso.sh testar"
