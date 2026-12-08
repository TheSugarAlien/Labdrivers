# Wyniki pomiarów

- Data: 2026-12-07
- Maszyna: QEMU `pc` (kvm), 2 vCPU, 256 MiB RAM, dysk virtio-blk (ext4), sieć virtio-net, UART 16550
- Jądro: Linux 6.12.27; ten sam rootfs (Buildroot + BusyBox) dla wszystkich wariantów
- 20 bootów na wariant, warianty uruchamiane na zmianę; wartości: średnia ± odchylenie standardowe; w nawiasie zmiana względem `generic`

## Konfiguracja i rozmiar

| Wariant | Opcje =y | Opcje =m | Obiekty w drivers/ | bzImage | vmlinux w RAM | Czas budowania |
|---|---|---|---|---|---|---|
| generic | 1576 | 13 | 1182 | 12.9 MiB | 37.0 MiB | 257 s |
| generic:i8042.noaux | 1576 | 13 | 1182 | 12.9 MiB | 37.0 MiB | 257 s |
| trimmed | 1232 | 12 | 535 | 7.9 MiB (−38%) | 26.1 MiB (−29%) | 162 s |
| trimmed:i8042.noaux | 1232 | 12 | 535 | 7.9 MiB (−38%) | 26.1 MiB (−29%) | 162 s |
| minimal | 505 | 0 | 86 | 2.4 MiB (−82%) | 8.6 MiB (−77%) | 65 s |

## Boot i pamięć

| Wariant | Jądro gotowe [s] | System gotowy [s] | Do loginu, z hosta [s] | RAM zajęty na stałe [MiB] | RAM zajęty po starcie [MiB] | Sterowniki | N |
|---|---|---|---|---|---|---|---|
| generic | 0.558 ± 0.005 | 0.653 ± 0.008 | 1.00 ± 0.05 | 40.2 ± 0.0 | 20.3 ± 0.3 | 125 | 20 |
| generic:i8042.noaux | 0.291 ± 0.006 (−48%) | 0.387 ± 0.009 (−41%) | 0.73 ± 0.01 (−27%) | 40.2 ± 0.0 | 20.2 ± 0.3 | 125 | 20 |
| trimmed | 0.505 ± 0.007 (−10%) | 0.595 ± 0.011 (−9%) | 0.89 ± 0.01 (−11%) | 29.9 ± 0.0 (−26%) | 19.0 ± 0.4 (−7%) | 68 | 20 |
| trimmed:i8042.noaux | 0.092 ± 0.006 (−83%) | 0.184 ± 0.009 (−72%) | 0.48 ± 0.01 (−52%) | 29.9 ± 0.0 (−26%) | 18.8 ± 0.4 (−7%) | 68 | 20 |
| minimal | 0.071 ± 0.009 (−87%) | 0.229 ± 0.011 (−65%) | 0.46 ± 0.01 (−54%) | 13.7 ± 0.0 (−66%) | 14.3 ± 0.1 (−30%) | 7 | 20 |

- *Jądro gotowe*: znacznik czasu `Run /sbin/init` w dmesg
- *System gotowy*: `/proc/uptime` na końcu skryptów startowych (S99bootstats)
- *Do loginu, z hosta*: od uruchomienia QEMU do promptu `login:` (zawiera firmware i dekompresję)
- *RAM zajęty na stałe*: 256 MiB − MemTotal (kod i dane jądra, rezerwacje)
- *RAM zajęty po starcie*: MemTotal − MemAvailable

## Initcalle

| Wariant | Initcalle | Łączny czas [ms] | Najwolniejszy |
|---|---|---|---|
| generic | 681 | 103 | init_blk_tracer (38.1 ms) |
| trimmed | 550 | 64 | acpi_init (30.0 ms) |
| minimal | 217 | 24 | pci_subsys_init (16.0 ms) |

## Najdłuższe przerwy w logu jądra

Czas, w którym jądro na coś czekało (do startu `/sbin/init`). Tego nie widać w czasach initcalli.

| Wariant | Przerwa [ms] | Od | Na co czekało jądro (pierwsza linia po przerwie) |
|---|---|---|---|
| generic | 411 | 0.140 s | `input: ImExPS/2 Generic Explorer Mouse as /devices/platform/i8042/seri` |
| generic | 14 | 0.015 s | `Freeing SMP alternatives memory: 48K` |
| generic | 7 | 0.052 s | `pci 0000:00:03.0: BAR 4 [mem 0xfebfc000-0xfebfffff 64bit pref]` |
| trimmed | 416 | 0.095 s | `input: ImExPS/2 Generic Explorer Mouse as /devices/platform/i8042/seri` |
| trimmed | 9 | 0.012 s | `Freeing SMP alternatives memory: 32K` |
| trimmed | 9 | 0.049 s | `pci 0000:00:03.0: BAR 4 [mem 0xfebfc000-0xfebfffff 64bit pref]` |
| minimal | 20 | 0.007 s | `calling  init_hw_perf_events+0x0/0x0 @ 1` |
| minimal | 6 | 0.053 s | `pci 0000:00:03.0: BAR 4 [mem 0xfebfc000-0xfebfffff 64bit pref]` |

## Wykresy

![boot_time](boot_time.png)
![memory](memory.png)
![wall_time](wall_time.png)
![kernel_size](kernel_size.png)
![initcalls_generic](initcalls_generic.png)
![initcalls_trimmed](initcalls_trimmed.png)
![initcalls_minimal](initcalls_minimal.png)
