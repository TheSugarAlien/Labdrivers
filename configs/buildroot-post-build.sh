#!/bin/sh
# Skrypt post-build Buildroota (uruchamiany PO skrypcie płyty qemu).
#
# Płyta qemu_x86_64 (board/qemu/x86_64/post-build.sh) dopisuje do inittab getty
# na tty1, czyli na graficzne okno QEMU. Nasza maszyna nie ma ekranu
# (-nodefaults, -display none), a minimalne jądro nie ma terminali wirtualnych
# (CONFIG_VT=n), więc BusyBox init co sekundę próbowałby otworzyć /dev/tty1:
#   can't open /dev/tty1: No such file or directory
# Zostawiamy tylko getty na konsoli szeregowej.
set -eu
TARGET_DIR=${1:-$TARGET_DIR}
inittab="$TARGET_DIR/etc/inittab"
if [ -f "$inittab" ]; then
	sed -i '/^tty[0-9]*::/d' "$inittab"
fi
