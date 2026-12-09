#!/bin/sh
# Ставит команду allplayer в ~/.local/bin (ссылка на этот каталог) / Installs the allplayer command
set -e
here=$(cd "$(dirname "$0")" && pwd)
chmod +x "$here/allplayer"
mkdir -p "$HOME/.local/bin"
ln -sf "$here/allplayer" "$HOME/.local/bin/allplayer"
echo "OK: $HOME/.local/bin/allplayer -> $here/allplayer"
case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) echo "Добавьте ~/.local/bin в PATH / add ~/.local/bin to PATH";; esac
