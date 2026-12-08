#!/usr/bin/env python3
"""Wielokrotny boot wariantów w QEMU i zbieranie pomiarów.

  python3 scripts/bench.py                       # generic trimmed minimal, RUNS razy każdy
  python3 scripts/bench.py -n 20 generic minimal # wybrane warianty, 20 bootów
  python3 scripts/bench.py --initcalls           # 1 boot z initcall_debug -> results/initcalls/*.dmesg
  python3 scripts/bench.py generic generic:i8042.noaux   # ten sam kernel z dodatkowym parametrem

Każdy boot: start QEMU -> czekamy na linię BOOTSTATS (wypisuje ją S99bootstats
w rootfs) i prompt "login:" -> zamykamy QEMU. Warianty uruchamiamy na zmianę
(generic, trimmed, minimal, generic, ...), żeby ewentualne wahania obciążenia
komputera rozkładały się równo na wszystkie warianty.
"""
import argparse
import csv
import os
import re
import select
import signal
import subprocess
import sys
import time
from pathlib import Path

from common import ROOT, cfg, split_spec

C = cfg()
RESULTS = Path(C["RESULTS"])
RUN_SH = ROOT / "scripts" / "run.sh"

FIELDS = ["variant", "run", "ok", "error", "accel", "vm_mem_mb", "vm_smp",
          "wall_login_s", "kernel_init_s", "uptime_s",
          "memtotal_kb", "memfree_kb", "memavail_kb", "slab_kb", "drivers",
          "kernel", "kmem"]


def stop(proc):
    if proc.poll() is not None:
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)
        proc.wait(timeout=5)
    except (ProcessLookupError, subprocess.TimeoutExpired):
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()


def boot_once(variant, log_path, timeout, initcalls=False):
    """Jeden boot. Zwraca słownik z pomiarami (i ewentualnie listą linii dmesg)."""
    build, params = split_spec(variant)
    cmd = [str(RUN_SH), build, "--quiet"] + (["--initcalls"] if initcalls else [])
    if params:
        cmd += ["--append", params]
    res = {"variant": variant, "ok": 0, "error": ""}
    raw = bytearray()
    pending = b""
    dmesg, in_dmesg = [], False
    stats_seen = False

    t0 = time.monotonic()
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, start_new_session=True)
    fd = proc.stdout.fileno()
    try:
        while True:
            left = t0 + timeout - time.monotonic()
            if left <= 0:
                res["error"] = f"timeout ({timeout:.0f} s)"
                break
            ready, _, _ = select.select([fd], [], [], min(left, 0.5))
            if not ready:
                if proc.poll() is not None:
                    res["error"] = res["error"] or "QEMU zakończył działanie"
                    break
                continue
            chunk = os.read(fd, 65536)
            now = time.monotonic() - t0
            if not chunk:
                res["error"] = res["error"] or "QEMU zakończył działanie"
                break
            raw += chunk
            pending += chunk
            *lines, pending = pending.split(b"\n")
            for bline in lines:
                line = bline.decode("utf-8", "replace").rstrip("\r")
                if line.startswith("BOOTSTATS "):
                    stats_seen = True
                    for kv in line.split()[1:]:
                        k, _, v = kv.partition("=")
                        res[k] = v
                elif line.startswith("BOOTSTATS_KMEM "):
                    res["kmem"] = line[len("BOOTSTATS_KMEM "):]
                elif line == "BOOTSTATS_DMESG_BEGIN":
                    in_dmesg = True
                elif line == "BOOTSTATS_DMESG_END":
                    in_dmesg = False
                elif in_dmesg:
                    dmesg.append(line)
                if "Kernel panic" in line:
                    res["error"] = "kernel panic"
            if re.search(rb"login: ?$", pending) and not in_dmesg:
                res["wall_login_s"] = f"{now:.3f}"
                res["ok"] = 1 if stats_seen else 0
                if not stats_seen:
                    res["error"] = "brak linii BOOTSTATS (czy S99bootstats jest w rootfs?)"
                break
    finally:
        stop(proc)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_bytes(bytes(raw))

    if res["ok"] and "uptime" in res:
        res["uptime_s"] = res.pop("uptime")
        res["kernel_init_s"] = res.pop("kernel_init", "NA")
    res["dmesg"] = dmesg
    return res


def tail(path, n=25):
    try:
        lines = path.read_text("utf-8", "replace").splitlines()
    except OSError:
        return ""
    return "\n".join("      " + line for line in lines[-n:])


