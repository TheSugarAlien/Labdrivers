#!/usr/bin/env bash
# Krok 2: buduje warianty jądra z TYCH SAMYCH źródeł, różniące się tylko konfiguracją.
#
#   ./scripts/02-build-kernels.sh                  # generic, trimmed, minimal
#   ./scripts/02-build-kernels.sh minimal          # tylko jeden wariant
#   COMP=lz4 ./scripts/02-build-kernels.sh minimal # inna kompresja -> wariant "minimal-lz4"
#
# Warianty:
#   generic  - x86_64_defconfig + kvm_guest.config (ogólne jądro "na każdy PC")
#   trimmed  - generic bez sterowników sprzętu, którego maszyna nie ma (configs/trimmed.config)
#   minimal  - tinyconfig + tylko to, czego wymaga sprzęt i rootfs (configs/minimal.config)
. "$(dirname "$0")/lib.sh"

COMP=${COMP:-gzip}
COMPRESSIONS=(gzip bzip2 lzma xz lzo lz4 zstd)

prepare_ksrc() {
	if [ -f "$KSRC/Makefile" ] && [ -f "$KSRC/Kconfig" ]; then
		info "Źródła jądra: $KSRC (Linux $(make -s -C "$KSRC" kernelversion 2>/dev/null || echo '?'))"
		return
	fi
	local tarball=${KERNEL_TARBALL:-} ver dl f
	if [ -z "$tarball" ]; then
		[ -f "$BR_OUT/.config" ] ||
			die "Brak $BR_OUT/.config - najpierw ./scripts/01-build-rootfs.sh (albo ustaw KSRC lub KERNEL_TARBALL)"
		ver=$(sed -n 's/^BR2_LINUX_KERNEL_VERSION="\(.*\)"$/\1/p' "$BR_OUT/.config")
		[ -n "$ver" ] || die "Nie znalazłem BR2_LINUX_KERNEL_VERSION w $BR_OUT/.config"
		dl=${BR2_DL_DIR:-$(sed -n 's/^BR2_DL_DIR="\(.*\)"$/\1/p' "$BR_OUT/.config")}
		dl=$(printf '%s' "${dl:-$BR_DIR/dl}" | sed "s|\$(TOPDIR)|$BR_DIR|")
		for f in "$dl"/linux/linux-"$ver".tar.*; do
			if [ -f "$f" ]; then tarball=$f; break; fi
		done
		[ -n "$tarball" ] || die "Brak archiwum linux-$ver w $dl/linux.
    Pobierz https://cdn.kernel.org/pub/linux/kernel/v${ver%%.*}.x/linux-$ver.tar.xz
    i uruchom ponownie z KERNEL_TARBALL=<ścieżka do pliku>"
	fi
	step "Rozpakowuję $(basename "$tarball") do $KSRC"
	mkdir -p "$KSRC"
	tar -xf "$tarball" -C "$KSRC" --strip-components=1
}

# Fragment wspólny dla wariantu: nazwa w `uname -r` i kompresja obrazu.
variant_fragment() {
	local name=$1 comp=$2 c
	echo "# Wygenerowane przez 02-build-kernels.sh"
	echo "CONFIG_LOCALVERSION=\"-$name\""
	echo "# CONFIG_LOCALVERSION_AUTO is not set"
	for c in "${COMPRESSIONS[@]}"; do
		if [ "$c" = "$comp" ]; then
			echo "CONFIG_KERNEL_${c^^}=y"
		else
			echo "# CONFIG_KERNEL_${c^^} is not set"
		fi
	done
}

# Sprawdza, czy każda linia z fragmentów trafiła do .config. Kconfig po cichu
# pomija opcje, którym brakuje zależności - lepiej wiedzieć o tym od razu.
verify_fragments() {
	local cfg=$1 f line sym n=0
	shift
	for f in "$@"; do
		while IFS= read -r line; do
			case $line in
				CONFIG_*=*)
					grep -qxF -- "$line" "$cfg" || { warn "nie ustawiło się: $line (sprawdź zależności w menuconfig)"; n=$((n + 1)); } ;;
				"# CONFIG_"*" is not set")
					sym=${line#\# }
					sym=${sym% is not set}
					if grep -q "^$sym=" "$cfg"; then warn "nadal włączone: $sym (coś je wybiera przez select)"; n=$((n + 1)); fi ;;
			esac
		done <"$f"
	done
	if [ $n = 0 ]; then ok "konfiguracja zgodna z fragmentami"; fi
}

