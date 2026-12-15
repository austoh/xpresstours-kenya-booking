# Run the site on your own computer

This is the local copy of the XpressTours site: the public pages and the staff
desk. It runs with a database that comes inside the project, so you do not need
to install Postgres yourself.

You need: a Linux or Mac computer, or Windows with WSL. Use Python 3.12.

## 1. Put the project folder on the computer

Copy the whole `kenya-booking` folder. Keep the `var` folder — it holds the
database with your hotels, bookings and photos.

## 2. Open a terminal in the folder

    cd kenya-booking

## 3. Make the Python environment

    python3.12 -m venv .venv
    .venv/bin/pip install -r requirements.txt pgserver

`pgserver` brings the database that the start script uses. It is not in
`requirements.txt`, so name it here.

## 4. Make the settings file

Copy `.env` from the office machine into this folder. Do not email it or put it
in Git — it holds passwords.

The site needs at least these lines:

    DATABASE_URL=postgresql://postgres@127.0.0.1:5432/xpresstours
    ADMIN_KEY=<the staff desk key>
    SECRET_KEY=<any long random text>
    SITE_URL=http://127.0.0.1:3000

The SMTP lines are only needed if you want the site to send email.

## 5. Start the database and the site

    ./deploy/start_local.sh

The script starts the database first, then the site. It prints one line for
each. The site listens on port 3000.

## 6. Open the site

    http://127.0.0.1:3000

The staff desk is at:

    http://127.0.0.1:3000/admin?key=<ADMIN_KEY from .env>

## After a restore

If the machine or the project folder was restored, run `./deploy/start_local.sh`
again. It checks for the three pieces and puts back what is missing:

- **`.venv`** — made again with `requirements.txt` and `pgserver`.
- **The database** — kept in `var/pgdata`. If that folder is missing, copy the
  whole `var` folder back from your backup first. The script refuses to start an
  empty database in its place.
- **The site** — started on port 3000 after the database answers.

To put a database backup back over the current one, use the same script as the
server:

    ./deploy/hostafrica/restore-dump.sh path/to/backup.dump

It asks first, because it replaces all prices and bookings with the file's
contents. On a computer with no system Postgres, run it with the bundled
programs on the path:

    export PATH="$PWD/$(ls -d .venv/lib/python*/site-packages/pgserver/pginstall/bin | head -1):$PATH"
    ./deploy/hostafrica/restore-dump.sh path/to/backup.dump

The server does not use this local setup. Its own steps are in
`deploy/hostafrica/setup.sh` and `deploy/hostafrica/HOSTAFRICA.md`.

## Day to day

- Stop the site: `kill $(cat server.pid)`
- Start it again after a code change: `./deploy/restart.sh`
- See the site's output: `tail -f logs/gunicorn.log`
- See the database's output: `tail -f var/pg.log`
- Change the port: `PORT=3001 ./deploy/restart.sh`

## If something goes wrong

- **"database did not start"** — read `var/pg.log`. A second copy of the site may
  already hold port 5432. Stop it and try again.
- **"port 3000 is in use"** — something else is on that port. Stop it, or run on
  another port with `PORT=3001 ./deploy/restart.sh`.
- **The pages load but show no hotels** — the database is up but empty, or
  `DATABASE_URL` points at the wrong place. Check the line in `.env`.
- **Windows without WSL** — the start scripts are bash. Run the two commands by
  hand: start `pg_ctl` from `.venv/Lib/site-packages/pgserver/pginstall/bin`,
  then run `.venv\Scripts\gunicorn -b 127.0.0.1:3000 app:app`.

## Test it behind nginx (optional)

On the live server nginx sits in front of the site. You can copy that here.
Move the site to port 3001, on the loopback address only, then start nginx on
port 3000 in front of it:

    PORT=3001 BIND=127.0.0.1 ./deploy/restart.sh
    ./deploy/nginx-local.sh start

Open `http://127.0.0.1:3000` as before; nginx now answers. Stop nginx with
`./deploy/nginx-local.sh stop`, then put the site back with
`./deploy/restart.sh`.
The first start needs a local build of nginx, which the script makes in
`var/nginx`; the script tells you if it cannot.

The file that matters on the live server is `deploy/nginx/xpresstours.conf`.
The installer copies it and puts your domain in it.

## Put the site on the internet

`deploy/hostafrica/HOSTAFRICA.md` has the steps for the live server. Do not use
this local setup for the live site.
