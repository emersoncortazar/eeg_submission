#!/bin/sh
# Vitals: add this Mac or Linux machine to the data center. Run it with:  curl -sL https://vitals-eeg.netlify.app/m | sh
# It says what it does and asks for a name before it downloads anything. Everything goes in one folder. No account, no
# password, nothing that starts by itself. It runs in this window only.
main() {
  set -u
  site="${VITALS_SITE:-https://vitals-eeg.netlify.app}"
  server="${VITALS_SERVER:-__SERVER__}"
  dir="${VITALS_DIR:-$HOME/.vitals}"
  tty="${VITALS_TTY:-/dev/tty}"          # the answers come from the keyboard, because this script itself arrives on stdin
  stop() { echo "Stopped: $1"; exit 1; }
  ask() { printf '%s ' "$1"; IFS= read -r answer <&3 || answer=""; }
  ( : <"$tty" ) 2>/dev/null || stop "Run this line in a Terminal window."
  exec 3<"$tty"

  # Each download is a fixed version, checked against the fingerprint its publisher lists.
  case "$(uname -s) $(uname -m)" in
    "Darwin arm64")  kind=macos-arm64; sum=2aabc6be47f7287c30c734c6af2118a765b8e1db17bde84af3a34c134561d84b ;;
    "Darwin x86_64") kind=macos-x64; sum=bae9cd399cb4d676a85c736edbc7c0ef4e186a5be615efd0b8d17bdaaff04b86 ;;
    "Linux x86_64")  kind=ubuntu-vulkan-x64; sum=40233e459624654c2d05cc4e43df51c3072be4ac255e3d83e69380fe1a2708b0 ;;
    "Linux aarch64") kind=ubuntu-vulkan-arm64; sum=ca976ee4314b0555021d4592864b46f0529731bb13defbcd88d3b035d03c139f ;;
    *) stop "This kind of computer is not supported. Use the browser instead: $site" ;;
  esac
  llama_url="https://github.com/ggml-org/llama.cpp/releases/download/b13171/llama-b13171-bin-$kind.tar.gz"
  model_url="https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q4_k_m.gguf"
  model_sum=74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db

  fingerprint() { if command -v shasum >/dev/null 2>&1; then shasum -a 256 "$1"; else sha256sum "$1"; fi 2>/dev/null | cut -d' ' -f1 | tr -d '\\'; }
  get() {     # address, file, fingerprint
    [ -f "$2" ] && [ "$(fingerprint "$2")" = "$3" ] && return
    curl -fL --retry 3 --progress-bar -o "$2" "$1" && [ "$(fingerprint "$2")" = "$3" ] && return
    rm -f "$2"; stop "A download did not finish. Check the Wi-Fi and paste the line again."
  }
  have_python() {
    # On a Mac without the developer tools, /usr/bin/python3 only offers a large install, so it is not tried.
    if [ "$(uname -s)" = Darwin ] && [ "$(command -v python3)" = /usr/bin/python3 ] && ! xcode-select -p >/dev/null 2>&1; then return 1; fi
    python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' >/dev/null 2>&1
  }

  echo
  echo "Join the Vitals data center"
  echo "Your machine will answer questions and run short training tasks that our team and visitors to the site send."
  echo "It downloads about 550 MB into one folder: $dir"
  echo "We see its chip, memory, speed and how busy it is. We cannot see your files or run anything else."
  echo "It stays awake while this window is open. Close the window to stop."
  echo
  ask "To agree and join, type a name for this machine (or close this window):"; name="$answer"
  # Pasting the join line a second time lands here. A command is not a name: ask again.
  while printf "%s" "$name" | grep -qiE "curl |https?://|\||irm |iex"; do
    ask "That looks like the command, not a name. Type a name, for example Maya's machine:"; name="$answer"
  done
  [ -n "$name" ] || { echo "No name, so nothing was downloaded."; exit 0; }

  mkdir -p "$dir/llama" || stop "Could not make $dir."
  echo "1 of 3: the program that runs the model"
  if have_python; then set -- python3
  else
    curl -LsSf https://astral.sh/uv/install.sh | env UV_UNMANAGED_INSTALL="$dir/uv" sh >/dev/null 2>&1
    [ -x "$dir/uv/uv" ] || stop "Python did not download. Check the Wi-Fi and paste the line again."
    export UV_PYTHON_INSTALL_DIR="$dir/python" UV_CACHE_DIR="$dir/cache"
    set -- "$dir/uv/uv" run --no-project --python 3.12 python
  fi
  get "$llama_url" "$dir/llama.tar.gz" "$sum"
  llama="$(find "$dir/llama" -name llama-server -type f | head -1)"
  if [ -z "$llama" ]; then
    tar -xzf "$dir/llama.tar.gz" -C "$dir/llama" || stop "The download could not be opened."
    llama="$(find "$dir/llama" -name llama-server -type f | head -1)"
  fi
  echo "2 of 3: the AI model"
  get "$model_url" "$dir/model.gguf" "$model_sum"
  curl -fsSL "$site/agent.py" -o "$dir/agent.py" || stop "Could not reach $site."

  # Some Pythons on a Mac do not know where the system keeps its certificates.
  if [ -z "${SSL_CERT_FILE:-}" ] && [ -f /etc/ssl/cert.pem ]; then export SSL_CERT_FILE=/etc/ssl/cert.pem; fi
  if command -v caffeinate >/dev/null 2>&1; then set -- caffeinate -i "$@"; fi
  echo "3 of 3: joining. Leave this window open; you can close the browser."
  trap : INT                   # Ctrl-C stops the agent, and this script still says goodbye
  code=""
  while :; do
    "$@" -u "$dir/agent.py" --server "$server" --name "$name" "--code=$code" --llama "$llama" "$dir/model.gguf" "qwen2.5:0.5b" <&3
    [ $? -eq 3 ] || break      # 3: the server is asking for a join code
    ask "Join code:"; code="$(printf '%s' "$answer" | tr -d '[:space:]')"
    [ -n "$code" ] || break
  done
  echo "This machine has left. To remove everything, delete $dir"
}
main
