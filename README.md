# CheburBreak

Generates a self-contained [nftables](https://nftables.org) file containing IP address ranges for one or more countries and a mangle chain that marks matching packets with a configurable firewall mark. Intended as the geolocation layer for policy-based routing setups.

The container downloads current IP range data from [DB-IP](https://db-ip.com/) (or MaxMind), groups ranges by country and address family, and writes a single ready-to-load `.nft` file. What you do after — routing by fwmark, VPN bypass, traffic shaping — is entirely up to you.

Built on top of [chr0mag/geoipsets](https://github.com/chr0mag/geoipsets).

## Output

Running the container produces `cheburbreak.nft` in the repo root:

```nft
# cheburbreak - generated 2026-04-19 03:00 UTC
# countries: RU
# provider:  dbip

table inet cheburbreak {
    set RU_ipv4 {
        type ipv4_addr
        flags interval
        auto-merge
        elements = {
            1.2.3.0-1.2.3.255,
            5.8.0.0-5.8.7.255,
            ...
        }
    }

    chain mark_geoip {
        type filter hook prerouting priority mangle; policy accept;
        ip daddr @RU_ipv4 meta mark set 0x100
    }
}
```

The sets use nftables [interval set](https://wiki.nftables.org/wiki-nftables/index.php/Intervals_in_sets) syntax with IP range notation (`start-end`). The `mark_geoip` chain fires at mangle/prerouting and stamps every packet destined for a listed country with the configured fwmark. Load it with:

```sh
nft -f cheburbreak.nft
```

## Quick start

```sh
# 1. clone and enter
git clone https://github.com/GlebChili/CheburBreak && cd CheburBreak

# 2. (optional) edit config.env

# 3. build and run
docker compose run --rm cheburbreak

# output is written to ./cheburbreak.nft
```

## Configuration

All options are set via environment variables. The defaults in `config.env` are:

| Variable | Default | Description |
|---|---|---|
| `COUNTRIES` | `RU` | Comma-separated [ISO 3166-1 alpha-2](https://en.wikipedia.org/wiki/ISO_3166-1_alpha-2) country codes |
| `ENABLE_IPV6` | `false` | Set to `true` to also generate IPv6 sets |
| `TABLE_NAME` | `cheburbreak` | nftables table name in the output file |
| `PROVIDER` | `dbip` | Data provider: `dbip` (no account needed) or `maxmind` |
| `OUTPUT_DIR` | `/data` | Directory inside the container where the file is written |
| `FWMARK` | `0x100` | Firewall mark set on packets matching the generated sets |

To override without editing `config.env`, create a `config.local.env` file (it is gitignored) and pass it to compose:

```sh
docker compose --env-file config.local.env run --rm cheburbreak
```

### Multiple countries

```env
COUNTRIES=RU,BY,CN
```

This produces one set per country per address family: `RU_ipv4`, `BY_ipv4`, `CN_ipv4`.

### IPv6

```env
ENABLE_IPV6=true
```

Adds `RU_ipv6` (type `ipv6_addr`) alongside `RU_ipv4`.

## Scheduling

The container exits after writing the file. Schedule it on the host as needed.

**Cron (any Linux host):**

```sh
# /etc/crontab or crontab -e
0 3 * * 0  docker compose -f /path/to/cheburbreak/compose.yml run --rm cheburbreak
```

**OpenWrt** — add to `/etc/crontabs/root`:

```sh
0 3 * * 0 docker compose -f /root/cheburbreak/compose.yml run --rm cheburbreak
```

Then enable and start cron if not already running:

```sh
/etc/init.d/cron enable && /etc/init.d/cron start
```

**systemd timer (Ubuntu):**

```ini
# /etc/systemd/system/cheburbreak.service
[Unit]
Description=CheburBreak geoip set update

[Service]
Type=oneshot
WorkingDirectory=/opt/cheburbreak
ExecStart=docker compose run --rm cheburbreak
```

```ini
# /etc/systemd/system/cheburbreak.timer
[Unit]
Description=CheburBreak weekly update

[Timer]
OnCalendar=Sun 03:00
Persistent=true

[Install]
WantedBy=timers.target
```

```sh
systemctl enable --now cheburbreak.timer
```

## Using the generated file

After loading the file, packets destined for addresses in the configured countries are marked with `FWMARK`. Use that mark in your routing policy:

```sh
# route marked packets through a dedicated table (e.g. WAN bypass)
ip rule add fwmark 0x100 table 100
ip route add default via <WAN_GW> dev <WAN_IFACE> table 100
```

On OpenWrt, configure the equivalent rule via the `pbr` package or a hotplug script.

## Requirements

- Docker with Compose v2
- Network access to `download.db-ip.com` (or MaxMind servers if using `PROVIDER=maxmind`)

## Data sources

- **DB-IP** (default): [db-ip.com/db/download/ip-to-country-lite](https://db-ip.com/db/download/ip-to-country-lite) — free, no account required, updated monthly
- **MaxMind**: requires a free [GeoLite2 account](https://dev.maxmind.com/geoip/geolite2-free-geolocation-data) and license key passed via `config.env`

IP range data is fetched fresh on every run.

## License

[GPL v3](LICENSE) — same license as [chr0mag/geoipsets](https://github.com/chr0mag/geoipsets), which this project depends on.