build_variant() {
	local v=$1 name O frag K start img t
	name=$v
	[ "$COMP" = gzip ] || name="$v-$COMP"
	O=$(kernel_dir "$name")
	step "Wariant: $name"
	mkdir -p "$O"
	frag="$O/variant.fragment"
	variant_fragment "$name" "$COMP" >"$frag"
	K=(make -C "$KSRC" O="$O" ARCH=x86_64 CROSS_COMPILE="$CC_PREFIX")

	case $v in
		generic | trimmed)
			"${K[@]}" x86_64_defconfig >/dev/null
			"${K[@]}" kvm_guest.config >/dev/null
			local frags=()
			[ "$v" = trimmed ] && frags+=("$ROOT/configs/trimmed.config")
			frags+=("$frag")
			(cd "$O" && KCONFIG_CONFIG="$O/.config" "$KSRC/scripts/kconfig/merge_config.sh" -m .config "${frags[@]}" >/dev/null)
			"${K[@]}" olddefconfig >/dev/null
			verify_fragments "$O/.config" "${frags[@]}"
			;;
		minimal)
			# tinyconfig = allnoconfig + fragmenty tiny*. Robimy to samo, dokładając nasz
			# fragment, więc wszystko, czego w nim nie ma, zostaje wyłączone.
			local allcfg="$O/minimal.allconfig" tf
			: >"$allcfg"
			for tf in kernel/configs/tiny-base.config kernel/configs/tiny.config arch/x86/configs/tiny.config; do
				if [ -f "$KSRC/$tf" ]; then cat "$KSRC/$tf" >>"$allcfg"; fi
			done
			cat "$ROOT/configs/minimal.config" "$frag" >>"$allcfg"
			"${K[@]}" KCONFIG_ALLCONFIG="$allcfg" allnoconfig >/dev/null
			verify_fragments "$O/.config" "$ROOT/configs/minimal.config" "$frag"
			;;
		*) die "Nieznany wariant: $v (dostępne: ${VARIANTS_ALL[*]})" ;;
	esac

	info "opcji =y: $(grep -c '=y$' "$O/.config"), =m: $(grep -c '=m$' "$O/.config")"
	info "budowanie (log: $O/build.log)..."
	start=$SECONDS
	if ! "${K[@]}" -j"$JOBS" bzImage >"$O/build.log" 2>&1; then
		tail -n 30 "$O/build.log" >&2
		die "Budowanie $name nie powiodło się - cały log: $O/build.log"
	fi
	t=$((SECONDS - start))
	echo "$t" >"$O/.build_time_s"
	img=$(kernel_image "$name")
	ok "$name: bzImage $(human_size "$(stat -c%s "$img")"), budowanie ${t} s"
}

case " ${COMPRESSIONS[*]} " in
	*" $COMP "*) ;;
	*) die "Nieznana kompresja COMP=$COMP (dostępne: ${COMPRESSIONS[*]})" ;;
esac
case $COMP in
	lzo) need_tool=lzop ;;
	*) need_tool=$COMP ;;
esac
command -v "$need_tool" >/dev/null 2>&1 || die "Kompresja $COMP wymaga programu '$need_tool' (zainstaluj go)"

prepare_ksrc
CC_PREFIX=$(cross_compile_prefix)
info "Kompilator: ${CC_PREFIX}gcc, wątki: $JOBS"

variants=("$@")
[ ${#variants[@]} -gt 0 ] || variants=("${VARIANTS_ALL[@]}")
for v in "${variants[@]}"; do
	build_variant "$v"
done

echo
info "Następny krok: ./scripts/run.sh minimal   (login: root, potem: kinfo, wyjście: Ctrl-A X)"
