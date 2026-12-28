#!/bin/bash
# Testa o bot com um banco temporario e com a IA e o WhatsApp de mentira. Nao toca em nada de verdade.
# Precisa de Postgres 16+ instalado e:  pip install -r bot/requirements.txt
# Roda como root (o Postgres temporario usa o usuario postgres).
set -euo pipefail
export TZ=America/Sao_Paulo   # o bot usa a hora da fazenda: sem isto, depois das 21h um servidor em UTC ja esta no dia seguinte
cd "$(dirname "$0")/.."
B=$(ls -d /usr/lib/postgresql/*/bin | tail -1); T=$(mktemp -d /tmp/pgbot.XXXX); chown postgres "$T"
trap 'su postgres -c "$B/pg_ctl -m immediate -D $T/d stop" >/dev/null 2>&1 || true' EXIT
su postgres -c "$B/initdb -D $T/d -A trust -U postgres >/dev/null && $B/pg_ctl -w -D $T/d -o '-p 5544 -k $T -c listen_addresses=127.0.0.1' -l $T/log start >/dev/null"
P="psql -q -v ON_ERROR_STOP=1 -v admin_nome=Ana -v admin_numero=5527999990001 -h 127.0.0.1 -p 5544 -U postgres"
$P -c "CREATE DATABASE fazenda" -c "CREATE ROLE leitura LOGIN"
for f in 01_schema 03_atividades 04_bot 04_bot; do $P -d fazenda -f "banco/$f.sql" 2>&1 | grep -v NOTICE || true; done
python3 testes/testar.py | tee "$T/resultado"
grep -q '^0 falhas' "$T/resultado"
