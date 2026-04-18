#!/usr/bin/env python3
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

COUNTRIES   = [c.strip().upper() for c in os.environ.get("COUNTRIES", "RU").split(",") if c.strip()]
ENABLE_IPV6 = os.environ.get("ENABLE_IPV6", "false").lower() in ("true", "1", "yes")
OUTPUT_DIR  = Path(os.environ.get("OUTPUT_DIR", "/data"))
TABLE_NAME  = os.environ.get("TABLE_NAME", "cheburbreak")
PROVIDER    = os.environ.get("PROVIDER", "dbip")
FWMARK      = os.environ.get("FWMARK", "0x100")


def run_geoipsets(countries: list[str], families: list[str], out: Path) -> None:
    cmd = [
        "geoipsets",
        "--firewall", "nftables",
        "--address-family", *families,
        "--countries", ",".join(countries),
        "--output-dir", str(out),
        "--no-checksum",
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(result.stderr, file=sys.stderr)
        sys.exit(1)


def read_elements(raw_dir: Path, country: str, family: str) -> list[str]:
    # geoipsets writes: {raw_dir}/geoipsets/{provider}/nftset/{family}/{CC}.{family}
    path = raw_dir / "geoipsets" / PROVIDER / "nftset" / family / f"{country}.{family}"
    if not path.exists():
        return []

    elements = []
    inside = False
    for line in path.read_text().splitlines():
        stripped = line.strip().rstrip(",")
        if "{" in line:
            inside = True
            continue
        if "}" in line:
            break
        if inside and stripped:
            elements.append(stripped)
    return elements


def write_nft(dest: Path, sets: list[tuple[str, str, list[str]]]) -> None:
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        f"# cheburbreak - generated {ts}",
        f"# countries: {', '.join(COUNTRIES)}",
        f"# provider:  {PROVIDER}",
        "",
        f"table inet {TABLE_NAME} {{",
    ]
    for set_name, type_str, elements in sets:
        lines += [
            f"    set {set_name} {{",
            f"        type {type_str}",
             "        flags interval",
             "        auto-merge",
             "        elements = {",
        ]
        for i, elem in enumerate(elements):
            sep = "," if i < len(elements) - 1 else ""
            lines.append(f"            {elem}{sep}")
        lines += ["        }", "    }", ""]

    lines += [
        "    chain mark_geoip {",
        "        type filter hook prerouting priority mangle; policy accept;",
    ]
    for set_name, type_str, _ in sets:
        addr = "ip" if type_str == "ipv4_addr" else "ip6"
        lines.append(f"        {addr} daddr @{set_name} meta mark set {FWMARK}")
    lines += ["    }", ""]

    lines.append("}")
    dest.write_text("\n".join(lines) + "\n")


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    families = ["ipv4", "ipv6"] if ENABLE_IPV6 else ["ipv4"]

    with tempfile.TemporaryDirectory() as raw:
        raw_path = Path(raw)
        print(f"fetching: countries={','.join(COUNTRIES)} families={','.join(families)} provider={PROVIDER}")
        run_geoipsets(COUNTRIES, families, raw_path)

        sets = []
        for country in COUNTRIES:
            for family in families:
                elements = read_elements(raw_path, country, family)
                if not elements:
                    print(f"warning: no data for {country}/{family}", file=sys.stderr)
                    continue
                type_str = "ipv4_addr" if family == "ipv4" else "ipv6_addr"
                sets.append((f"{country}_{family}", type_str, elements))
                print(f"  {country}/{family}: {len(elements)} ranges")

    if not sets:
        print("error: no data produced", file=sys.stderr)
        sys.exit(1)

    dest = OUTPUT_DIR / f"{TABLE_NAME}.nft"
    write_nft(dest, sets)
    print(f"written: {dest}")


if __name__ == "__main__":
    main()
