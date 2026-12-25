#!/bin/bash
# Deixa quem esta no Wi-Fi da fazenda VER o painel por um link, sem login e sem Tailscale.
#   bash scripts/ligar_wifi.sh            liga e mostra o link
#   bash scripts/ligar_wifi.sh desligar   desliga e apaga o link
set -Eeuo pipefail
trap 'echo; echo "### PAROU COM ERRO na linha $LINENO. Mande print desta tela."' ERR
[ "$(id -u)" -ne 0 ] || { echo "Rode sem sudo."; exit 1; }
REPO=$(cd "$(dirname "$0")/.." && pwd)
cd "$HOME/fazenda"
sudo -v
if [ "${1:-}" = desligar ]; then
  sudo docker compose --profile wifi rm -sf wifi </dev/null
  python3 "$REPO/painel/montar_painel.py" sem-wifi; rm -f wifi/link
  echo "PRONTO. O painel nao abre mais pelo Wi-Fi."; exit 0
fi
mkdir -p wifi; cp "$REPO/wifi/nginx.conf" wifi/; cp "$REPO/docker-compose.override.yml" .
python3 "$REPO/painel/montar_painel.py" wifi
echo; echo "=== Ligando a porta de entrada do Wi-Fi ==="
sudo docker compose --profile wifi up -d wifi </dev/null
IP=$(ip -4 route get 1.1.1.1 | grep -oP 'src \K\S+')
LINK="http://$IP/public/dashboard/$(cat wifi/link)"
for _ in $(seq 20); do
  C=$(curl -s -m 5 -o /dev/null -w '%{http_code}' "$LINK" || true); [ "$C" = 200 ] && break; sleep 2
done
[ "$C" = 200 ] || { echo "O link nao abriu (codigo $C). Mande print."; sudo docker compose logs --tail 15 wifi </dev/null; exit 1; }
D=$(curl -s -m 20 "http://$IP/api/public/dashboard/$(cat wifi/link)" | python3 -I -c 'import sys,json; print(len(json.load(sys.stdin)["dashcards"]))')
L=$(curl -s -m 5 -o /dev/null -w '%{http_code}' -X POST -H 'Content-Type: application/json' -d '{}' "http://$IP/api/session" || true)
[ "$L" = 403 ] || { echo "ATENCAO: o login devia estar bloqueado pelo Wi-Fi e nao esta (codigo $L). Desligando."; sudo docker compose --profile wifi rm -sf wifi </dev/null; exit 1; }
echo "OK: abre com $D graficos. Login e alteracoes bloqueados por essa entrada."
echo; echo "PRONTO. Mande este link para quem vai ver o painel (so abre no Wi-Fi da fazenda):"; echo; echo "   $LINK"
