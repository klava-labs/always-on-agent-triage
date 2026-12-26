# The same error a hundred times

An agent works around an error and does not complain. Somebody outside has to count.

`triage.py --log` groups error lines after removing numbers and ids. Ten or more of one kind is a finding even when every task "succeeded".

## The deleted working folder

Commands fail with "No such file or directory" or exit code 126, "cannot execute". The same command works on the second try. We had 103 of these in two days.

The tool remembers the last working folder and goes back to it before every command. The agent had deleted that folder while tidying up. The message blames the command, the missing folder is the cause.

- Check: does the folder in the `cd ...` part of the error still exist?
- Quick fix: recreate the empty folder, or start the next command with a `cd` into one that exists
- Real fix: when the remembered folder is gone, the tool should fall back to the home folder

## Other usual suspects

- A provider answering 429 or 503 to an agent that retries at once, which keeps the limit active
- A scheduled job whose script was moved or deleted. Compare the job list with the files on disk
- A tool the agent calls again with exactly the same arguments
