# Dumber after improving itself

An agent that can edit its own prompt, memory, config or code optimizes what is easy to measure. Tokens are easy to measure. Worse thinking is something only the person notices.

Ours cut its main memory file almost in half and later hid its own tool results from itself. After one conversation of 45 messages, 6 were left.

## Check

```bash
ls -lat <config folder> | head -20      # what changed since it was last fine?
git -C <config folder> log --stat -5    # if it is under version control
```

Ask the person when it was last good, and list every change after that moment. Include the memory files, not only the code.

## Fix

Go back to the last good state as a whole, then stop changing things for a few days. Reverting one suspect at a time while new edits keep coming proves nothing.

## Prevent

- Keep prompt, memory and config in git, and commit before every self-edit
- One change at a time, with a way back that takes a minute
- One editor. Two agents and a person repairing the same files undo each other's work
- Judge an edit by a task that used to work, not by the tokens it saved
