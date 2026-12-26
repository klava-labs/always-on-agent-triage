# Restarts that did not happen

## Prove it

Compare the process start time with the time of the request. `triage.py` prints it, or:

```bash
systemctl --user show <unit> -p MainPID -p ExecMainStartTimestamp -p NRestarts
```

Same PID and an older start time: nothing restarted, whatever the agent wrote.

## "Restarted", but it did not

Many gateways wait for running turns to finish and cancel the restart when the wait runs out. An agent that orders a restart from inside a long turn blocks its own restart, and nobody tells it. Our wait was 120 seconds while a heavy turn usually took almost five minutes.

- Read the log around the request for words like "drain", "did not drain", "timeout"
- Order the restart from outside the turn: a separate transient unit or a person
- Let the outside job report back the new PID and start time

The agent is not necessarily lying. Check whether it could have known.

## Never came back

`Restart=on-failure` does not bring a service back after a clean stop. An agent that sends itself SIGTERM can count as cleanly stopped. Use `Restart=always` for an always-on agent.

Look for the cause in the agent's memory too. Ours had saved the advice "stop the process, it will come back by itself" from an earlier incident and followed it.

## Down in the monitor, up in reality

`systemctl --user` needs the user's session bus. Cron and some SSH sessions do not have it, so a healthy unit can look inactive:

```bash
XDG_RUNTIME_DIR=/run/user/$(id -u) systemctl --user is-active <unit>
```

When a monitor cannot ask, it should report "unknown", not "down".
