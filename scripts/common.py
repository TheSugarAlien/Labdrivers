"""Wspólne dla skryptów w Pythonie: ustawienia czytane przez scripts/lib.sh,
żeby bash i Python zawsze miały te same wartości (config.env + config.local.env)."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_KEYS = ["ROOT", "BR_OUT", "KSRC", "KBUILD", "RESULTS", "VM_MEM_MB", "VM_SMP",
         "RUNS", "BOOT_TIMEOUT"]


def cfg():
    script = (
        'source "$1" >/dev/null && '
        'for k in ' + " ".join(_KEYS) + '; do printf "%s=%s\\n" "$k" "${!k}"; done; '
        'printf "ACCEL=%s\\n" "$(accel_name)"'
    )
    out = subprocess.run(["bash", "-c", script, "_", str(ROOT / "scripts" / "lib.sh")],
                         capture_output=True, text=True, check=True).stdout
    return dict(line.split("=", 1) for line in out.splitlines() if "=" in line)


def split_spec(spec):
    """'generic:i8042.noaux,foo=1' -> ('generic', 'i8042.noaux foo=1').
    Wariant można uruchomić z dodatkowymi parametrami jądra bez przebudowy."""
    build, _, params = spec.partition(":")
    return build, params.replace(",", " ")


def variant_sort_key(name):
    """generic, trimmed, minimal; warianty z kompresją i parametrami zaraz po swojej bazie."""
    order = ["generic", "trimmed", "minimal"]
    build, _, params = name.partition(":")
    base, _, comp = build.partition("-")
    return (order.index(base) if base in order else len(order), comp, params)
