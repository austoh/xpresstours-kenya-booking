# Getting the site listed on Google

What is already done in the code, what still has to happen, and who does which part.
Written for the moment the site moves from the tunnel address to a real domain.

---

## 1. What the code does now (no action needed)

| Thing | Where | What it does |
|---|---|---|
| `/robots.txt` | `app.py` | Lets crawlers read the guest pages, blocks `/admin`, `/booking/`, `/pay/`, `/payments/`, `/mpesa/`, and points at the sitemap |
| `/sitemap.xml` | `app.py` | Lists every guest page plus all 14 trips, built from `data.py` so a new trip appears by itself |
| `X-Robots-Tag: noindex` | `app.py` | Sent on the private pages, so a linked admin or payment page still cannot be indexed |
| `<link rel="canonical">` | `templates/base.html` | Every page names its one true address, so `?short=1` style links do not split the ranking |
| `<meta name="description">` | `templates/base.html`, `templates/package.html` | Per-trip text for Google's snippet, with the from-price where there is one |
| Open Graph tags | `templates/base.html` | A proper preview card when the link is shared on WhatsApp or Facebook |
| `google-site-verification` | `templates/base.html` | Printed from `GOOGLE_SITE_VERIFICATION` once that is set in `.env` |
| gunicorn | `requirements.txt` | A production server in place of `python app.py`, which is a development server |
| cron | `deploy/calito.cron` | The daily price check now runs as a scheduled job, because gunicorn does not start the in-process loops |

All of it takes the public address from `SITE_URL`, so changing the domain is one line in `.env`.

---

## 2. What you have to do (I cannot do these for you)

**a. A domain and a host.** The site currently answers on a random `*.trycloudflare.com`
address that changes on every restart. Google will not index that, and it would be the
wrong thing to index anyway.

- Domain: buy or point `xpresstours.co.ke` (or whichever you own) at the host. A Kenyan
  `.co.ke` is the strongest signal for local searches.
- Host: this is a Flask app with a PostgreSQL database, so it needs a machine that runs
  Python and keeps a database — a small VPS, or a managed platform such as Render,
  Railway or Fly. It cannot go on a static/edge host, because there is no Python there.

**b. Two secrets in `.env` on the server.**

```
SITE_URL=https://www.yourdomain.co.ke     # no trailing slash; every canonical and sitemap link comes from this
SECRET_KEY=<a long random string>          # the app refuses to run on teamwork logins without one
```

**c. The Google account.** Search Console is tied to the Google account that owns the
property, and verification is done as that account. Give me access, or do step 3 yourself —
it takes about five minutes.

---

## 3. Submitting to Google Search Console

1. Go to <https://search.google.com/search-console> and choose **Add property → Domain**.
2. It hands you a DNS **TXT record**. Add it at your domain registrar. (If you would rather
   use the easier "URL prefix" property, it gives an HTML tag instead — paste the `content`
   value into `GOOGLE_SITE_VERIFICATION` in `.env` and restart; the tag is already wired up.)
3. Press **Verify**.
4. In **Sitemaps**, submit `https://www.yourdomain.co.ke/sitemap.xml` — it will list all 23
   pages on its own.
5. In **URL Inspection**, paste the home page and press **Request indexing**. Do the same for
   the six trips you most want found.
6. Watch **Pages** over the first fortnight. A page reported as "Crawled – currently not
   indexed" usually means thin content, not a technical fault.

Expect the first impressions in 3–7 days and real ranking movement in 2–6 weeks. A brand new
domain is trusted slowly; that is normal and no amount of resubmitting changes it.

---

## 4. Turning the tunnel into a real deployment

On the server, in the project folder:

```bash
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt
./db/start-local.sh                # a local Postgres; or point DATABASE_URL at your managed one
psql "$DATABASE_URL" -f db/schema.sql   # only for a brand new, empty database
```

Serve it with gunicorn behind the existing tunnel or a reverse proxy:

```bash
./.venv/bin/gunicorn -w 2 --threads 4 -b 127.0.0.1:3000 --timeout 60 app:app
```

Two workers with four threads each is plenty for this traffic and keeps memory small. Keep
`--timeout` generous: the receipt and the price check both do slow work.

Then `./deploy/tunnel.sh` (or your proxy) puts HTTPS in front of it, and the app reads the
real visitor address from `X-Forwarded-Proto` because `ProxyFix` is already installed.

**Install the cron jobs** with `./deploy/install-cron.sh`. Under gunicorn nothing runs on a
timer inside the app, so without cron the unpaid-deposit reminders, the quote expiry sweep,
the exchange-rate pull, the nightly backup and the daily price check all stop.

---

## 5. Checks that need doing on the day of the switch

- `https://yourdomain/robots.txt` shows the sitemap line with the **real** domain.
- `https://yourdomain/sitemap.xml` opens without an error and every `<loc>` starts `https://`.
- The padlock is green, and `http://` redirects to `https://`.
- A test booking can be paid for (M-Pesa callback address must match the new domain —
  `MPESA_CALLBACK_URL` in `.env`).
- `/admin` still asks for the team password, and a signed-out `/admin/prices` redirects.

---

## 6. Still missing before the site is properly finished

Not blockers for listing, but they are what a visitor judges:

- **Real supplier costs** for the six flat-price trips, so the quote shows rooms, activities,
  vehicle and guide instead of one whole-trip figure. Until then the cards say "from" and the
  quote is honest about being a single line.
- **Mombasa** does publish a from-price (KES 21,900 per person sharing, USD 370), but it is a
  flat rate like the six above, so it is waiting on the same supplier breakdown.
- **Sarova Whitesands** rates are unconfirmed.
