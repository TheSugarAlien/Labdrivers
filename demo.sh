#!/usr/bin/env bash
# Prowadzony scenariusz live demo (~4 min). Enter = następny krok.
#
#   ./demo.sh            # wszystkie kroki
#   ./demo.sh 2 4        # tylko wybrane kroki (np. gdy coś padnie w trakcie)
#
# Kroki: 1 konfiguracje i rozmiary | 2 boot obok siebie | 3 pomiar na żywo | 4 wyniki
# Wszystko musi być zbudowane wcześniej (DEMO.md, kroki 1-5).
. "$(dirname "$0")/scripts/lib.sh"

A=${DEMO_LEFT:-generic}
B=${DEMO_RIGHT:-minimal}
read -r -a VARIANTS <<<"${DEMO_VARIANTS:-generic trimmed minimal}"
LIVE_RUNS=${LIVE_RUNS:-5}
LIVE_OUT="$RESULTS/live"
steps=("$@")
[ ${#steps[@]} -gt 0 ] || steps=(1 2 3 4)

pause() { printf '\n%s[Enter] %s%s ' "$C_DIM" "$1" "$C_0"; read -r _; }
title() { clear; printf '%s%s%s\n\n' "$C_C$C_B" "$*" "$C_0"; }

open_file() {
	if [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] && command -v xdg-open >/dev/null 2>&1; then
		xdg-open "$1" >/dev/null 2>&1 &
	else
		info "otwórz: $1"
	fi
}

preflight() {
	local v
	for v in "${VARIANTS[@]}" "$A" "$B"; do
		[ -f "$(kernel_image "$v")" ] || die "Brak jądra '$v' - ./scripts/02-build-kernels.sh $v"
	done
	rootfs_image >/dev/null || die "Brak rootfs - ./scripts/01-build-rootfs.sh"
	use_kvm || warn "Brak KVM - boot będzie wolniejszy niż na próbie (KVM=$(accel_name))"
}

# Dwa QEMU obok siebie w tmuxie. Panele mają włączone synchronize-panes:
# jedno Enter startuje oba, a "root", "kinfo" i Ctrl-A X trafiają do obu naraz.
side_by_side() {
	local pane pa pb var
	# Panele tmuxa nie dziedziczą zmiennych z tego terminala - przekazujemy je jawnie
	pane="env"
	for var in PATH BR_DIR BR_OUT KSRC KBUILD RESULTS VM_MEM_MB VM_SMP KVM; do
		pane+=" $var=$(printf '%q' "${!var}")"
	done
	pane+=" $ROOT/scripts/pane.sh"
	if ! command -v tmux >/dev/null 2>&1 || [ "${NO_TMUX:-0}" = 1 ]; then
		warn "Brak tmuxa - uruchamiam po kolei"
		"$ROOT/scripts/run.sh" "$A"
		"$ROOT/scripts/run.sh" "$B"
		return
	fi
	if [ -n "${TMUX:-}" ]; then
		# Już jesteś w tmuxie: nowe okno w bieżącej sesji
		pa=$(tmux new-window -P -F '#{pane_id}' -n kdemo "$pane $A kdemo-a")
		pb=$(tmux split-window -P -F '#{pane_id}' -h -t "$pa" "$pane $B kdemo-b")
	else
		tmux kill-session -t kdemo 2>/dev/null || true
		pa=$(tmux new-session -d -P -F '#{pane_id}' -s kdemo \
			-x "$(tput cols 2>/dev/null || echo 200)" -y "$(tput lines 2>/dev/null || echo 50)" "$pane $A")
		pb=$(tmux split-window -P -F '#{pane_id}' -h -t "$pa" "$pane $B")
		tmux set-option -t kdemo mouse on 2>/dev/null || true
	fi
	tmux set-option -w -t "$pa" synchronize-panes on
	tmux set-option -w -t "$pa" pane-border-status top 2>/dev/null || true
	tmux select-pane -t "$pa" -T " $A " 2>/dev/null || true
	tmux select-pane -t "$pb" -T " $B " 2>/dev/null || true
	if [ -n "${TMUX:-}" ]; then
		tmux wait-for kdemo-a
		tmux wait-for kdemo-b
	else
		tmux attach -t kdemo
	fi
}

step1() {
	title "1/4  Te same źródła jądra, trzy konfiguracje"
	python3 "$ROOT/scripts/report.py" --static "${VARIANTS[@]}"
	echo
	info "generic  = x86_64_defconfig + kvm_guest.config (jądro \"na każdy PC\")"
	info "trimmed  = generic bez sterowników sprzętu, którego ta maszyna nie ma"
	info "minimal  = tinyconfig + tylko to, czego wymaga sprzęt (configs/minimal.config)"
}

step2() {
	title "2/4  Boot na żywo: $A (lewo) vs $B (prawo)"
	info "Po Enterze w panelach: jeszcze raz Enter -> obie maszyny startują naraz."
	info "Gdy obie pokażą 'login:', wpisz: root  ->  kinfo"
	info "Wyjście z obu naraz: Ctrl-A, potem X."
	pause "otwórz panele"
	side_by_side
}

step3() {
	title "3/4  Pomiar: $LIVE_RUNS bootów każdego wariantu (warianty na zmianę)"
	if python3 "$ROOT/scripts/bench.py" -n "$LIVE_RUNS" --warmup 0 -o "$LIVE_OUT/runs.csv" "${VARIANTS[@]}"; then
		LIVE_OK=1
	else
		warn "Pomiar na żywo się nie udał - w kroku 4 pokażę wyniki przygotowane wcześniej"
		LIVE_OK=0
	fi
}

step4() {
	title "4/4  Wyniki"
	local runs="$LIVE_OUT/runs.csv" out="$LIVE_OUT"
	if [ "${LIVE_OK:-1}" = 0 ] || [ ! -f "$runs" ]; then
		runs="$RESULTS/runs.csv" out="$RESULTS"
		info "(wyniki z próby: $runs)"
	fi
	python3 "$ROOT/scripts/report.py" --runs "$runs" --out "$out" "${VARIANTS[@]}"
	open_file "$out/boot_time.png"
	open_file "$out/memory.png"
}

preflight
for s in "${steps[@]}"; do
	case $s in
		1 | 2 | 3 | 4) "step$s" ;;
		*) die "Nieznany krok: $s (1-4)" ;;
	esac
	[ "$s" = "${steps[-1]}" ] || pause "dalej"
done
echo
ok "Koniec demo"
