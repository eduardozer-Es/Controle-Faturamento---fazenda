#!/bin/bash
# Copia de seguranca. Roda sozinha todo dia as 3h (/etc/cron.d/fazenda-backup).
#  - neste PC: o banco inteiro, guardado por 30 dias
#  - no Google Drive, se ligar_drive.sh ja rodou: o banco (90 dias) e todas as fotos, com senha
# "backup.sh so-local" faz so a parte deste PC.
set -Eeuo pipefail
cd "$(dirname "$0")"
umask 077
D=$(date +%F_%H%M)
# anota no banco o que deu certo ou errado; o bot avisa quem administra se o backup parar
anota() { docker compose exec -T postgres psql -q -U postgres -d fazenda -v c="$1" -v v="$2" >/dev/null 2>&1 <<< \
  "INSERT INTO sistema_estado (chave, valor, quando) VALUES (:'c', :'v', now()) ON CONFLICT (chave) DO UPDATE SET valor=excluded.valor, quando=now();" || true; }

for b in fazenda metabase; do
  docker compose exec -T postgres pg_dump -U postgres -Fc "$b" </dev/null > "backups/$b-$D.parcial"
  mv "backups/$b-$D.parcial" "backups/$b-$D.dump"
done
find backups -name '*.dump' -mtime +30 -delete
anota backup_pc "$D"

if [ -f rclone.conf ] && [ "${1:-}" != so-local ]; then
  drive() { timeout 4h rclone --config "$PWD/rclone.conf" --bind 0.0.0.0 --retries 5 --log-level NOTICE "$@"; }
  # manda tudo que ainda nao esta la: se faltou internet ontem, hoje ele compensa
  if drive copy backups cofre:banco --include '*.dump' && drive copy comprovantes cofre:comprovantes; then
    anota backup_drive "$D"
    drive delete cofre:banco --min-age 90d || true
  else
    anota backup_erro "nao consegui mandar para o Drive em $D"
    echo "$(date '+%F %T') ERRO: nao consegui mandar para o Google Drive"; exit 1
  fi
fi
