#!/usr/bin/env bash
# Production recipes run only on the home server (spec 008), with its real env file at mode 600.
set -eu
case "$(uname -s)" in
  MINGW* | MSYS* | CYGWIN*) echo "refused: production recipes run only on the home server" >&2; exit 1 ;;
esac
if grep -qi microsoft /proc/version 2>/dev/null; then
  echo "refused: production recipes run only on the home server (WSL)" >&2; exit 1
fi
env_file="${MOC_COMMUNITY_ENV_FILE:-/etc/moc-community/prod.env}"
[ -f "$env_file" ] || { echo "refused: $env_file not found (the server writes it: sudo hc-apps --stack community env)" >&2; exit 1; }
mode="$(stat -c %a "$env_file")"
[ "$mode" = "600" ] || { echo "refused: $env_file must be mode 600 (it is $mode)" >&2; exit 1; }
