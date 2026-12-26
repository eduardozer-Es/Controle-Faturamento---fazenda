#!/bin/bash
# Roda sozinho a cada 5 minutos (/etc/cron.d/fazenda-aviso). Quem liga e o ligar_aviso.sh.
# Se o bot e o banco respondem, da um sinal de vida ao Healthchecks.io. Se a luz, a internet, este PC,
# o bot ou o banco pararem, o sinal nao sai, e e o site que avisa. Nenhum dado da fazenda vai junto.
set -euo pipefail
LINK=$(cat "$HOME/fazenda/aviso.link")
[ "$(curl -fs -m 20 http://127.0.0.1:8000/saude || true)" = ok ] || { echo "O bot ou o banco nao esta respondendo. Nao dei o sinal."; exit 1; }
R=$(curl -4 -fsS -m 10 --retry 3 --retry-delay 5 --retry-all-errors "$LINK") || { echo "Nao consegui falar com o Healthchecks.io."; exit 1; }
[ "$R" = OK ] || { echo "O Healthchecks.io respondeu: $R"; exit 1; }
echo "OK: sinal de vida entregue."
