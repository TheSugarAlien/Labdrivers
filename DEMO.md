# Demo krok po kroku

Demo pokazuje **to samo jądro Linux zbudowane w trzech konfiguracjach** i uruchomione na **tym samym sprzęcie** (maszyna QEMU) z **tym samym systemem plików**. Zmienia się tylko konfiguracja jądra, więc każda różnica w czasie startu i zużyciu RAM wynika z konfiguracji.

```
Buildroot ──► rootfs.ext4 (BusyBox) ─────────────────────┐
     └──────► źródła Linuksa ──► generic ──┐              │
                             ──► trimmed ──┼──► QEMU "pc" ◄┘ ──► pomiary ──► tabela + wykresy
                             ──► minimal ──┘
```

| Wariant | Skąd | Idea |
|---|---|---|
| `generic` | `x86_64_defconfig` + `kvm_guest.config` | jądro „na każdy PC” |
| `trimmed` | generic + `configs/trimmed.config` | wycięte **tylko sterowniki** sprzętu, którego maszyna nie ma |
| `minimal` | `tinyconfig` + `configs/minimal.config` | **tylko** to, czego wymaga sprzęt i rootfs |

„Konkretny sprzęt” to maszyna QEMU: płyta `pc`, 2 vCPU, 256 MiB RAM, dysk virtio-blk (ext4), karta sieciowa virtio-net i port szeregowy 16550. Na prawdziwym urządzeniu zrobiłbyś dokładnie to samo, tylko z innym zestawem sterowników.

---

## Część A: przygotowanie (raz, w domu)

Zaplanuj na to jeden wieczór. Najdłużej trwa pierwsze budowanie Buildroota. Prezentacja nie wymaga internetu: wszystko budujesz wcześniej.

### 1. Wymagania

- Linux (natywnie albo w maszynie wirtualnej / WSL2), ~10 GB wolnego miejsca
- najlepiej działające KVM (bez niego wszystko działa, tylko wolniej)

```bash
./scripts/00-check-deps.sh
```

Skrypt pokaże, czego brakuje, i poda komendę instalacji dla Ubuntu, Fedory albo Archa. Jeśli zgłosi brak dostępu do `/dev/kvm`: `sudo usermod -aG kvm $USER`, potem wyloguj się i zaloguj.

### 2. Rootfs i toolchain (Buildroot)

```bash
./scripts/01-build-rootfs.sh
```

- Pobiera Buildroot 2025.02.x (LTS) do `build/buildroot-src`. **Masz Buildroota z labów?** Użyj go, żeby nie pobierać drugi raz: `BR_DIR=~/sciezka/do/buildroot ./scripts/01-build-rootfs.sh`. Budujemy do osobnego katalogu (`build/buildroot`), więc konfiguracja z labów zostaje nietknięta.
- Konfiguracja to `qemu_x86_64_defconfig` + `configs/buildroot.fragment`: login na konsoli szeregowej, DHCP, ext4 i nasz katalog `overlay/` z dwoma skryptami:
  - `S99bootstats`: na końcu startu wypisuje linię `BOOTSTATS …` z pomiarami (czyta ją skrypt pomiarowy),
  - `kinfo`: podsumowanie do pokazania na żywo.
- Pierwsze budowanie: **20–60 min**. Buildroot pobiera też źródła jądra, z których korzystamy w kroku 3.

### 3. Trzy jądra

```bash
./scripts/02-build-kernels.sh
```

- Rozpakowuje źródła jądra (tę samą wersję, której używa Buildroot) do `build/linux-src`.
- Kompiluje kompilatorem z Buildroota, więc kompilator na pewno pasuje do tej wersji jądra.
- Każdy wariant ma swój katalog `build/kernels/<wariant>/` z `.config`, `bzImage`, `vmlinux` i `build.log`.
- Czas: generic/trimmed po kilka–kilkanaście minut, minimal 1–3 min.

Po konfiguracji skrypt sprawdza, czy **każda** linia z fragmentu trafiła do `.config`. Kconfig po cichu pomija opcje, którym brakuje zależności. Komunikat `! nie ustawiło się: CONFIG_…` oznacza, że trzeba tę zależność dopisać.

### 4. Pierwszy boot i sprawdzenie

```bash
./scripts/run.sh minimal
```

1. Zobaczysz logi jądra, potem `kdemo login:`.
2. Zaloguj się jako `root` (bez hasła).
3. Wpisz `kinfo`: zobaczysz czas startu, RAM, liczbę sterowników i listę urządzeń PCI z obsługującymi je sterownikami.
4. Wyjście z QEMU: **Ctrl-A, potem X**. W minimal nie ma ACPI, więc `poweroff` nie wyłączy maszyny.

Powtórz dla `generic` i `trimmed`. Porównaj `kinfo`: w generic sterowników jest wielokrotnie więcej niż w minimal. Przy urządzeniach PCI w minimal tylko virtio ma sterownik, a reszta ma `-` (nie jest do niczego potrzebna).

### 5. Jeśli minimal nie startuje

