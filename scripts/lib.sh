#!/usr/bin/env bash
# Wspólne ustawienia i funkcje. Ładowane przez pozostałe skrypty:  . scripts/lib.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=../config.env
. "$ROOT/config.env"
if [ -f "$ROOT/config.local.env" ]; then
	# shellcheck disable=SC1091
	. "$ROOT/config.local.env"
fi

VARIANTS_ALL=(generic trimmed minimal)

if [ -t 1 ]; then
	C_B=$'\033[1m' C_DIM=$'\033[2m' C_G=$'\033[32m' C_Y=$'\033[33m' C_R=$'\033[31m' C_C=$'\033[36m' C_0=$'\033[0m'
else
	C_B='' C_DIM='' C_G='' C_Y='' C_R='' C_C='' C_0=''
fi

step() { printf '\n%s==> %s%s\n' "$C_C$C_B" "$*" "$C_0"; }
info() { printf '    %s\n' "$*"; }
ok()   { printf '%s  ✔ %s%s\n' "$C_G" "$*" "$C_0"; }
warn() { printf '%s  ! %s%s\n' "$C_Y" "$*" "$C_0" >&2; }
die()  { printf '%s  ✘ %s%s\n' "$C_R" "$*" "$C_0" >&2; exit 1; }

kernel_dir()   { printf '%s/%s' "$KBUILD" "$1"; }
kernel_image() { printf '%s/%s/arch/x86/boot/bzImage' "$KBUILD" "$1"; }

rootfs_image() {
	local f
	for f in "$BR_OUT/images/rootfs.ext4" "$BR_OUT/images/rootfs.ext2"; do
		if [ -f "$f" ]; then printf '%s' "$f"; return 0; fi
	done
	return 1
}

# Kompilator z Buildroota (ten sam, którym zbudowano rootfs i który na pewno
# pasuje do tej wersji jądra). Ustaw CROSS_COMPILE="" żeby użyć systemowego gcc.
cross_compile_prefix() {
	if [ -n "${CROSS_COMPILE+x}" ]; then printf '%s' "$CROSS_COMPILE"; return; fi
	local c
	for c in "$BR_OUT"/host/bin/x86_64-buildroot-linux-*-gcc "$BR_OUT"/host/bin/x86_64-linux-gcc; do
		if [ -x "$c" ]; then printf '%s' "${c%gcc}"; return; fi
	done
	printf ''
}

use_kvm()    { [ "${KVM:-auto}" != 0 ] && [ -r /dev/kvm ] && [ -w /dev/kvm ]; }
accel_name() { if use_kvm; then echo kvm; else echo tcg; fi; }

human_size() { numfmt --to=iec-i --suffix=B --format='%.1f' "$1"; }
