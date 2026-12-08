#!/usr/bin/env python3
"""Tabele i wykresy do slajdów.

  python3 scripts/report.py                       # results/runs.csv -> results/summary.md + *.png
  python3 scripts/report.py --runs results/live-runs.csv --out results/live
  python3 scripts/report.py --static              # tylko konfiguracja i rozmiary (bez bootowania)

Analizę initcalli dołącza automatycznie, jeśli istnieją pliki results/initcalls/*.dmesg
(tworzy je: python3 scripts/bench.py --initcalls).
"""
import argparse
import csv
import datetime as dt
import re
import shutil
import statistics as st
import subprocess
import sys
from pathlib import Path

from common import ROOT, cfg, split_spec, variant_sort_key

C = cfg()
KBUILD = Path(C["KBUILD"])
KSRC = Path(C["KSRC"])
RESULTS = Path(C["RESULTS"])

# Paleta: dwa pierwsze sloty kategoryczne + atrament i siatka (jasne tło slajdów)
S1, S2 = "#257de0", "#f47230"
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"


# ------------------------------------------------------------------ dane statyczne
def static_info(v):
    d = KBUILD / split_spec(v)[0]
    info = {"variant": v}
    img = d / "arch/x86/boot/bzImage"
    info["bzimage_b"] = img.stat().st_size if img.exists() else None
    vml = d / "vmlinux"
    if vml.exists() and shutil.which("size"):
        out = subprocess.run(["size", str(vml)], capture_output=True, text=True).stdout.splitlines()
        if len(out) >= 2:
            text, data, bss = (int(x) for x in out[1].split()[:3])
            info["vmlinux_mem_b"] = text + data + bss
    conf = d / ".config"
    if conf.exists():
        lines = conf.read_text().splitlines()
        info["opts_y"] = sum(1 for x in lines if x.startswith("CONFIG_") and x.endswith("=y"))
        info["opts_m"] = sum(1 for x in lines if x.startswith("CONFIG_") and x.endswith("=m"))
    bt = d / ".build_time_s"
    info["build_s"] = int(bt.read_text().strip()) if bt.exists() else None
    drv = d / "drivers"
    info["driver_objs"] = sum(1 for _ in drv.rglob("*.o")) if drv.exists() else None
    return info


def built_variants():
    if not KBUILD.exists():
        return []
    vs = [p.name for p in KBUILD.iterdir() if (p / "arch/x86/boot/bzImage").exists()]
    return sorted(vs, key=variant_sort_key)


# ------------------------------------------------------------------ pomiary bootu
def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def load_runs(path):
    rows = {}
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            if r.get("ok") == "1":
                rows.setdefault(r["variant"], []).append(r)
    return rows


def ms(vals):
    vals = [v for v in vals if v is not None]
    if not vals:
        return None
    return (st.mean(vals), st.stdev(vals) if len(vals) > 1 else 0.0, len(vals))


def aggregate(rows):
    out = {}
    for v, rs in rows.items():
        vm = num(rs[0]["vm_mem_mb"])
        k = [num(r["kernel_init_s"]) for r in rs]
        up = [num(r["uptime_s"]) for r in rs]
        tot = [num(r["memtotal_kb"]) for r in rs]
        av = [num(r["memavail_kb"]) for r in rs]
        out[v] = {
            "n": len(rs),
            "kernel_init_s": ms(k),
            "uptime_s": ms(up),
            "userspace_s": ms([u - ki for u, ki in zip(up, k) if u is not None and ki is not None]),
            "wall_login_s": ms([num(r["wall_login_s"]) for r in rs]),
            "static_mib": ms([vm - t / 1024 for t in tot if t is not None]),
            "used_mib": ms([(t - a) / 1024 for t, a in zip(tot, av) if t is not None and a is not None]),
            "drivers": ms([num(r["drivers"]) for r in rs]),
            "kernel": rs[0].get("kernel", ""),
            "accel": rs[0].get("accel", ""),
            "vm_mem_mb": rs[0].get("vm_mem_mb", ""),
            "vm_smp": rs[0].get("vm_smp", ""),
        }
    return out


# ------------------------------------------------------------------ initcalle
INITCALL_RE = re.compile(r"^\[\s*([\d.]+)\]\s+initcall (\S+) returned (-?\d+) after (\d+) usecs")
CALLING_RE = re.compile(r"^(\[\s*[\d.]+\]\s+calling  )(\S+)( @ .*)$")