To normalne przy pierwszym podejściu i to świetny materiał na slajd „co się psuło”. Zapisuj objawy.

| Objaw | Czego brakuje | Opcje |
|---|---|---|
| Zupełnie pusto po starcie QEMU | konsoli | `PRINTK`, `TTY`, `SERIAL_8250`, `SERIAL_8250_CONSOLE` |
| `VFS: Unable to mount root fs on unknown-block(0,0)` | sterownika dysku | `PCI`, `VIRTIO_PCI`, `BLK_DEV`, `VIRTIO_BLK` |
| `VFS: Unable to mount root fs on unknown-block(25x,0)` | systemu plików (dysk już widać) | `EXT4_FS` |
| `Failed to execute /sbin/init (error -8)` | uruchamiania programów | `BINFMT_ELF`, `BINFMT_SCRIPT` |
| `Warning: unable to open an initial console` | `/dev` | `DEVTMPFS`, `DEVTMPFS_MOUNT` |
| `mounting devpts on /dev/pts failed` | pseudoterminali | `UNIX98_PTYS` |
| `FAIL` przy syslogd / network | sieci | `NET`, `UNIX`, `INET`, `PACKET`, `VIRTIO_NET` |
| `kinfo` pokazuje 1 CPU | wieloprocesorowości albo (bez ACPI) wpisu w tablicy MP | `SMP`. `run.sh` daje każdy vCPU jako osobne gniazdo, bo SeaBIOS wpisuje do tablicy MP tylko pierwszy rdzeń gniazda |
| co sekundę `can't open /dev/tty1` | to nie jądro: inittab ma getty na tty1 (dopisuje go płyta qemu w Buildroocie) | przebuduj rootfs `./scripts/01-build-rootfs.sh`, nasz `configs/buildroot-post-build.sh` usuwa ten wpis |

Jak poprawić:

```bash
# podejrzyj zależności opcji (/ = szukaj, ? = pomoc do opcji); menuconfig wymaga libncurses-dev
make -C build/linux-src O=$PWD/build/kernels/minimal ARCH=x86_64 menuconfig
# poprawkę dopisz do configs/minimal.config (inaczej następne budowanie ją nadpisze)
./scripts/02-build-kernels.sh minimal
```

Przydatne do slajdów, czyli co dokładnie różni dwa warianty:

```bash
build/linux-src/scripts/diffconfig build/kernels/generic/.config build/kernels/minimal/.config | less
```

### 6. Pomiary do slajdów

```bash
python3 scripts/bench.py -n 20        # 20 bootów każdego wariantu, warianty na zmianę
python3 scripts/bench.py --initcalls  # po 1 boocie z initcall_debug (co inicjalizuje się najdłużej)
python3 scripts/report.py             # tabela + wykresy
```

W `results/` dostajesz:

- `summary.md`: tabele do wklejenia (średnia ± odchylenie, zmiana w % względem generic),
- `boot_time.png`, `memory.png`, `wall_time.png`, `kernel_size.png`: wykresy na slajdy,
- `initcalls_<wariant>.png` i `bootgraph_<wariant>.svg`: co jądro robi podczas startu.

Jak mierzymy (powiedz to na slajdzie „Metodologia”):

- **Jądro gotowe**: znacznik czasu `Run /sbin/init` w dmesg (`printk.time=1`).
- **System gotowy**: `/proc/uptime` na końcu skryptów startowych.
- **Do loginu z hosta**: od uruchomienia QEMU do promptu. Zawiera firmware i dekompresję jądra.
- **RAM zajęty na stałe**: 256 MiB − MemTotal (kod i dane jądra plus rezerwacje).
- **RAM zajęty po starcie**: MemTotal − MemAvailable.
- Każdy boot z `quiet`, bo samo wypisywanie logów na port szeregowy spowalnia start i zaburzałoby wynik.
- Dysk w trybie `snapshot=on`, więc każdy boot startuje z identycznego obrazu.
- Pierwszy boot to rozgrzewka (nie liczy się), a warianty idą na zmianę, żeby obciążenie laptopa rozkładało się równo.

### 7. (Bonus) Gdzie generic traci czas

`report.py` pokazuje, oprócz initcalli, **najdłuższe przerwy w logu jądra**, czyli momenty, w których jądro na coś czeka. W generic i trimmed ok. 0,4 s przed montowaniem dysku jądro czeka na wykrycie myszy PS/2 (`input: ImExPS/2 Generic Explorer Mouse`). Maszyna `pc` zawsze ma kontroler PS/2, choć my z niego nie korzystamy. Wykrywanie idzie asynchronicznie, więc nie widać go w czasach initcalli.

Sprawdź to bez przebudowy jądra, wyłączając port myszy parametrem:

```bash
python3 scripts/bench.py -n 20 generic generic:i8042.noaux trimmed trimmed:i8042.noaux minimal
python3 scripts/report.py
```

Składnia `wariant:parametr1,parametr2` uruchamia to samo jądro z dodatkowymi parametrami. Wniosek na slajd: czas startu zależy głównie od kilku wolnych operacji, a nie od liczby sterowników. Wycinanie nieużywanych sterowników daje przede wszystkim oszczędność RAM i rozmiaru.

