#!/bin/bash
# Liga a copia de seguranca ao Google Drive. Rode uma vez (ou "ligar_drive.sh refazer" para trocar a conta).
# Entre no PC com:  ssh -L 53682:127.0.0.1:53682 usuario@servidor
set -Eeuo pipefail
trap 'echo; echo "### PAROU COM ERRO na linha $LINENO. Mande print, sem a chave secreta e sem a senha."' ERR
[ "$(id -u)" -ne 0 ] || { echo "Rode sem sudo: bash scripts/ligar_drive.sh"; exit 1; }
DIR="$HOME/fazenda"
REPO=$(cd "$(dirname "$0")/.." && pwd)
CONF="$DIR/rclone.conf"
[ -f "$DIR/docker-compose.yml" ] || { echo "Rode no servidor."; exit 1; }
cd "$DIR"
sudo -v
command -v rclone >/dev/null || { echo "Instalando o rclone..."; sudo apt-get update -qq </dev/null; sudo apt-get install -y -qq rclone </dev/null >/dev/null; }
cp "$REPO/scripts/backup.sh" "$DIR/backup.sh"; chmod 755 "$DIR/backup.sh"
rc() { sudo rclone --config "$CONF" "$@"; }

if ! sudo test -f "$CONF" || [ "${1:-}" = refazer ]; then
  sudo rm -f "$CONF.novo"
  echo; echo "=== 1/3 Dados do Google (os que voce criou em console.cloud.google.com) ==="
  while :; do
    read -rp "ID do cliente (termina com .apps.googleusercontent.com): " ID; ID=$(tr -d '[:space:]' <<<"$ID")
    [[ $ID =~ ^[0-9]+-[a-z0-9]+\.apps\.googleusercontent\.com$ ]] && break; echo "Nao parece certo. Copie de novo."
  done
  while :; do
    read -rsp "Chave secreta do cliente (nada aparece na tela): " SEC; echo; SEC=$(tr -d '[:space:]' <<<"$SEC")
    N=${#SEC}; if [ $((N % 2)) -eq 0 ] && [ "$N" -gt 0 ] && [ "${SEC:0:N/2}" = "${SEC:N/2}" ]; then SEC=${SEC:0:N/2}; fi
    [ ${#SEC} -ge 20 ] && break; echo "Nao parece certo (recebi ${#SEC} caracteres). Copie de novo."
  done
  echo; echo "=== 2/3 Autorizar no navegador ==="
  echo "Vai aparecer um link que comeca com http://127.0.0.1:53682/ . Abra no navegador DESTE computador,"
  echo "entre na sua conta do Google e clique em permitir. Depois volte aqui e espere."
  echo
  # so o acesso "drive.file": ele enxerga apenas os arquivos que ele mesmo criar, nada mais do seu Drive
  sudo rclone --config "$CONF.novo" config create drive drive client_id="$ID" client_secret="$SEC" scope=drive.file >/dev/null
  sudo rclone --config "$CONF.novo" --bind 0.0.0.0 lsd drive: >/dev/null
  echo "OK: o Google Drive aceitou."
  echo; echo "=== Senha do backup ==="
  echo "Se este e um PC NOVO e voce quer trazer um backup antigo, cole a senha antiga."
  read -rp "Senao, aperte so Enter para criar uma senha nova: " SENHA; SENHA=$(tr -d '[:space:]' <<<"$SENHA")
  if [ -z "$SENHA" ]; then
    SENHA=$(python3 -I -c "import secrets; a='abcdefghjkmnpqrstuvwxyz23456789'; print('-'.join(''.join(secrets.choice(a) for _ in range(4)) for _ in range(5)))")
    echo; echo "   SENHA DO BACKUP:   $SENHA"; echo
    echo "Guarde junto com as outras chaves. SEM ELA NINGUEM CONSEGUE ABRIR O BACKUP, nem voce. Nao mande print desta parte."
    until read -rp "Depois de guardar, escreva os 4 ultimos caracteres dela: " F && [ "$F" = "${SENHA: -4}" ]; do echo "Nao bateu. Confira o que voce guardou."; done
  fi
  sudo rclone --config "$CONF.novo" config create cofre crypt remote="drive:Backup Fazenda" filename_encryption=off \
    directory_name_encryption=false password="$SENHA" --obscure >/dev/null
  sudo mv "$CONF.novo" "$CONF"; sudo chmod 600 "$CONF"
  clear 2>/dev/null || true
fi

echo; echo "=== 3/3 Primeira copia e conferencia ==="
sudo "$DIR/backup.sh" </dev/null
ULTIMO=$(sudo sh -c "ls -t '$DIR'/backups/fazenda-*.dump | head -1")
TMP=$(sudo mktemp -d)
rc copy "cofre:banco/$(basename "$ULTIMO")" "$TMP"           # baixa de volta e compara byte a byte com o original
if sudo cmp -s "$ULTIMO" "$TMP/$(basename "$ULTIMO")"; then echo "OK: baixei a copia do Drive de volta e ela esta igual ao original."
else echo "ATENCAO: a copia do Drive NAO bateu com o original. Mande print."; exit 1; fi
sudo rm -rf "$TMP"
echo "No Drive agora: $(rc size cofre: | tr '\n' ' ')"
echo; echo "PRONTO. Backup no Google Drive ligado, na pasta 'Backup Fazenda'. Ele roda sozinho todo dia as 3h."
