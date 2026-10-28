# Exit 0 if the secret store has an entry with this exact name. Prints only the name.
#   secret-exists.sh <SECRET_NAME>
set -euo pipefail

name="${1:?usage: secret-exists.sh <SECRET_NAME>}"
[[ "$name" =~ ^[A-Z][A-Z0-9_]{0,127}$ ]] || { echo "secret-exists: bad name" >&2; exit 2; }
if openclaw secrets store list 2>/dev/null | grep -qw -- "$name"; then
  echo "$name: present"
else
  echo "$name: missing"
  exit 1
fi