### 8. (Bonus) Kompresja jądra

Dobry punkt za „wkład własny”: mniejszy plik nie zawsze oznacza szybszy start, bo jądro trzeba jeszcze rozpakować.

```bash
for c in xz lz4 zstd; do COMP=$c ./scripts/02-build-kernels.sh minimal; done
python3 scripts/bench.py -n 20 minimal minimal-xz minimal-lz4 minimal-zstd -o results/compression/runs.csv
python3 scripts/report.py --runs results/compression/runs.csv --out results/compression
```

Patrz na `wall_time.png`: dekompresja dzieje się przed startem zegara jądra, więc widać ją tylko w pomiarze z hosta.

---

## Część B: próba i prezentacja

### 9. Próba generalna

```bash
./demo.sh
```

Cztery kroki, Enter przechodzi dalej (razem ~4 min):

1. **Konfiguracje**: tabela opcji, obiektów w `drivers/` i rozmiarów (bez bootowania).
2. **Boot obok siebie**: tmux z dwoma panelami, generic po lewej i minimal po prawej. Jedno Enter startuje obie maszyny naraz. Panele są zsynchronizowane, więc `root` i `kinfo` wpisujesz raz, a trafia do obu. Wyjście z obu: Ctrl-A, X.
3. **Pomiar na żywo**: 5 bootów każdego wariantu (`LIVE_RUNS=3 ./demo.sh`, jeśli brakuje czasu).
4. **Wyniki**: tabela i wykresy z pomiaru na żywo. Jeśli pomiar padł, pokazuje wyniki z kroku 6.

Pojedyncze kroki: `./demo.sh 2`, `./demo.sh 3 4`. Inne panele: `DEMO_LEFT=trimmed DEMO_RIGHT=minimal ./demo.sh 2`.

### 10. Co mówić w trakcie

| Krok | Na ekranie | Do powiedzenia |
|---|---|---|
| 1 | tabela konfiguracji | „Te same źródła, różni się tylko `.config`. Minimal ma ułamek opcji i obiektów w `drivers/`.” |
| 2 | boot w dwóch panelach | „Ten sam sprzęt, ten sam rootfs, różni się tylko jądro.” Pokaż, który panel pierwszy dochodzi do loginu. Potem `kinfo`: „Porównajcie liczbę zarejestrowanych sterowników. W minimal sterownik mają tylko urządzenia, z których system faktycznie korzysta.” |
| 3 | kolejne booty z wynikami | „Jeden boot to anegdota, więc mierzę wiele razy, na zmianę, i podaję średnią z odchyleniem.” |
| 4 | tabela + wykresy | Najpierw czas jądra (największa różnica w procentach), potem RAM. Na koniec kompromisy: brak ACPI/poweroff, brak modułów, brak USB. Takie jądro działa tylko na tym sprzęcie. |

### 11. Nagranie awaryjne (max 3 min, do repozytorium)

Najprościej: `LIVE_RUNS=3 ./demo.sh` i nagrywanie ekranu (OBS, wbudowany rekorder GNOME: Ctrl+Shift+Alt+R). Zapisz jako `media/demo.mp4` i podlinkuj w README.

Wersja terminalowa, która odtwarza się prosto na GitHubie: `asciinema rec media/demo.cast`, potem `agg media/demo.cast media/demo.gif`.

### 12. W dniu prezentacji

- [ ] Wszystko zbudowane, a `./demo.sh` przeszedł na tym laptopie dziś rano
- [ ] Laptop na zasilaczu (tryb oszczędzania energii zawyża czasy)
- [ ] Zamknięte ciężkie programy (przeglądarka z 40 kartami też liczy się do pomiaru)
- [ ] Duża czcionka w terminalu (Ctrl + / Ctrl Shift +), terminal na pełny ekran
- [ ] Sprawdzone, że tmux mieści dwa panele w rozdzielczości projektora
- [ ] Gotowe `results/` z próby na wypadek, gdyby pomiar na żywo padł (`./demo.sh 4`)
- [ ] Nagranie awaryjne w repo, repo opublikowane **przed** terminem

---

## Ściąga komend

```bash
./scripts/00-check-deps.sh                 # zależności
./scripts/01-build-rootfs.sh               # Buildroot: rootfs + toolchain + źródła jądra
./scripts/02-build-kernels.sh [wariant]    # jądra: generic trimmed minimal
./scripts/run.sh <wariant>                 # boot interaktywny (root, kinfo, Ctrl-A X)
./scripts/run.sh <wariant> --dry-run       # pokaż komendę QEMU (dobra na slajd)
python3 scripts/bench.py -n 20             # pomiary
python3 scripts/bench.py --initcalls       # analiza initcalli
python3 scripts/report.py                  # tabela + wykresy -> results/
./demo.sh                                  # prowadzone demo
```

Ustawienia (RAM, liczba CPU, ścieżki, liczba bootów) są w `config.env`. Własne zmiany zapisuj w `config.local.env`.
