#!/usr/bin/env bash
# Krok 0: sprawdza, czy masz wszystko, czego potrzebują Buildroot, budowanie jądra i demo.
. "$(dirname "$0")/lib.sh"

step "Sprawdzam zależności"

missing=()
need() { command -v "$1" >/dev/null 2>&1 || missing+=("$1"); }
for c in make gcc g++ git patch perl python3 rsync cpio unzip bc bison flex file \
	wget tar xz gzip bzip2 numfmt size qemu-system-x86_64; do
	need "$c"
done
header() { echo "#include <$1>" | gcc -E -x c - >/dev/null 2>&1 || missing+=("$2"); }
if command -v gcc >/dev/null 2>&1; then
	header gelf.h "libelf (nagłówek gelf.h)"
	header openssl/ssl.h "openssl (nagłówek openssl/ssl.h)"
fi

optional=()
command -v tmux >/dev/null 2>&1 || optional+=("tmux - boot dwóch wariantów obok siebie w demo")
python3 -c 'import matplotlib' 2>/dev/null || optional+=("python3-matplotlib - wykresy")
command -v lz4 >/dev/null 2>&1 || optional+=("lz4 - eksperyment z kompresją jądra")
command -v zstd >/dev/null 2>&1 || optional+=("zstd - eksperyment z kompresją jądra")

case "$ROOT" in
	*' '*) die "Ścieżka do projektu zawiera spację ($ROOT) - Buildroot tego nie obsługuje. Przenieś katalog." ;;
esac

if [ ${#missing[@]} -gt 0 ]; then
	warn "Brakuje: ${missing[*]}"
else
	ok "Wszystkie wymagane narzędzia są dostępne"
fi
for o in ${optional[@]+"${optional[@]}"}; do warn "Opcjonalnie: $o"; done

if use_kvm; then
	ok "KVM dostępne - pomiary będą realistyczne"
elif [ -e /dev/kvm ]; then
	warn "/dev/kvm istnieje, ale nie masz do niego dostępu: sudo usermod -aG kvm \$USER (potem wyloguj się i zaloguj)"
else
	warn "Brak KVM - QEMU będzie emulować procesor (TCG). Boot będzie kilka razy wolniejszy,"
	warn "ale porównanie wariantów nadal ma sens. Sprawdź wirtualizację (VT-x/AMD-V) w BIOS-ie."
fi

if [ ${#missing[@]} -gt 0 ] || [ ${#optional[@]} -gt 0 ]; then
	cat <<'EOF'

    Instalacja wszystkiego naraz:
      Ubuntu/Debian: sudo apt install build-essential git rsync cpio unzip bc bison flex file wget \
                       libelf-dev libssl-dev qemu-system-x86 python3-matplotlib tmux lz4 zstd
      Fedora:        sudo dnf install @development-tools gcc-c++ git rsync cpio unzip bc bison flex file wget \
                       perl elfutils-libelf-devel openssl-devel qemu-system-x86 python3-matplotlib tmux lz4 zstd
      Arch:          sudo pacman -S base-devel git rsync cpio unzip bc bison flex file wget \
                       libelf openssl qemu-system-x86 python-matplotlib tmux lz4 zstd
EOF
fi

[ ${#missing[@]} -eq 0 ] || exit 1
