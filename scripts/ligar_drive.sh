#!/bin/bash
# Liga a copia de seguranca ao Google Drive, pelo Duplicati. Nao precisa criar nada no Google.
#   bash scripts/ligar_drive.sh             liga (rode uma vez)
#   bash scripts/ligar_drive.sh refazer     troca a conta do Google ou o codigo
#   bash scripts/ligar_drive.sh restaurar   num PC novo: traz tudo do Drive para ~/do-drive
set -Eeuo pipefail
trap 'echo; echo "### PAROU COM ERRO na linha $LINENO. Mande print, sem o codigo AuthID e sem a senha."' ERR
[ "$(id -u)" -ne 0 ] || { echo "Rode sem sudo: bash scripts/ligar_drive.sh"; exit 1; }
DIR="$HOME/fazenda"
REPO=$(cd "$(dirname "$0")/.." && pwd)
CONF="$DIR/drive.conf"
PROGRAMA=${DUPLICATI_PASTA:-/opt/duplicati}
VERSAO=2.4.1.2_stable_2026-11-30
SOMA=ff056f707507f851a5cb6c4bcf494f336c63714b69d8608df0c9dbb950cce290
SITE=https://oauth-service.duplicati.com
[ -f "$DIR/docker-compose.yml" ] || { echo "Rode dentro do servidor."; exit 1; }
cd "$DIR"
sudo -v
cp "$REPO/scripts/backup.sh" "$DIR/backup.sh"; chmod 755 "$DIR/backup.sh"
sudo mkdir -p "$DIR/duplicati"; sudo chmod 700 "$DIR/duplicati"

# o Duplicati fica so numa pasta: nao instala servico, nao abre porta e nao fica rodando
if [ "$(sudo cat "$PROGRAMA/versao-instalada" 2>/dev/null)" != "$VERSAO" ]; then
  echo "Baixando o Duplicati (82 MB)..."
  T=$(mktemp -d)
  curl -4 -fL --retry 5 --progress-bar -o "$T/d.deb" "https://github.com/duplicati/duplicati/releases/download/v$VERSAO/duplicati-$VERSAO-linux-x64-cli.deb"
  echo "$SOMA  $T/d.deb" | sha256sum -c --quiet || { echo "O arquivo veio diferente do esperado. Nao usei. Rode de novo."; exit 1; }
  dpkg-deb -x "$T/d.deb" "$T/x"
  sudo rm -rf "$PROGRAMA"; sudo cp -r "$T/x/usr/lib/duplicati" "$PROGRAMA"; sudo chown -R root:root "$PROGRAMA"
  echo "$VERSAO" | sudo tee "$PROGRAMA/versao-instalada" >/dev/null
  rm -rf "$T"
fi

if ! sudo test -f "$CONF" || [ "${1:-}" = refazer ]; then
  echo; echo "=== 1/3 Entrar no Google ==="
  echo "No navegador, abra   $SITE"
  echo "Clique em 'Google Drive (limited) login', escolha sua conta e permita."
  echo "Vai aparecer um codigo chamado AuthID. Copie ele inteiro. Ele e uma chave: nao mande print."
  while :; do
    read -rsp "Cole o AuthID aqui e aperte Enter (nada aparece na tela): " ID; echo; ID=$(tr -d '[:space:]' <<<"$ID")
    N=${#ID}; if [ $((N % 2)) -eq 0 ] && [ "$N" -gt 0 ] && [ "${ID:0:N/2}" = "${ID:N/2}" ]; then ID=${ID:0:N/2}; fi   # colou duas vezes
    [[ $ID =~ ^[[:graph:]]{20,}$ ]] || { echo "Nao parece certo (recebi ${#ID} caracteres). Copie de novo."; continue; }
    R=$(printf 'X-AuthID: %s\n' "$ID" | curl -4 -s -m 40 -o /dev/null -w '%{http_code}' -H @- "$SITE/refresh") || true
    [ "$R" = 200 ] && break
    if [ "$R" = 000 ]; then echo "Nao consegui falar com o site. Veja a internet e cole de novo."
    else echo "O Google nao aceitou esse codigo (resposta $R). Recarregue a pagina, entre de novo e copie o codigo novo."; fi
  done
  echo "OK: o Google Drive aceitou."

  echo; echo "=== 2/3 Senha do backup ==="
  ANTIGA=$(sudo sed -n 's/^--passphrase=//p' "$CONF" 2>/dev/null || true)
  if [ "${1:-}" = restaurar ]; then
    until read -rp "Cole a senha do backup antigo: " SENHA && SENHA=$(tr -d '[:space:]' <<<"$SENHA") && [ -n "$SENHA" ]; do :; done
  else
    echo "Se ja existe um backup seu no Drive, cole a senha antiga."
    read -rp "Senao, aperte so Enter$([ -n "$ANTIGA" ] && echo ' para continuar com a mesma senha de hoje' || echo ' para criar uma senha nova'): " SENHA
    SENHA=$(tr -d '[:space:]' <<<"$SENHA"); SENHA=${SENHA:-$ANTIGA}
  fi
  if [ -z "$SENHA" ]; then
    SENHA=$(python3 -I -c "import secrets; a='abcdefghjkmnpqrstuvwxyz23456789'; print('-'.join(''.join(secrets.choice(a) for _ in range(4)) for _ in range(5)))")
    echo; echo "   SENHA DO BACKUP:   $SENHA"; echo
    echo "Guarde junto com as outras chaves. SEM ELA NINGUEM CONSEGUE ABRIR O BACKUP, nem voce. Nao mande print desta parte."
    until read -rp "Depois de guardar, escreva os 4 ultimos caracteres dela: " F && [ "$F" = "${SENHA: -4}" ]; do echo "Nao bateu. Confira o que voce guardou."; done
  fi
  # o acesso "limited" enxerga apenas os arquivos que o proprio Duplicati criar, nada mais do seu Drive
  printf '%s\n' "--target=${DRIVE_DESTINO:-googledrive://Backup%20Fazenda}" "--authid=$ID" "--oauth-url=$SITE/refresh" "--passphrase=$SENHA" |
    sudo sh -c 'umask 077; cat > "$1.novo" && mv "$1.novo" "$1"' _ "$CONF"
  sudo rm -f "$DIR/duplicati/drive.sqlite" "$DIR"/rclone.conf.novo
  clear 2>/dev/null || true
fi

if [ "${1:-}" = restaurar ]; then
  echo; echo "=== 3/3 Trazendo tudo do Drive para ~/do-drive ==="
  sudo "$DIR/backup.sh" trazer "$HOME/do-drive" </dev/null
  exit 0
fi

echo; echo "=== 3/3 Primeira copia e conferencia ==="
MB=$(sudo du -cm "$DIR/backups" "$DIR/comprovantes" | awk 'END{print $1}')
echo "Sao uns $MB MB. Vai devagar para nao ocupar a internet toda: ate uns $((MB / 15 + 2)) minutos."
echo "Pode deixar esta janela aberta e esperar. Nada aparece enquanto ele manda."
sudo bash -c '"$1" && "$1" conferir' _ "$DIR/backup.sh" </dev/null || {
  echo "Nao deu certo desta vez. Nada foi perdido: a copia deste PC continua. Mande print desta tela."
  echo "Para tentar de novo, rode o mesmo comando. Para entrar no Google de novo: bash scripts/ligar_drive.sh refazer"; exit 1; }
echo; echo "PRONTO. Backup no Google Drive ligado, na pasta 'Backup Fazenda'. Ele roda sozinho todo dia as 3h."