def load_sysmap(v):
    """Minimalne jądro nie ma KALLSYMS, więc w logu są adresy - tłumaczymy je przez System.map."""
    m = {}
    p = KBUILD / split_spec(v)[0] / "System.map"
    if p.exists():
        for line in p.read_text().splitlines():
            parts = line.split()
            if len(parts) >= 3:
                try:
                    m[int(parts[0], 16)] = parts[2]
                except ValueError:
                    pass
    return m


def fn_name(raw, sysmap):
    if raw.startswith("0x"):
        try:
            return sysmap.get(int(raw, 16), raw)
        except ValueError:
            return raw
    return raw.split("+")[0]


def analyze_initcalls(v, outdir):
    path = RESULTS / "initcalls" / f"{v}.dmesg"
    if not path.exists():
        return None
    sysmap = load_sysmap(v)
    calls, fixed = [], []
    for line in path.read_text().splitlines():
        m = INITCALL_RE.match(line)
        if m:
            name = fn_name(m.group(2), sysmap)
            calls.append((name, int(m.group(4))))
            line = line.replace(m.group(2), f"{name}+0x0/0x0", 1) if m.group(2).startswith("0x") else line
        else:
            c = CALLING_RE.match(line)
            if c and c.group(2).startswith("0x"):
                line = f"{c.group(1)}{fn_name(c.group(2), sysmap)}+0x0/0x0{c.group(3)}"
        fixed.append(line)
    if not calls:
        return None
    # Wykres "bootgraph" ze skryptu jądra (SVG, otwórz w przeglądarce)
    bg = KSRC / "scripts" / "bootgraph.pl"
    if bg.exists() and shutil.which("perl"):
        svg = subprocess.run(["perl", str(bg)], input="\n".join(fixed) + "\n",
                             capture_output=True, text=True).stdout
        if svg.strip():
            (outdir / f"bootgraph_{v}.svg").write_text(svg)
    total = sum(u for _, u in calls)
    slowest = max(calls, key=lambda c: c[1])
    return {"count": len(calls), "total_ms": total / 1000, "slowest": slowest, "calls": calls,
            "gaps": log_gaps(fixed)}


TS_RE = re.compile(r"^\[\s*([\d.]+)\]\s?(.*)$")


def log_gaps(lines, top=3):
    """Najdłuższe przerwy między kolejnymi liniami dmesg aż do startu /sbin/init.
    Pokazują czekanie, którego nie widać w czasach initcalli (np. asynchroniczne
    wykrywanie urządzeń, na które jądro czeka przed zamontowaniem dysku)."""
    ts = []
    for line in lines:
        m = TS_RE.match(line)
        if m:
            ts.append((float(m.group(1)), m.group(2).strip()))
            if "Run /sbin/init" in line:
                break
    gaps = []
    for (t1, l1), (t2, l2) in zip(ts, ts[1:]):
        if l2.startswith("initcall ") and l1.startswith("calling "):
            continue  # to czas samego initcalla - jest na wykresie initcalli
        gaps.append(((t2 - t1) * 1000, t1, l1, l2))
    return sorted(gaps, reverse=True)[:top]


# ------------------------------------------------------------------ formatowanie
def boots(n):
    """Polska odmiana: 1 boot, 2-4 booty, 5+ bootów (ale 12-14 bootów)."""
    if n == 1:
        return "1 boot"
    if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        return f"{n} booty"
    return f"{n} bootów"


def fmt_pm(a, digits=3):
    if not a:
        return "-"
    m, s, _ = a
    return f"{m:.{digits}f} ± {s:.{digits}f}"


def rel(a, base):
    if not a or not base or not base[0]:
        return ""
    d = (a[0] - base[0]) / base[0] * 100
    return "" if abs(d) < 0.5 else f" ({d:+.0f}%)".replace("-", "−")


def size_mib(b):
    return "-" if b is None else f"{b / 2**20:.1f} MiB"


def table(headers, rows, markdown=False):
    if markdown:
        out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
        out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
        return "\n".join(out)
    w = [max(len(str(x)) for x in col) for col in zip(headers, *rows)]
    line = lambda r: "  ".join(str(c).ljust(n) for c, n in zip(r, w))
    return "\n".join([line(headers), "  ".join("-" * n for n in w)] + [line(r) for r in rows])


