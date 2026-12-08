#!/usr/bin/env bash
# Pomocniczy skrypt dla demo.sh: jeden panel tmuxa (czeka na Enter, potem bootuje wariant).
#   pane.sh <wariant> [sygnał tmux wait-for]
printf '\n  %s: Enter = start (oba panele startują naraz)\n' "$1"
read -r _
"$(dirname "$0")/run.sh" "$1"
[ -z "${2:-}" ] || tmux wait-for -S "$2"
