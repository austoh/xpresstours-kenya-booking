# Putting the site on the HostAfrica server

Everything here is written to be copied and pasted, one block at a time. You need a
terminal open on the server for about twenty minutes; after that the site keeps
itself running.

There are three moving parts, and it helps to know which is which:

| Piece | What it is | Who sets it up |
|---|---|---|
| The domain | `xpresstours.co.ke` — the address guests type | You, at HostPinnacle |
| The server | A small Linux machine that runs the site day and night | You buy it; this script configures it |
| The database | PostgreSQL, on the same machine, holding prices and bookings | This script creates it |

You do **not** need a separate database service. It runs on the same server, so it
adds nothing to the monthly bill.

---

## 1. What to order

At HostAfrica, order **Linux VPS**, and pick:

- **1 GB RAM** to start. That is comfortable for this site: it serves a few pages
  at a time, and the database sits alongside it. Move to 2 GB later only if the
  photo library grows a lot or traffic does.
- **Ubuntu 24.04 LTS** as the operating system. The setup script is written for
  Ubuntu and checks for it.
- **Nairobi** as the location, if it is offered — guests in Kenya get the shortest
  round trip.
- Pay monthly at first. You can switch to a year later once you are happy.

Prices move, and the checkout, not this page, is the number that counts. When we
costed this on 6 December 2026 the 1 GB plan was about KSh 960 a month including
VAT, and a `.co.ke` domain about KSh 290 for the first year.

After you pay, HostAfrica emails you:

- the **IP address** (four numbers, like `102.68.77.15`)
- the **root password**

Keep that email. You need both in step 3.

---

## 2. Point the domain at the server

At the place you bought the domain (HostPinnacle, in your case), open its **DNS**
settings and add two records:

| Type | Name | Value |
|---|---|---|
| A | `@` | the server's IP address |
| A | `www` | the server's IP address |

If there is already an `A` record with a parking page or an old address, edit it
instead of adding a second one. DNS changes usually take a few minutes and can
take a few hours; nothing else has to wait for them except the HTTPS certificate
in step 5.

---

## 3. Log in to the server

On your own computer, open **PowerShell** (Windows) or **Terminal** (Mac), and type
this with your server's IP address:

```
ssh root@102.68.77.15
```

The first time it asks *"Are you sure you want to continue connecting?"* — type
`yes`. Then paste the root password from the email. Two things surprise people:
the password does **not** appear on screen while you type or paste it, and in
PowerShell you paste with a **right-click**, not Ctrl+V. Press Enter.

You are in when the prompt changes to something like `root@vps:~#`.

---

## 4. Get the site onto the server

Two ways. The first is the one that keeps working afterwards, because it lets the
server pull future changes by itself.

**Option A — clone from GitHub (recommended).** On the server:

```
mkdir -p /srv
ssh-keygen -t ed25519 -C "xpresstours server" -N "" -f /root/.ssh/xpresstours_deploy
cat /root/.ssh/xpresstours_deploy.pub
```

That last command prints a long line starting `ssh-ed25519`. Copy it, then in
GitHub open the repository → **Settings** → **Deploy keys** → **Add deploy key**,
paste it, leave *"Allow write access"* unticked, and save. Back on the server:

```
GIT_SSH_COMMAND="ssh -i /root/.ssh/xpresstours_deploy -o IdentitiesOnly=yes" \
  git clone git@github.com:austoh/xpresstours-kenya-booking.git /srv/xpresstours
```

**Option B — copy the folder up.** From the computer that has the project:

```
rsync -av --exclude .venv --exclude var --exclude backups --exclude .env \
  ./kenya-booking/ root@102.68.77.15:/srv/xpresstours/
```

Either way you end up with the code in `/srv/xpresstours`.

---

## 5. Run the installer

On the server, in that folder:

```
cd /srv/xpresstours
DOMAIN=xpresstours.co.ke EMAIL=you@gmail.com ./deploy/hostafrica/setup.sh
```

Use your real domain and an email address you read — that address receives the
HTTPS certificate's expiry warnings. With no `EMAIL`, the site is set up on plain
`http` and HTTPS is skipped.

It takes two or three minutes and prints what it is doing. At the end it fetches a
free HTTPS certificate and says *"The site is running"*.

