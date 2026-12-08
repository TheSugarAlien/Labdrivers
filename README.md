# Konfiguracja jądra Linux: minimalny zestaw sterowników dla konkretnego sprzętu

Projekt na prezentację z laboratorium *Sterowniki*. To samo jądro Linux budujemy w trzech konfiguracjach i uruchamiamy na tym samym sprzęcie z tym samym systemem plików. Potem mierzymy czas startu, zużycie RAM i rozmiar jądra.

- **Instrukcja krok po kroku i scenariusz demo:** [DEMO.md](DEMO.md)
- **Wyniki:** [results/summary.md](results/summary.md)
- **Nagranie awaryjne:** `media/demo.mp4` *(uzupełnij)*

## Sprzęt docelowy

Maszyna QEMU uruchamiana przez `scripts/run.sh`:

| Element | Urządzenie | Sterownik w jądrze |
|---|---|---|
| Płyta | `pc` (i440FX + PIIX3), 2 vCPU jako 2 gniazda po 1 rdzeniu | `SMP`, `KVM_GUEST` (kvm-clock) |
| Pamięć | 256 MiB | - |
| Konsola | UART 16550 (`ttyS0`) | `SERIAL_8250`, `SERIAL_8250_CONSOLE` |
| Dysk | virtio-blk, ext4 | `VIRTIO_PCI`, `VIRTIO_BLK`, `EXT4_FS` |
| Sieć | virtio-net, DHCP | `VIRTIO_NET`, `INET`, `PACKET` |

`-nodefaults` usuwa urządzenia, których nie potrzebujemy (VGA, CD-ROM, stacja dyskietek, domyślna karta e1000). Każdy vCPU jest osobnym gniazdem, bo jądro bez ACPI (minimal) wykrywa procesory z tablicy MP, a SeaBIOS wpisuje do niej tylko pierwszy rdzeń każdego gniazda.

## Warianty

| Wariant | Konfiguracja | Idea |
|---|---|---|
| `generic` | `x86_64_defconfig` + `kvm_guest.config` | ogólne jądro „na każdy PC” |
| `trimmed` | generic + [`configs/trimmed.config`](configs/trimmed.config) | wycięte tylko sterowniki sprzętu, którego maszyna nie ma |
| `minimal` | `tinyconfig` + [`configs/minimal.config`](configs/minimal.config) | tylko to, czego wymaga sprzęt i rootfs |

Wszystkie warianty mają tę samą funkcjonalność z punktu widzenia użytkownika: login na konsoli, dysk, sieć z DHCP. Minimal świadomie rezygnuje z ACPI (nie ma `poweroff`), RTC, modułów, IPv6 i KALLSYMS.

## Wyniki

*(uzupełnij po `python3 scripts/report.py`: wklej tabele z `results/summary.md`)*

![Czas startu](results/boot_time.png)
![Pamięć](results/memory.png)

## Metodologia

- Ten sam rootfs (Buildroot + BusyBox) i te same źródła jądra dla wszystkich wariantów. Kompilator z Buildroota.
- Dysk w trybie `snapshot=on`, więc każdy boot startuje z identycznego obrazu.
- Boot z `quiet`, bo wypisywanie logów na port szeregowy samo spowalnia start.
- Rozgrzewka, potem N bootów każdego wariantu uruchamianych na zmianę. Podajemy średnią ± odchylenie standardowe.
- Pomiary w maszynie (skrypt `overlay/etc/init.d/S99bootstats`):
  - jądro gotowe: znacznik `Run /sbin/init` w dmesg,
  - system gotowy: `/proc/uptime` na końcu skryptów startowych,
  - RAM: `MemTotal` i `MemAvailable` z `/proc/meminfo`.
- Pomiar z hosta (`scripts/bench.py`): od uruchomienia QEMU do promptu `login:`. Obejmuje też firmware i dekompresję jądra.
- Analiza startu: `initcall_debug` + `scripts/bootgraph.pl` z drzewa jądra oraz najdłuższe przerwy w logu (czekanie, którego nie widać w initcallach). Adresy funkcji z minimalnego jądra (bez KALLSYMS) tłumaczymy przez `System.map`.

## Szybki start

```bash
./scripts/00-check-deps.sh       # zależności
./scripts/01-build-rootfs.sh     # Buildroot: rootfs + toolchain + źródła jądra (20-60 min)
./scripts/02-build-kernels.sh    # trzy warianty jądra
./scripts/run.sh minimal         # boot (login: root, potem kinfo, wyjście: Ctrl-A X)
python3 scripts/bench.py -n 20   # pomiary
python3 scripts/report.py        # tabela + wykresy w results/
./demo.sh                        # prowadzone demo na prezentację
```

## Struktura

```
config.env                  ustawienia (RAM, CPU, ścieżki, liczba bootów)
configs/
  buildroot.fragment        zmiany w qemu_x86_64_defconfig
  buildroot-post-build.sh   usuwa getty na tty1 (maszyna nie ma ekranu)
  trimmed.config            co wyłączamy w wariancie trimmed
  minimal.config            co włączamy w wariancie minimal
overlay/                    pliki dodawane do rootfs
  etc/init.d/S99bootstats   pomiary na końcu startu
  usr/bin/kinfo             podsumowanie do pokazania na żywo
scripts/
  00-check-deps.sh          sprawdzenie zależności
  01-build-rootfs.sh        Buildroot
  02-build-kernels.sh       budowanie wariantów (COMP=lz4 itd. dla innej kompresji)
  run.sh                    uruchomienie wariantu w QEMU
  bench.py                  wielokrotny boot i pomiary -> results/runs.csv
                            (wariant:parametr = to samo jądro z dodatkowym parametrem)
  report.py                 tabele i wykresy -> results/
demo.sh                     scenariusz live demo
```
