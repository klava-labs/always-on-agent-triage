# The session database will not open

## Do not restart yet

A running agent opened the file earlier and may keep working on a damaged one. The next start will fail with "file is not a database". Copy first.

```bash
head -c 16 <db> | xxd          # must read: SQLite format 3.
ls -la <db> <db>-wal <db>-shm  # keep all three together
df -h <folder>                 # a full disk is a common cause and also blocks the repair
```

Copy the database with its `-wal` and `-shm` files while nothing writes to them, and work on the copy only.

## Only the header is damaged

We once found 24 bytes of a TLS record at the start of the file. The rest was intact. The first 100 bytes are the SQLite header, so a backup of the same database can supply the lost part.

1. Compare the header with one from a backup and find exactly which bytes are damaged
2. Replace only those. Later fields, such as the free list and the schema cookie at offsets 32 to 43, belong to the current file, and old values there cause new damage
3. If the damage reaches offset 28, the page count there (4 bytes, big-endian) is file size / page size
4. Do this on the copy, then run `PRAGMA integrity_check` and compare row counts with what you expect
5. Only then ask the person to stop the agent, swap the file and start it again

SQLite's own `.recover` is the way to go when more than the header is gone. It needs free space for a second copy.

## Afterwards

Check the header in your backup job. A backup that copies a damaged file every night replaces the good ones.

We never proved what wrote those bytes. A reused file descriptor is a guess, so do not present it as the cause.
