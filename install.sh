#!/bin/sh
# Set this machine up for the delivery process (macOS, Linux, or Windows through WSL).
#   ./install.sh                 guided set-up; the team's tools are the defaults
#   ./install.sh --yes           take every default, ask nothing
#   ./install.sh --help          every option (the same as: afp install --help)
# Safe to run again: it keeps your answers and only asks what is new.
set -e
here=$(cd "$(dirname "$0")" && pwd)
if ! command -v git >/dev/null 2>&1; then
  echo "git is needed first."
  case "$(uname -s)" in
    Darwin) echo "  run: xcode-select --install" ;;
    *)      echo "  install it with your package manager, e.g. sudo apt-get install -y git" ;;
  esac
  exit 1
fi
py=""
for c in python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' 2>/dev/null; then
    py=$(command -v "$c"); break
  fi
done
if [ -z "$py" ]; then
  echo "Python 3.9 or later is needed first."
  case "$(uname -s)" in
    Darwin) echo "  run: xcode-select --install   (or: brew install python)" ;;
    *)      echo "  install it with your package manager, e.g. sudo apt-get install -y python3" ;;
  esac
  exit 1
fi
chmod +x "$here"/scripts/*.sh "$here"/scripts/*.py "$here"/setup/afp.py 2>/dev/null || true
exec "$py" "$here/setup/afp.py" install "$@"
