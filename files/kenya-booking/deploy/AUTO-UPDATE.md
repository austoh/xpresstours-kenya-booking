# Publishing without pulling by hand

A script on the live machine checks GitHub every two minutes. When there is
something new it pulls it, installs any new Python packages, and reloads the
server. When there is nothing new it does nothing and says nothing.

The first time still needs one pull by hand — that is how the script itself gets
onto the machine.

## Installing it (once)

In the project folder on the live machine:

```bash
git pull
chmod +x deploy/update.sh deploy/restart.sh
./deploy/install-cron.sh
```

`install-cron.sh` installs the whole Calito crontab from `deploy/calito.cron`, so
running it again also refreshes the other jobs. It prints the crontab at the end;
the new line is the last one, running `deploy/update.sh` every two minutes.

Nothing needs to be restarted or reloaded to start it — cron picks the line up
straight away. To check it is working, push a small change and wait two minutes,
then read `logs/update.log`.

## What it does on each run

1. Asks GitHub whether `main` has moved. If not, it stops there — no log line.
2. If it has, it pulls (a fast-forward only, so it can never invent a merge).
3. If `requirements.txt` changed, it installs the new packages into `.venv`.
4. Restarts gunicorn: the old server is asked to stop (a request already in
   flight finishes first), then a fresh one starts on the new code. The gap is
   about a second. A reload would be gentler, but it cannot be checked — old
   workers keep answering while new ones fail to boot, so a broken push would
   look healthy.
5. Waits up to 30 seconds for `http://127.0.0.1:3000/` to answer. If it does not,
   it goes back to the commit that was running before, starts that, and writes
   the failed commit into `logs/update.failed` so it is not tried again on every
   run until something new is pushed.

## What it deliberately leaves alone

- **Files edited on the server.** If anything tracked by git has been changed by
  hand, it refuses to pull, writes the changed files into the log, and waits. It
  will not silently overwrite somebody's fix.
- **`.env`.** It is not in git, so settings and secrets on the machine are never
  touched.
- **The database.** Nothing here runs a schema change or a migration. A code
  change that needs one still has to be applied by hand.
- **The tunnel.** `deploy/tunnel.sh` keeps running; reloading gunicorn does not
  disturb it.

## Reading it

```bash
tail -30 logs/update.log          # what was deployed, when
tail -30 logs/gunicorn.log        # why the server said no, if it did
```

A normal deploy reads like:

```
2026-12-05 14:02:11 deploying 3f9c1aa Show the route a guest picked, and price the rest in a day
2026-12-05 14:02:11 stopped the old server (pid 41233)
2026-12-05 14:02:11 started gunicorn on port 3000
2026-12-05 14:02:14 live on 3f9c1aa, answering on port 3000
```

## Pausing it

Comment out the `*/2` line in `deploy/calito.cron` and run
`./deploy/install-cron.sh` again, or remove that one line with `crontab -e`.
Pushing keeps working; the machine just stops collecting it.

## If something goes wrong

The site always ends the run on a commit that answers, so a bad push shows up as
a line saying it rolled back, not as a down site. When that happens, read
`logs/gunicorn.log` for the error, fix it, and push the fix — the next run picks
it up like any other, and the failed commit is forgotten once a deploy succeeds.

One thing worth knowing: after a rollback, that same broken commit is not tried
again (otherwise every two minutes would repeat the same failure). If you fix the
machine rather than the code — say the database comes back — and you want the
same commit tried again, delete `logs/update.failed`.
