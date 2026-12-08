#!/usr/bin/env bash
# Uruchamia wybrany wariant jądra w QEMU. Rootfs jest ten sam dla wszystkich wariantów.
#   ./scripts/run.sh <wariant> [--quiet] [--initcalls] [--append "..."] [--dry-run]
# Login: root (bez hasła), potem `kinfo`. Wyjście z QEMU: Ctrl-A, potem X.
. "$(dirname "$0")/lib.sh"

usage() { sed -n '2,4p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }
[ $# -ge 1 ] || usage 1
case $1 in -h | --help) usage ;; esac

variant=$1
shift
quiet=0 initcalls=0 dry=0 extra=''
while [ $# -gt 0 ]; do
	case $1 in
		--quiet) quiet=1 ;;
		--initcalls) initcalls=1 ;;
		--append) extra=$2; shift ;;
		--dry-run) dry=1 ;;
		-h | --help) usage ;;
		*) die "Nieznana opcja: $1" ;;
	esac
	shift
done

kimg=$(kernel_image "$variant")
[ -f "$kimg" ] || die "Brak $kimg - zbuduj go: ./scripts/02-build-kernels.sh ${variant%%-*}"
rootfs=$(rootfs_image) || die "Brak obrazu rootfs - uruchom ./scripts/01-build-rootfs.sh"

# panic=-1 + -no-reboot: przy panice QEMU od razu się kończy (zamiast wisieć)
append="root=/dev/vda rw rootwait console=ttyS0 printk.time=1 panic=-1"
[ $quiet = 0 ] || append+=" quiet"
[ $initcalls = 0 ] || append+=" initcall_debug log_buf_len=4M"
[ -z "$extra" ] || append+=" $extra"

if use_kvm; then accel=(-enable-kvm -cpu host); else accel=(-cpu qemu64); fi

# "Konkretny sprzęt": płyta pc, 2 vCPU, 256 MiB, UART, virtio-blk, virtio-net.
# -nodefaults usuwa domyślne urządzenia (VGA, CD-ROM, stacja dyskietek, karta e1000).
# Każdy vCPU jako osobne gniazdo: SeaBIOS wpisuje do tablicy MP tylko pierwszy rdzeń
# każdego gniazda, a jądro bez ACPI (minimal) widzi procesory tylko przez tablicę MP.
# Przy domyślnym "1 gniazdo x 2 rdzenie" minimal widziałby 1 CPU, a generic 2.
cmd=(qemu-system-x86_64
	-machine pc "${accel[@]}" -smp "$VM_SMP,sockets=$VM_SMP,cores=1,threads=1" -m "${VM_MEM_MB}M"
	-nodefaults -no-user-config -display none
	-serial mon:stdio
	-kernel "$kimg" -append "$append"
	-drive "file=$rootfs,if=virtio,format=raw,snapshot=on"
	-netdev user,id=net0 -device virtio-net-pci,netdev=net0
	-no-reboot)

if [ $dry = 1 ]; then
	printf '%q ' "${cmd[@]}"
	echo
	exit 0
fi
if [ -t 1 ]; then
	printf '%s>>> %s  (%s, %s vCPU, %s MiB)   wyjście: Ctrl-A, X%s\n' \
		"$C_B" "$variant" "$(accel_name)" "$VM_SMP" "$VM_MEM_MB" "$C_0"
fi
exec "${cmd[@]}"
