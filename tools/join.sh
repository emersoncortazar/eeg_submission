#!/bin/sh
# Vitals: add this Mac or Linux laptop to the data center. Run it with:  curl -sL https://vitals-eeg.netlify.app/m | sh
# It asks before it installs or downloads anything, runs in this window only, and never starts again by itself.
main() {
  set -u
  site="${VITALS_SITE:-https://vitals-eeg.netlify.app}"
  server="${VITALS_SERVER:-__SERVER__}"
  dir="${VITALS_DIR:-$HOME/.vitals}"
  tty="${VITALS_TTY:-/dev/tty}"          # the answers come from the keyboard, because this script itself arrives on stdin
  model="llama3.2:1b"
  stop() { echo "Stopped: $1"; exit 1; }
  ask() { printf '%s ' "$1"; IFS= read -r answer <&3 || stop "No answer."; }
  ( : <"$tty" ) 2>/dev/null || stop "Run this line in a Terminal window."
  exec 3<"$tty"

  find_ollama() {
    command -v ollama 2>/dev/null && return
    [ -x /Applications/Ollama.app/Contents/Resources/ollama ] && echo /Applications/Ollama.app/Contents/Resources/ollama
  }
  have_python() {
    # On a Mac without the developer tools, /usr/bin/python3 only offers a large install, so it is not tried.
    if [ "$(uname -s)" = Darwin ] && [ "$(command -v python3)" = /usr/bin/python3 ] && ! xcode-select -p >/dev/null 2>&1; then return 1; fi
    python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' >/dev/null 2>&1
  }
  up() { curl -fs -m 3 http://127.0.0.1:11434/api/version >/dev/null 2>&1; }

  ollama="$(find_ollama)"
  python=yes; have_python || python=no
  echo
  echo "Join the Vitals data center"
  echo "Your laptop will answer questions and run short training tasks that our team sends."
  echo
  echo "If you agree, this will:"
  [ -n "$ollama" ] || echo "  - Install Ollama, free software that runs AI models (a large download from ollama.com; it may ask for your password)"
  [ "$python" = yes ] || echo "  - Put a small copy of Python in $dir (with uv, from astral.sh)"
  echo "  - Download the AI model $model if you do not have it (about 1.3 GB)"
  echo "  - Keep this laptop awake while this window is open"
  echo "  - Tell us its chip, memory, speed and how busy it is"
  echo "We cannot see your files. It can only run the models and the training task written in its own code."
  echo "Close this window, or press Ctrl-C, to stop."
  echo
  ask "Do you agree? (y/n)"
  case "$answer" in [Yy]*) ;; *) echo "Nothing was installed."; exit 0 ;; esac
  name=""
  while [ -z "$name" ]; do ask "A name for this laptop that nobody else is using, such as Maya's laptop:"; name="$answer"; done
  ask "Join code:"; code="$(printf '%s' "$answer" | tr -d '[:space:]')"

  mkdir -p "$dir" || stop "Could not make $dir."
  if [ "$python" = no ]; then
    echo "Getting Python..."
    curl -LsSf https://astral.sh/uv/install.sh | env UV_UNMANAGED_INSTALL="$dir/uv" sh >/dev/null 2>&1
    [ -x "$dir/uv/uv" ] || stop "Python did not download. Run the line again."
    export UV_PYTHON_INSTALL_DIR="$dir/python" UV_CACHE_DIR="$dir/cache"
  fi
  if [ -z "$ollama" ]; then
    echo "Installing Ollama. This is the longest step."
    curl -fsSL https://ollama.com/install.sh | sh
    ollama="$(find_ollama)"
    [ -n "$ollama" ] || stop "Ollama did not install. Get it from https://ollama.com/download, then run the line again."
  fi
  if ! up; then
    echo "Starting Ollama..."
    if [ -d /Applications/Ollama.app ]; then open -a Ollama --args hidden; else nohup "$ollama" serve >/dev/null 2>&1 & fi
    n=0; while ! up && [ $n -lt 30 ]; do sleep 1; n=$((n + 1)); done
    up || stop "Ollama did not start. Open the Ollama app, then run the line again."
  fi
  echo "Getting the model..."
  "$ollama" pull "$model" </dev/null || stop "The model did not download. Check the Wi-Fi and run the line again."
  curl -fsSL "$site/agent.py" -o "$dir/agent.py" || stop "Could not reach $site."

  # Some Pythons on a Mac do not know where the system keeps its certificates.
  if [ -z "${SSL_CERT_FILE:-}" ] && [ -f /etc/ssl/cert.pem ]; then export SSL_CERT_FILE=/etc/ssl/cert.pem; fi
  echo
  echo "Joining. Leave this window open; you can close the browser."
  if [ "$python" = yes ]; then set -- python3; else set -- "$dir/uv/uv" run --no-project --python 3.12 python; fi
  if command -v caffeinate >/dev/null 2>&1; then set -- caffeinate -i "$@"; fi
  trap : INT                   # Ctrl-C stops the agent, and this script still says goodbye
  while :; do
    "$@" -u "$dir/agent.py" --server "$server" --name "$name" --code "$code" <&3
    [ $? -eq 3 ] || break
    ask "Join code:"; code="$(printf '%s' "$answer" | tr -d '[:space:]')"
  done
  echo "This laptop has left. To remove everything: delete $dir, and the Ollama app if you do not want it."
}
main
