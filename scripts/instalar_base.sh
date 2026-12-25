#!/bin/bash
# Prepara um PC novo: Docker, firewall, Postgres, Metabase e backup diario. Pode rodar mais de uma vez.
# Uso: bash scripts/instalar_base.sh   (depois: bash scripts/instalar_bot.sh)
set -euo pipefail
trap 'echo; echo "### PAROU COM ERRO na linha $LINENO. Mande print desta tela."' ERR
[ "$(id -u)" -ne 0 ] || { echo "Rode sem sudo: bash scripts/instalar_base.sh"; exit 1; }

DIR="$HOME/fazenda"
REPO=$(cd "$(dirname "$0")/.." && pwd)
passo() { echo; echo "=== $* ==="; }

passo "1/7 Ajustes do sistema (fuso horario e IPv4)"
sudo timedatectl set-timezone America/Sao_Paulo
echo 'Acquire::ForceIPv4 "true";' | sudo tee /etc/apt/apt.conf.d/99force-ipv4 >/dev/null
sudo touch /etc/gai.conf
grep -q '^precedence ::ffff:0:0/96' /etc/gai.conf || echo 'precedence ::ffff:0:0/96 100' | sudo tee -a /etc/gai.conf >/dev/null

passo "2/7 Instalando o Docker"
sudo apt-get update
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y docker.io docker-compose-v2 ufw openssl curl
sudo systemctl enable --now docker

passo "3/7 Firewall (libera so a rede local e o Tailscale)"
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow in on tailscale0
sudo ufw allow from "$(ip -4 route | awk '!/default/ && /src/ && !/docker|br-|tailscale/ {print $1; exit}')" to any port 22 proto tcp
sudo ufw --force enable

passo "4/7 Criando os arquivos em $DIR"
mkdir -p "$DIR/init" "$DIR/backups" "$DIR/comprovantes"
if [ ! -f "$DIR/.env" ]; then
  ( umask 077
    { echo "POSTGRES_PASSWORD=$(openssl rand -hex 16)"
      echo "METABASE_DB_PASSWORD=$(openssl rand -hex 16)"
      echo "LEITURA_PASSWORD=$(openssl rand -hex 8)"; } > "$DIR/.env" )
fi

cp "$REPO/docker-compose.yml" "$DIR/"

cp "$REPO"/banco/0[123]_* "$DIR/init/"

chmod 755 "$DIR/init"
chmod 644 "$DIR/init/"*

passo "5/7 Baixando e ligando o banco e o Metabase (pode demorar)"
cd "$DIR"
sudo docker compose pull
sudo docker compose up -d

passo "6/7 Backup automatico todo dia as 3h (guarda 30 dias)"
cp "$REPO/scripts/backup.sh" "$DIR/backup.sh"
chmod 755 "$DIR/backup.sh"
echo "0 3 * * * root $DIR/backup.sh >> $DIR/backups/backup.log 2>&1" | sudo tee /etc/cron.d/fazenda-backup >/dev/null
sudo "$DIR/backup.sh" </dev/null

passo "7/7 Esperando o Metabase abrir (ate 5 minutos)"
OK=nao
for _ in $(seq 60); do
  if curl -fs http://127.0.0.1:3000/api/health >/dev/null 2>&1; then OK=sim; break; fi
  sleep 5; printf .
done
echo
TABELAS=$(sudo docker compose exec -T postgres psql -U postgres -d fazenda -Atc "SELECT count(*) FROM categorias" </dev/null)
echo "Categorias no banco: $TABELAS"
echo "Metabase respondendo: $OK"
echo
echo "PRONTO. Agora digite:  sudo tailscale serve --bg --http=3000 3000"
