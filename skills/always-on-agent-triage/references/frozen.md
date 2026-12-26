# Alive but frozen

## What happens

`MemoryHigh` in systemd is a soft limit. A process above it is not killed. The kernel slows it down until it frees memory, and an agent waiting for memory never reaches its own cleanup code. From outside it is "running" and says nothing. In our case it spent 96% of its time stalled.

## Check

```bash
systemctl --user show <unit> -p MainPID -p MemoryHigh -p ControlGroup
cat /sys/fs/cgroup/<ControlGroup>/memory.events     # "high" growing between two reads
cat /sys/fs/cgroup/<ControlGroup>/memory.pressure   # "full avg10" is the share of time lost
```

`memory.current` close to `memory.high` together with pressure proves it. A large "high" counter alone only says it happened at some point.

## Fix

Lift the soft limit first, the agent usually comes back within a minute:

```bash
systemctl --user set-property --runtime <unit> MemoryHigh=infinity
```

`--runtime` lasts until the reboot. Find the file that sets the limit with `systemctl --user cat <unit>`. If the server needs protection, `MemoryMax` with `Restart=always` fails loudly instead of freezing.

## RAM grows while idle

With glibc, freed small blocks can stay in per-thread arenas and never return to the system. `gc.collect()` does not help, because nothing is leaking in Python. For us three lines took idle growth from about 7,000 KB to 27 KB per minute:

```ini
[Service]
Environment=MALLOC_ARENA_MAX=2
Environment=MALLOC_MMAP_THRESHOLD_=65536
Environment=MALLOC_TRIM_THRESHOLD_=65536
```

They apply after a restart. Measure RSS over ten idle minutes before and after. If the growth stays, it is a real leak.
