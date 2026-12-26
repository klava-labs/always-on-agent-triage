# always-on-agent-triage

An [Agent Skill](https://agentskills.io) for the failures that don't look like failures.

Your self-hosted agent is running. The logs look calm. But it has stopped answering, it "restarted" without restarting, it forgot what you agreed on an hour ago, or it has failed the same command a hundred times and never mentioned it.

The skill gives your coding agent a read-only check and, for each symptom, the likely cause, the proof and the fix.

```
$ python3 triage.py --unit my-agent --user --db state.db --log agent.log
OK       unit: active/running, restarted by systemd 1 times
OK       process: pid 4711 started 2026-05-28 06:12:09 UTC
PROBLEM  memory limit: 2867 MB used, soft limit 2867 MB, stalled on memory 96% of the last 10 s  -> references/frozen.md
PROBLEM  database state.db: the file header is not SQLite. A running agent may still work; it will not open after a restart, so do not restart yet  -> references/database.md
PROBLEM  log agent.log: 103 times: ERROR cd: /tmp/work: No such file or directory (exit N)  -> references/repeats.md
```

(Three separate incidents, shown together.)

## Install

Any agent that supports skills (Claude Code, Codex, Cursor and others):

```bash
npx skills add jaksoncompany888-stack/always-on-agent-triage
```

Hermes Agent:

```bash
hermes skills install jaksoncompany888-stack/always-on-agent-triage/skills/always-on-agent-triage
```

Or skip the skill and run [`triage.py`](skills/always-on-agent-triage/scripts/triage.py) on its own. It is one file with no dependencies.

## What it covers

- Alive but silent: frozen under a systemd `MemoryHigh` limit
- RAM that grows while the agent is idle
- Restarts that were cancelled, and agents that never came back from one
- A SQLite session database that will not survive the next restart
- Memory lost in context compaction
- One error repeated for days
- Guards that delete good answers
- Agents that got worse after improving themselves

## Where it comes from

One personal agent, eight months, a lot of repairs. The stories are in [ai-agent-postmortems](https://github.com/jaksoncompany888-stack/ai-agent-postmortems). The numbers in the skill are from that one agent, so treat them as examples, not as thresholds.

If you run Hermes and want its own health checks as well, see [hermes-guide](https://github.com/iap/hermes-guide). It goes deeper into Hermes itself.

## Limits

- The script needs Linux and Python 3.9 or newer. The memory check needs cgroup v2, the unit check needs systemd
- It reads one moment. A freeze that comes and goes needs several runs
- Secrets in log lines are masked by pattern. Look at the output before you paste it somewhere public
- It changes nothing. Fixes are for you, or for your agent with your permission

## Contributing

A failure that fooled you is welcome as an issue: what you saw, what it was, how you proved it. Cases without proof stay out.

## Tests

```bash
python3 -m unittest discover -s tests
```

MIT. Built by Yakov Koshelev with two AI agents, Klava and Claude.