def static_table(variants, markdown=False):
    infos = [static_info(v) for v in variants]
    base = infos[0]
    rows = []
    for i in infos:
        rb = rel((i["bzimage_b"], 0, 1) if i["bzimage_b"] else None, (base["bzimage_b"], 0, 1))
        rv = rel((i.get("vmlinux_mem_b"), 0, 1) if i.get("vmlinux_mem_b") else None,
                 (base.get("vmlinux_mem_b"), 0, 1))
        rows.append([i["variant"], i.get("opts_y", "-"), i.get("opts_m", "-"),
                     i["driver_objs"] if i["driver_objs"] is not None else "-",
                     size_mib(i["bzimage_b"]) + rb, size_mib(i.get("vmlinux_mem_b")) + rv,
                     f"{i['build_s']} s" if i["build_s"] is not None else "-"])
    headers = ["Wariant", "Opcje =y", "Opcje =m", "Obiekty w drivers/", "bzImage",
               "vmlinux w RAM", "Czas budowania"]
    return table(headers, rows, markdown), infos


def boot_table(variants, agg, markdown=False):
    base = agg[variants[0]]
    rows = []
    for v in variants:
        a = agg[v]
        rows.append([
            v,
            fmt_pm(a["kernel_init_s"]) + rel(a["kernel_init_s"], base["kernel_init_s"]),
            fmt_pm(a["uptime_s"]) + rel(a["uptime_s"], base["uptime_s"]),
            fmt_pm(a["wall_login_s"], 2) + rel(a["wall_login_s"], base["wall_login_s"]),
            fmt_pm(a["static_mib"], 1) + rel(a["static_mib"], base["static_mib"]),
            fmt_pm(a["used_mib"], 1) + rel(a["used_mib"], base["used_mib"]),
            f"{a['drivers'][0]:.0f}" if a["drivers"] else "-",
            a["n"],
        ])
    headers = ["Wariant", "Jądro gotowe [s]", "System gotowy [s]", "Do loginu, z hosta [s]",
               "RAM zajęty na stałe [MiB]", "RAM zajęty po starcie [MiB]", "Sterowniki", "N"]
    return table(headers, rows, markdown)


# ------------------------------------------------------------------ wykresy
def mpl():
    try:
        import matplotlib
    except ImportError:
        print("  ! brak matplotlib - pomijam wykresy (sudo apt install python3-matplotlib)")
        return None
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 11, "text.color": INK,
        "axes.edgecolor": AXIS, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK,
        "figure.facecolor": "white", "axes.facecolor": "white", "savefig.dpi": 200,
    })
    return plt


def hbars(plt, path, title, subtitle, cats, series, fmt_total, xlabel, left_margin=None,
          label_size=12):
    """Poziome słupki (opcjonalnie skumulowane). series = [(etykieta, wartości, kolor), ...]"""
    n = len(cats)
    if left_margin is None:
        left_margin = max(0.12, 0.04 + 0.0105 * max(len(c) for c in cats) * label_size / 12)
    legend = len(series) > 1
    head = 1.0 + (0.4 if legend else 0)
    fig_h = head + 0.55 + (0.5 if n <= 6 else 0.3) * n
    fig, ax = plt.subplots(figsize=(10, fig_h))
    ys = list(range(n))
    acc = [0.0] * n
    for label, vals, color in series:
        ax.barh(ys, vals, left=acc, height=0.5, color=color, edgecolor="white", linewidth=2,
                label=label)
        acc = [a + v for a, v in zip(acc, vals)]
    xmax = max(acc) if acc and max(acc) > 0 else 1
    for y, t in zip(ys, acc):
        ax.text(t + xmax * 0.012, y, fmt_total(t), va="center", ha="left", color=INK,
                fontsize=12, fontweight="bold")
    ax.set_yticks(ys, cats)
    ax.invert_yaxis()
    ax.set_xlim(0, xmax * 1.17)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right", "bottom"):
        ax.spines[s].set_visible(False)
    ax.spines["left"].set_color(AXIS)
    ax.tick_params(axis="x", length=0)
    ax.tick_params(axis="y", length=0, labelsize=label_size)
    ax.set_xlabel(xlabel)
    fig.text(0.02, 1 - 0.28 / fig_h, title, fontsize=15, fontweight="bold", va="top")
    fig.text(0.02, 1 - 0.62 / fig_h, subtitle, fontsize=10.5, color=INK2, va="top")
    if legend:
        ax.legend(loc="lower left", bbox_to_anchor=(0, 1.03), ncol=len(series), frameon=False,
                  fontsize=10.5, handlelength=1.1, borderaxespad=0, labelcolor=INK2)
    fig.subplots_adjust(left=left_margin, right=0.97, top=1 - head / fig_h, bottom=0.5 / fig_h)
    fig.savefig(path)
    plt.close(fig)
    return path


