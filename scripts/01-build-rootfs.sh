#!/usr/bin/env bash
# Krok 1: Buildroot buduje toolchain, rootfs (BusyBox) i pobiera źródła jądra.
# Pierwsze budowanie trwa zwykle 20-60 min. Ponowne uruchomienie (np. po zmianie
# overlay/) jest szybkie.
. "$(dirname "$0")/lib.sh"

step "Buildroot: źródła"
if [ -f "$BR_DIR/Makefile" ] && [ -d "$BR_DIR/package" ]; then
	info "Używam istniejącego Buildroota: $BR_DIR"
else
	info "Pobieram Buildroot $BR_VERSION do $BR_DIR"
	git clone --depth 1 --branch "$BR_VERSION" https://gitlab.com/buildroot.org/buildroot.git "$BR_DIR"
fi

step "Buildroot: konfiguracja (qemu_x86_64_defconfig + configs/buildroot.fragment)"
mkdir -p "$BR_OUT"
make -C "$BR_DIR" O="$BR_OUT" qemu_x86_64_defconfig >/dev/null

chmod +x "$ROOT/overlay/etc/init.d/S99bootstats" "$ROOT/overlay/usr/bin/kinfo" \
	"$ROOT/configs/buildroot-post-build.sh"
cfg="$BR_OUT/.config"

# Dopisuje element do listy rozdzielanej spacjami (np. BR2_ROOTFS_OVERLAY),
# zachowując to, co ustawia sam defconfig (np. skrypt post-build płyty qemu).
list_with() {
	local existing
	existing=$(sed -n "s/^$1=\"\(.*\)\"\$/\1/p" "$cfg")
	case " $existing " in
		*" $2 "*) printf '%s' "$existing" ;;
		*) printf '%s' "${existing:+$existing }$2" ;;
	esac
}
overlays=$(list_with BR2_ROOTFS_OVERLAY "$ROOT/overlay")
post_build=$(list_with BR2_ROOTFS_POST_BUILD_SCRIPT "$ROOT/configs/buildroot-post-build.sh")
{
	echo
	echo "# --- kernel-minimal-demo ---"
	cat "$ROOT/configs/buildroot.fragment"
	echo "BR2_ROOTFS_OVERLAY=\"$overlays\""
	echo "BR2_ROOTFS_POST_BUILD_SCRIPT=\"$post_build\""
} >>"$cfg"
make -C "$BR_DIR" O="$BR_OUT" olddefconfig >/dev/null

bad=0
while IFS= read -r line; do
	case $line in
		BR2_*=*) grep -qxF -- "$line" "$cfg" || { warn "Nie ustawiło się: $line"; bad=1; } ;;
	esac
done <"$ROOT/configs/buildroot.fragment"
[ $bad = 0 ] && ok "Konfiguracja Buildroota gotowa ($cfg)"

step "Buildroot: budowanie (pierwszy raz: 20-60 min, kolejne: szybko)"
start=$SECONDS
make -C "$BR_DIR" O="$BR_OUT"
ok "Buildroot gotowy po $(( (SECONDS - start) / 60 )) min $(( (SECONDS - start) % 60 )) s"

rootfs=$(rootfs_image) || die "Nie znalazłem obrazu rootfs w $BR_OUT/images"
inittab="$BR_OUT/target/etc/inittab"
if [ -f "$inittab" ]; then
	if grep -q '^tty[0-9]*::' "$inittab"; then
		warn "inittab nadal ma getty na tty1 - minimal będzie co sekundę zgłaszał 'can't open /dev/tty1'"
	fi
	info "getty:       $(grep -E '^[^#]*getty' "$inittab" | sed 's/[[:space:]]*#.*//' | tr -s ' ')"
fi
kver=$(sed -n 's/^BR2_LINUX_KERNEL_VERSION="\(.*\)"$/\1/p' "$cfg")
info "rootfs:      $rootfs ($(human_size "$(stat -c%s "$rootfs")"))"
info "jądro:       Linux $kver (źródła pobrane przez Buildroota)"
info "kompilator:  $(cross_compile_prefix)gcc"
echo
info "Następny krok: ./scripts/02-build-kernels.sh"