def describe(r):
    mib = lambda kb: f"{int(kb) / 1024:.0f} MiB" if kb else "?"
    sec = lambda x: f"{float(x):6.3f}" if x not in (None, "", "NA") else "     ?"
    return (f"login po {float(r['wall_login_s']):6.2f} s | jądro {sec(r.get('kernel_init_s'))} s"
            f" | system {sec(r.get('uptime_s'))} s | MemTotal {mib(r.get('memtotal_kb'))}"
            f" | wolne {mib(r.get('memavail_kb'))} | sterowniki {r.get('drivers', '?')}")


def check_variants(variants):
    for v in variants:
        build, _ = split_spec(v)
        img = Path(C["KBUILD"]) / build / "arch/x86/boot/bzImage"
        if not img.exists():
            sys.exit(f"Brak {img} - zbuduj: ./scripts/02-build-kernels.sh {build.split('-')[0]}")


def run_initcalls(variants, timeout):
    outdir = RESULTS / "initcalls"
    outdir.mkdir(parents=True, exist_ok=True)
    for v in variants:
        print(f"[{v}] boot z initcall_debug...", flush=True)
        r = boot_once(v, RESULTS / "logs" / f"{v}-initcalls.log", timeout, initcalls=True)
        if not r["dmesg"]:
            print(f"  ✘ nie udało się zebrać dmesg: {r['error'] or 'brak danych'}")
            print(tail(RESULTS / "logs" / f"{v}-initcalls.log"))
            continue
        out = outdir / f"{v}.dmesg"
        out.write_text("\n".join(r["dmesg"]) + "\n")
        n = sum(1 for line in r["dmesg"] if " initcall " in line and " returned " in line)
        print(f"  ✔ {out}  ({n} initcalli)")
    print("\nAnaliza i wykresy: python3 scripts/report.py")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("variants", nargs="*", default=["generic", "trimmed", "minimal"])
    ap.add_argument("-n", "--runs", type=int, default=int(C["RUNS"]), help="bootów na wariant")
    ap.add_argument("--warmup", type=int, default=1, help="bootów rozgrzewkowych (nie liczą się)")
    ap.add_argument("--timeout", type=float, default=float(C["BOOT_TIMEOUT"]))
    ap.add_argument("-o", "--out", type=Path, default=RESULTS / "runs.csv")
    ap.add_argument("--initcalls", action="store_true", help="tryb analizy initcalli")
    a = ap.parse_args()

    check_variants(a.variants)
    if a.initcalls:
        return run_initcalls(a.variants, a.timeout)

    a.out.parent.mkdir(parents=True, exist_ok=True)
    print(f"QEMU: {C['ACCEL']}, {C['VM_SMP']} vCPU, {C['VM_MEM_MB']} MiB | "
          f"bootów na wariant: {a.runs} (+{a.warmup} rozgrzewka) | wyniki: {a.out}")
    if C["ACCEL"] != "kvm":
        print("  ! bez KVM boot jest kilka razy wolniejszy - porównuj warianty między sobą")

    failed = set()
    with open(a.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        for i in range(-a.warmup, a.runs):
            for v in a.variants:
                if v in failed:
                    continue
                label = "rozgrzewka" if i < 0 else f"{i + 1}/{a.runs}"
                log = RESULTS / "logs" / (f"{v}-warmup{-i}.log" if i < 0 else f"{v}-{i + 1:02d}.log")
                r = boot_once(v, log, a.timeout)
                r.update(run=i + 1, accel=C["ACCEL"], vm_mem_mb=C["VM_MEM_MB"], vm_smp=C["VM_SMP"])
                if not r["ok"]:
                    failed.add(v)
                    print(f"[{v:<12} {label:>10}] ✘ {r['error']}  (log: {log})")
                    print(tail(log))
                    print(f"  -> pomijam {v}. Uruchom ./scripts/run.sh {v}, żeby zobaczyć cały boot.")
                    continue
                print(f"[{v:<12} {label:>10}] {describe(r)}", flush=True)
                if i >= 0:
                    w.writerow(r)
                    f.flush()

    print(f"\nZapisano {a.out}. Tabela i wykresy: python3 scripts/report.py"
          + ("" if a.out == RESULTS / "runs.csv" else f" --runs {a.out}"))
    return 1 if failed else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit("\nPrzerwano.")