def charts(plt, variants, agg, infos, inits, outdir):
    out = []
    a0 = agg[variants[0]]
    n = min(agg[v]["n"] for v in variants)
    hw = f"QEMU {a0['accel']}, {a0['vm_smp']} vCPU, {a0['vm_mem_mb']} MiB"
    mean = lambda x: x[0] if x else 0.0

    out.append(hbars(
        plt, outdir / "boot_time.png", "Czas startu systemu",
        f"średnia, {boots(n)} na wariant · {hw} · zegar maszyny (/proc/uptime, dmesg)", variants,
        [("jądro (do uruchomienia /sbin/init)", [mean(agg[v]["kernel_init_s"]) for v in variants], S1),
         ("skrypty startowe (do gotowości systemu)", [mean(agg[v]["userspace_s"]) for v in variants], S2)],
        lambda t: f"{t:.2f} s", "sekundy"))

    vm = a0["vm_mem_mb"]
    out.append(hbars(
        plt, outdir / "memory.png", "Pamięć RAM zajęta po starcie",
        f"maszyna ma {vm} MiB · na stałe = {vm} MiB − MemTotal · po starcie = MemTotal − MemAvailable",
        variants,
        [("zajęta na stałe przez jądro", [mean(agg[v]["static_mib"]) for v in variants], S1),
         ("zajęta po starcie (alokacje jądra i programów)", [mean(agg[v]["used_mib"]) for v in variants], S2)],
        lambda t: f"{t:.0f} MiB", "MiB"))

    out.append(hbars(
        plt, outdir / "wall_time.png", "Od startu QEMU do promptu logowania",
        f"średnia, {boots(n)} na wariant · mierzone z hosta: firmware + dekompresja jądra + boot + skrypty",
        variants, [("", [mean(agg[v]["wall_login_s"]) for v in variants], S1)],
        lambda t: f"{t:.2f} s", "sekundy"))

    sizes = {i["variant"]: i["bzimage_b"] for i in infos}
    if all(sizes.get(v) for v in variants):
        out.append(hbars(
            plt, outdir / "kernel_size.png", "Rozmiar obrazu jądra (bzImage)",
            "skompresowany plik, który ładuje bootloader · rozmiar w pamięci (vmlinux) w tabeli",
            variants, [("", [sizes[v] / 2**20 for v in variants], S1)],
            lambda t: f"{t:.1f} MiB", "MiB"))

    for v, ic in inits.items():
        top = sorted(ic["calls"], key=lambda c: c[1], reverse=True)[:15]
        out.append(hbars(
            plt, outdir / f"initcalls_{v}.png", f"Najwolniejsze initcalle: {v}",
            f"{ic['count']} initcalli, łącznie {ic['total_ms']:.0f} ms · boot z initcall_debug",
            [c[0] for c in top], [("", [c[1] / 1000 for c in top], S1)],
            lambda t: f"{t:.1f} ms", "milisekundy", label_size=10))
    return out


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("variants", nargs="*", help="domyślnie: wszystkie z pomiarów / zbudowane")
    ap.add_argument("--runs", type=Path, default=RESULTS / "runs.csv")
    ap.add_argument("--out", type=Path, default=RESULTS)
    ap.add_argument("--static", action="store_true", help="tylko konfiguracja i rozmiary")
    ap.add_argument("--no-charts", action="store_true")
    a = ap.parse_args()

    if a.static:
        variants = a.variants or built_variants()
        if not variants:
            sys.exit("Brak zbudowanych wariantów - uruchom ./scripts/02-build-kernels.sh")
        print(static_table(variants)[0])
        return 0

    if not a.runs.exists():
        sys.exit(f"Brak {a.runs} - najpierw: python3 scripts/bench.py")
    agg = aggregate(load_runs(a.runs))
    variants = [v for v in (a.variants or sorted(agg, key=variant_sort_key)) if v in agg]
    if not variants:
        sys.exit(f"W {a.runs} nie ma udanych pomiarów")
    a.out.mkdir(parents=True, exist_ok=True)

    st_md, infos = static_table(variants, markdown=True)
    st_txt, _ = static_table(variants)
    inits = {v: ic for v in variants if (ic := analyze_initcalls(v, a.out))}

    a0 = agg[variants[0]]
    kver = re.sub(r"-[a-z0-9-]+$", "", a0["kernel"] or "")
    print("\n" + st_txt + "\n\n" + boot_table(variants, agg))
    if inits:
        ic_rows = [[v, ic["count"], f"{ic['total_ms']:.0f}",
                    f"{ic['slowest'][0]} ({ic['slowest'][1] / 1000:.1f} ms)"] for v, ic in inits.items()]
        ic_headers = ["Wariant", "Initcalle", "Łączny czas [ms]", "Najwolniejszy"]
        print("\n" + table(ic_headers, ic_rows))
        gap_rows = [[v, f"{g[0]:.0f}", f"{g[1]:.3f} s", g[3][:70]]
                    for v, ic in inits.items() for g in ic["gaps"] if g[0] >= 5]
        gap_headers = ["Wariant", "Przerwa [ms]", "Od", "Na co czekało jądro (pierwsza linia po przerwie)"]
        if gap_rows:
            print("\nNajdłuższe przerwy w logu jądra (do startu /sbin/init):\n" + table(gap_headers, gap_rows))

    pngs = []
    if not a.no_charts and (plt := mpl()):
        pngs = charts(plt, variants, agg, infos, inits, a.out)

    md = [
        "# Wyniki pomiarów", "",
        f"- Data: {dt.date.today().isoformat()}",
        f"- Maszyna: QEMU `pc` ({a0['accel']}), {a0['vm_smp']} vCPU, {a0['vm_mem_mb']} MiB RAM, "
        "dysk virtio-blk (ext4), sieć virtio-net, UART 16550",
        f"- Jądro: Linux {kver or '?'}; ten sam rootfs (Buildroot + BusyBox) dla wszystkich wariantów",
        f"- {boots(min(agg[v]['n'] for v in variants))} na wariant, warianty uruchamiane na zmianę; "
        "wartości: średnia ± odchylenie standardowe; w nawiasie zmiana względem "
        f"`{variants[0]}`",
        "", "## Konfiguracja i rozmiar", "", st_md,
        "", "## Boot i pamięć", "", boot_table(variants, agg, markdown=True),
        "", "- *Jądro gotowe*: znacznik czasu `Run /sbin/init` w dmesg",
        "- *System gotowy*: `/proc/uptime` na końcu skryptów startowych (S99bootstats)",
        "- *Do loginu, z hosta*: od uruchomienia QEMU do promptu `login:` (zawiera firmware i dekompresję)",
        f"- *RAM zajęty na stałe*: {a0['vm_mem_mb']} MiB − MemTotal (kod i dane jądra, rezerwacje)",
        "- *RAM zajęty po starcie*: MemTotal − MemAvailable",
    ]
    if inits:
        md += ["", "## Initcalle", "", table(ic_headers, ic_rows, markdown=True)]
        if gap_rows:
            md += ["", "## Najdłuższe przerwy w logu jądra", "",
                   "Czas, w którym jądro na coś czekało (do startu `/sbin/init`). "
                   "Tego nie widać w czasach initcalli.", "",
                   table(gap_headers, [r[:3] + [f"`{r[3]}`"] for r in gap_rows], markdown=True)]
    if pngs:
        md += ["", "## Wykresy", ""] + [f"![{p.stem}]({p.name})" for p in pngs]
    (a.out / "summary.md").write_text("\n".join(md) + "\n")

    print(f"\nZapisano: {a.out / 'summary.md'}")
    for p in pngs + sorted(a.out.glob("bootgraph_*.svg")):
        print(f"          {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