If the certificate step fails, it is almost always because the domain is not
pointing at the server yet. The site is still fine; once DNS has settled, run:

```
certbot --nginx -d xpresstours.co.ke --redirect -m you@gmail.com --agree-tos
```

**If you cloned with Option A**, let the server keep itself up to date. It will
pick up a push within two minutes, and go back to the previous version by itself if
the new code fails to answer. Make a second key that the site's own user can use:

```
ssh-keygen -t ed25519 -C "xpresstours updates" -N "" -f /root/.ssh/xpresstours_update
cat /root/.ssh/xpresstours_update.pub
```

Add it to GitHub the same way (read-only is enough), then:

```
mkdir -p /srv/xpresstours/.ssh
cp /root/.ssh/xpresstours_update /srv/xpresstours/.ssh/id_ed25519
printf 'Host github.com\n    IdentityFile /srv/xpresstours/.ssh/id_ed25519\n    IdentitiesOnly yes\n    StrictHostKeyChecking accept-new\n' > /srv/xpresstours/.ssh/config
chown -R xpresstours:xpresstours /srv/xpresstours/.ssh
chmod 600 /srv/xpresstours/.ssh/id_ed25519 /srv/xpresstours/.ssh/config
su -s /bin/bash xpresstours -c 'cd /srv/xpresstours && ./deploy/update.sh'
```

Skip this paragraph if you copied the folder up instead — updates are then done by
copying the folder again and running `./deploy/restart.sh`.

---

## 6. Bring your real prices and bookings across

A fresh install starts with the starter price lists. If you want the site you have
been looking at — your rates, suppliers, staff logins and existing bookings — move
its database across.

On the machine that holds the working copy:

```
cd kenya-booking
./deploy/backup.sh
ls -lh backups/
```

That writes something like `backups/calito-2026-12-07.dump`. Send it up:

```
scp backups/calito-2026-12-07.dump root@102.68.77.15:/srv/xpresstours/db/prod.dump
```

Then on the server load it:

```
cd /srv/xpresstours
./deploy/hostafrica/restore-dump.sh db/prod.dump
```

It asks for confirmation, because it replaces the database with the file's
contents. That dump holds customer names, phone numbers and emails — treat it like
a bank statement, and delete it from the server when it has done its job:

```
rm /srv/xpresstours/db/prod.dump
```

Only do this once. Running it later goes back to the prices as they were on the day
of the dump and throws away bookings taken since.

---

## 7. Check it

Open `https://xpresstours.co.ke` in a browser and book something with a date, to see
the itemised quote. Then, on the server:

```
systemctl status xpresstours
journalctl -u xpresstours -n 30 --no-pager
```

The first should say `active (running)`. The second shows any errors the site has
logged. A healthy startup says nothing about the database (the old laptop copies
printed *"Booking database unavailable"*, which on this setup means something is
wrong).

---

## 8. The handful of commands you will actually use

```
systemctl restart xpresstours      # after editing .env
systemctl status xpresstours       # is it running?
journalctl -u xpresstours -f       # watch it work (Ctrl+C to stop watching)
nano /srv/xpresstours/.env         # settings: M-Pesa, email, site address
/srv/xpresstours/deploy/backup.sh  # take a backup now
ls -lh /srv/xpresstours/backups/   # what backups exist
```

Settings to fill in when you have them — each is a line in `.env`, and each needs
`systemctl restart xpresstours` afterwards:

- `SMTP_USER` + `SMTP_PASSWORD` — the Gmail app password, so booking alerts and
  customer emails actually send. Until this is filled, the site works but sends
  nothing.
- `MPESA_CONSUMER_KEY`, `MPESA_CONSUMER_SECRET`, `MPESA_SHORTCODE`, `MPESA_PASSKEY`,
  and `MPESA_ENV=production` — real deposits. `MPESA_CALLBACK_URL` is already set to
  `https://your-domain/mpesa/callback`, which is the address Safaricom must reach.
- `PAYSTACK_SECRET_KEY` — card payments, if you want them.

---

## 9. What runs by itself

The installer registers these jobs (all in `deploy/calito.cron`, installed for the
`xpresstours` user):

