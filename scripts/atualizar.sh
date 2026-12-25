#!/bin/bash
# Atualiza o bot com o que esta no GitHub, ou volta para uma versao antiga.
#   bash scripts/atualizar.sh          pega a versao mais nova
#   bash scripts/atualizar.sh v1.1     volta o bot para a versao v1.1
#   bash scripts/atualizar.sh versoes  lista as versoes
set -Eeuo pipefail
trap 'echo; echo "### PAROU COM ERRO na linha $LINENO. O bot que estava rodando continua no ar. Mande print."' ERR
cd "$(dirname "$0")/.."
# cada versao e um commit que comeca com "vX.Y:"
versoes() { git log origin/main --format='%s  (%ad)' --date=format:%d/%m/%Y | grep -E '^v[0-9]+\.[0-9]+: '; }
git fetch -q origin
[ -z "$(git status --porcelain)" ] || { echo "Alguem mudou arquivos aqui no PC, fora do repositorio:"; git status --short; echo "Nao atualizei nada."; exit 1; }
if [ "${1:-}" = versoes ]; then versoes; exit 0; fi
git merge -q --ff-only origin/main
if [ -n "${1:-}" ]; then
  ALVO=$(git log origin/main --format='%H %s' | awk -v v="$1:" '$2 == v && !a { print $1; a=1 }')
  [ -n "$ALVO" ] || { echo "Nao existe a versao $1. As que existem:"; versoes; exit 1; }
  export BOT_ORIGEM; BOT_ORIGEM=$(mktemp -d)/bot
  git archive "$ALVO" bot | tar -x -C "$(dirname "$BOT_ORIGEM")"
  echo "Voltando o bot para $1. Os lancamentos do banco nao mudam."
else
  echo "Versao: $(versoes | head -1 || true)"
fi
bash scripts/instalar_bot.sh atualizar
