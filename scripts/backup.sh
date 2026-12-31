#!/bin/bash
# Copia de seguranca. Roda sozinha todo dia as 3h (/etc/cron.d/fazenda-backup).
#  - neste PC: o banco inteiro, guardado por 30 dias
#  - no Google Drive, se ligar_drive.sh ja rodou: o banco (90 dias) e todas as fotos, com senha
# "backup.sh so-local" faz so a parte deste PC. "conferir" e "trazer PASTA" so leem o que ja esta no Drive.
set -Eeuo pipefail
cd "$(dirname "$0")"
umask 077
D=$(date +%F_%H%M)
# anota no banco o que deu certo ou errado; o bot avisa quem administra se o backup parar
anota() { docker compose exec -T postgres psql -q -U postgres -d fazenda -v c="$1" -v v="$2" >/dev/null 2>&1 <<< \
  "INSERT INTO sistema_estado (chave, valor, quando) VALUES (:'c', :'v', now()) ON CONFLICT (chave) DO UPDATE SET valor=excluded.valor, quando=now();" || true; }

if [ "${1:-}" != conferir ] && [ "${1:-}" != trazer ]; then
  for b in fazenda metabase; do
    docker compose exec -T postgres pg_dump -U postgres -Fc "$b" </dev/null > "backups/$b-$D.parcial"
    mv "backups/$b-$D.parcial" "backups/$b-$D.dump"
  done
  find backups -name '*.dump' -mtime +30 -delete
  anota backup_pc "$D"
fi

# --- Google Drive, pelo Duplicati: ele tranca com a senha AQUI e so depois manda ---
[ -f drive.conf ] && [ "${1:-}" != so-local ] || exit 0
mkdir -p duplicati/tmp
exec 9>duplicati/.trava
flock -n 9 || { echo "Outra copia ainda esta em andamento. Esperando ela terminar..."; flock 9; }

# a senha e a chave do Google ficam so no drive.conf, que so o root le
# USAGEREPORTER=none: o Duplicati nao manda estatistica de uso para o site dele
dup() {
  local acao=$1; shift
  HOME="$PWD/duplicati" DOTNET_SYSTEM_GLOBALIZATION_INVARIANT=1 DOTNET_SYSTEM_NET_DISABLEIPV6=1 USAGEREPORTER_Duplicati_LEVEL=none \
    timeout 4h "${DUPLICATI:-/opt/duplicati/duplicati-cli}" "$acao" destino "$@" --parameters-file="$PWD/drive.conf" \
    --dbpath="$PWD/duplicati/drive.sqlite" --tempdir="$PWD/duplicati/tmp" --server-datafolder="$PWD/duplicati" \
    --dblock-size=20MB --number-of-retries=5 --retry-delay=20s </dev/null > duplicati/ultimo.log 2>&1
}
# vai devagar (2 Mbps) para nao ocupar a internet da fazenda, que e a mesma do bot
manda() {
  local c=0
  dup backup "$PWD/backups" "$PWD/comprovantes" --exclude='*.log' --exclude='*.parcial' --keep-time=90D --throttle-upload=256KB || c=$?
  [ "$c" -le 2 ]   # 0 = certo, 1 = nada novo, 2 = certo, com aviso
}
# o que esta no Drive nao bate com a lista guardada aqui (PC novo, disco trocado): refaz a lista, sem apagar nada la
refaz_lista() {
  grep -q 'ErrorID: .*RemoteFiles' duplicati/ultimo.log || return 1
  if grep -q 'ErrorID: ExtraRemoteFiles' duplicati/ultimo.log && [ -f duplicati/drive.sqlite ]; then mv duplicati/drive.sqlite duplicati/drive.sqlite.velho; fi
  dup repair --rebuild-missing-dblock-files=true
}
# alguem apagou arquivos do backup la no Drive, e o conteudo nao existe mais aqui: tira da lista o que se perdeu e segue
tira_perdidos() {
  grep -qE 'ErrorID: (Missing|DatabaseIsBroken)' duplicati/ultimo.log || return 1
  dup purge-broken-files
}

case "${1:-}" in
conferir)   # baixa a ultima copia so com o que esta no Drive e compara byte a byte com a daqui
  ULTIMO=$(ls -t backups/fazenda-*.dump | head -1)
  T=$(mktemp -d "$PWD/duplicati/conferir.XXXXXX"); trap 'rm -rf "$T"' EXIT
  dup restore "*$(basename "$ULTIMO")" --no-local-db=true --restore-path="$T" || true
  cmp -s "$ULTIMO" "$(find "$T" -name "$(basename "$ULTIMO")" | head -1)" || { echo "ATENCAO: a copia do Drive NAO bateu com a daqui."; exit 1; }
  echo "OK: baixei a copia do Drive de volta, abri com a senha, e ela esta igual a daqui.";;
trazer)     # "backup.sh trazer PASTA": traz tudo do Drive para uma pasta (para montar um PC novo)
  c=0; dup restore '*' --no-local-db=true --restore-path="${2:?diga a pasta}" || c=$?
  [ "$c" -le 2 ] || { echo "Nao consegui trazer. O motivo:"; grep -m3 -E 'ErrorID|failed|=>' duplicati/ultimo.log; exit 1; }
  echo "OK: as copias estao em $2";;
*)
  if manda || { refaz_lista && manda; } || { tira_perdidos && manda; }; then
    anota backup_drive "$D"
  else
    anota backup_erro "nao consegui mandar para o Drive em $D"
    echo "$(date '+%F %T') ERRO: nao consegui mandar para o Google Drive"; grep -m2 -E '=>|ErrorID' duplicati/ultimo.log || tail -2 duplicati/ultimo.log; exit 1
  fi;;
esac
