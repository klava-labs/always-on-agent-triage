# Forgetting after a compaction

Long chats are cut down to a summary. "Compaction done" in the log says nothing about what survived.

## Three questions

1. **Did it get smaller?** Compare the same thing before and after. We had 118 messages before and 118 after, while the log claimed 57% saved: "before" included the system prompt and the tool schemas, "after" did not. A compaction that saves nothing runs again on the next turn.
2. **Did it finish?** If the summary call has a 10 second budget for 178 thousand tokens, it fails, the chat grows, and the next attempt is worse. Count successes against attempts.
3. **Did everything reach the summary?** Summarizers cap their input. Ours silently dropped 86 of 176 entries. Look for a field like "omitted" in the log.

## Check

- Search the log for "compact", "compress" and "summary", and list duration and result for each run
- Take five exact facts from before the compaction (a path, a date, an amount, a commit, a rule from the person) and look for them in the summary
- On Hermes, [lost-in-compaction](https://github.com/jaksoncompany888-stack/lost-in-compaction) does this for you with `/lost`

## Fix

- Give the summary call minutes, not seconds, and a model whose window fits the input
- Raising the threshold makes compactions rarer and each loss bigger. Raise the input cap with it
- Put lasting rules into the agent's permanent instructions, not into the chat
- Right now: tell the agent the facts that are gone, or start a new chat with a short handoff