| When | What |
|---|---|
| 02:15 daily | database backup into `backups/`, kept 14 days |
| every 15 min | chases unpaid deposits by email |
| every 10 min | retires expired quotes |
| 07:05 daily | price check against yesterday, emailed report |
| Monday 06:00 | hotel statements and what is owed to each hotel |
| 03:40 daily | reads each property's own page and records the room price it shows |
| 10:20 daily | pulls the Central Bank's USD→KES rate |
| every 2 min | pulls pushed code and restarts (Option A only) |

### Keeping a copy on your own computer

A backup sitting next to the database on the same machine survives a mistake but
not the machine itself. So your own computer pulls the dumps down into a folder,
where the server cannot reach them. No account to create, nothing extra to pay.

The script for that is already in the project, in `deploy/laptop/`. Copy the one
that matches your computer somewhere easy to find — `Documents` on Windows, your
home folder on a Mac:

| Your computer | The file |
|---|---|
| Windows | `fetch-backups.bat` |
| Mac | `fetch-backups.sh` |

If the project is not on that computer, download the file from GitHub instead:
open `github.com/austoh/xpresstours-kenya-booking` → `deploy` → `laptop` → the file
→ the **Download raw file** button.

Open it in a plain text editor (Notepad is fine) and set `SERVER` to your server's
IP address. It saves into `Documents\XpressTours backups` on Windows and
`~/XpressTours backups` on a Mac; change `LOCAL` if you want it elsewhere.

**Once only: let your computer in without a password.** In PowerShell (Windows) or
Terminal (Mac) on your own computer:

```
ssh-keygen -t ed25519 -C "laptop backups"
```

Press Enter three times (default location, no passphrase, no passphrase). If
Windows says `ssh-keygen` is not recognised, add **OpenSSH Client** from Settings →
Apps → Optional features, then try again. Then print the public half:

```
Windows:      type $env:USERPROFILE\.ssh\id_ed25519.pub
Mac:          cat ~/.ssh/id_ed25519.pub
```

Copy the long line it prints, and add it to the server as one line:

```
echo 'ssh-ed25519 AAAA... laptop backups' >> /root/.ssh/authorized_keys
```

If you already had a key on that computer, just paste the existing one instead of
making a new one.

**Then, whenever you want a copy:** double-click `fetch-backups.bat` on Windows, or
run `bash fetch-backups.sh` on a Mac. It takes a couple of seconds and prints the
files now sitting in the folder.

**To make it automatic,** have Windows do it once a day: open **Task Scheduler** →
**Create Basic Task** → *Daily* → *Start a program* → browse to
`fetch-backups.bat` and put `--quiet` in *Add arguments*. Tick *"Run task as soon
as possible after a scheduled start is missed"* on the task's settings, since a
switched-off laptop cannot fetch anything. On a Mac the equivalent is one line in
`crontab -e`:

```
0 9 * * * $HOME/fetch-backups.sh --quiet
```

The server keeps the last 14 days, so a computer that is switched on at least
once a fortnight stays up to date. To put a copy back, send it up and load it:

```
scp "XpressTours backups/calito-2026-12-07.dump" root@102.68.77.15:/srv/xpresstours/db/prod.dump
cd /srv/xpresstours && ./deploy/hostafrica/restore-dump.sh db/prod.dump
```

That folder holds customer names, phone numbers and emails — keep it to yourself,
and do not put it in a shared or cloud-synced folder by accident.

---

## 10. What this setup does not include

- **Email reputation.** Sending through Gmail's app password works and is free, but
  a proper booking system eventually wants its own sender (Resend, Postmark, about
  USD 0–20 a month). Not needed to go live.
- **Full disaster recovery.** Losing the server loses the site for as long as it
  takes to build another one; the copy on your own computer is what gets it back.
  The photos and code are on GitHub, so those come back too.
- **Uptime monitoring.** A free UptimeRobot check that emails you if the site stops
  answering is worth the five minutes.
- **A staging copy.** Changes go straight to the live site. The auto-update rolls
  back on its own if new code fails to answer, which covers the common accident.

And one honest note: the installer has been written and syntax-checked here, but it
has not been run against a real HostAfrica machine from this conversation — there
was no Ubuntu server to run it on. The first run is the moment to watch its output.
If a line stops it, the message says which step failed, and re-running is safe: it
skips what is already done.
