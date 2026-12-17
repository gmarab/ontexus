#!/usr/bin/env bash
# Rimuove i container (e la rete) creati con docker-compose.v2.yml, inclusi
# quelli dei worker sotto profilo. I volumi con i dati sono conservati,
# salvo --volumes.
#
# Uso: scripts/remove_v2_containers.sh [--volumes] [--yes] [--dry-run]
#   -v, --volumes   elimina anche i volumi (DATI PERSI: Postgres, Neo4j, MinIO, Chroma)
#   -y, --yes       non chiedere conferma
#   -n, --dry-run   mostra cosa verrebbe rimosso, senza farlo
#   -h, --help      mostra questo aiuto
#
# Se lo stack è stato avviato con `-p NOME`, imposta COMPOSE_PROJECT_NAME=NOME.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

volumes=false
yes=false
dry_run=false

for arg in "$@"; do
  case "$arg" in
    -v|--volumes) volumes=true ;;
    -y|--yes) yes=true ;;
    -n|--dry-run) dry_run=true ;;
    -h|--help) sed -n '2,/^set /{/^#/s/^# \{0,1\}//p}' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) echo "Opzione sconosciuta: $arg (vedi --help)" >&2; exit 2 ;;
  esac
done

# --profile "*" include anche i worker refresh/artifact/agent/housekeeping.
compose=(docker compose -f docker-compose.v2.yml --profile "*")
down=(down)
if $volumes; then down+=(--volumes); fi

echo "Container interessati:"
"${compose[@]}" ps -a

if $dry_run; then
  "${compose[@]}" --dry-run "${down[@]}"
  exit 0
fi

if ! $yes; then
  if $volumes; then
    echo "ATTENZIONE: verranno eliminati anche i volumi, con tutti i dati."
  fi
  read -r -p "Procedere? [s/N] " reply || reply=""
  case "$reply" in
    s|S|si|SI|Si|sì|Sì|y|Y|yes) ;;
    *) echo "Annullato."; exit 1 ;;
  esac
fi

"${compose[@]}" "${down[@]}"
