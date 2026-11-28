# A CDN in front of the site (Cloudflare)

The site already compresses its pages and lets browsers keep its files for a
year, so repeat visits are cheap. A CDN fixes the *first* visit: instead of a
guest in London fetching everything from Nairobi, Cloudflare hands them a copy
from the edge nearest them. HTTPS, HTTP/3, Brotli, DDoS protection and unlimited
bandwidth are included on the free plan.

Cloudflare is the CDN here because it also supplies the tunnel: the site keeps
running where it runs today, with no open ports and no server IP to expose.

## What gets cached

| What | Served by | Cached at the edge? |
| --- | --- | --- |
| Pages (`/`, trip pages, `/book`, `/pay/…`, `/admin`, …) | Flask | No — every page is dynamic |
| `/static/…` CSS, logos, photos (URLs carry `?v=<stamp>`) | Flask, `Cache-Control: public, max-age=31536000, immutable` | Yes — this is the win |
| Uploads from the team (`/static/uploads/…`) | Flask | Yes, same headers |
| `POST /mpesa/callback`, `/payments/paystack` | Flask | Never (POST, and never cached anyway) |

Because the static URLs carry a version stamp, there is nothing to purge when a
photo or the stylesheet changes: the URL changes with it.

## The account side (only you can do these)

1. **A domain.** Cloudflare sits in front of a name you own, e.g.
   `xpresstours.com` or `bookings.xpresstours.com`.
2. **Add it to Cloudflare** (free plan): dash.cloudflare.com → *Add a site* →
   follow the two nameservers it gives you to your registrar (where you bought
   the domain). Wait until the dashboard says *Active* — usually minutes,
   occasionally a few hours.
3. **Create the tunnel**: *Zero Trust → Networks → Tunnels → Create a tunnel*,
   type *Cloudflared*, name it `xpresstours`. Open its **Public hostname** tab and
   add: subdomain `@` (or `bookings`), domain your domain, service
   `HTTP://localhost:3000`. Copy the **connector token** it shows.
4. **Paste the three values into `.env`** (never into chat or git):

   ```
   TUNNEL_PROVIDER=cloudflare-named
   CLOUDFLARE_TUNNEL_TOKEN=<the token from step 3>
   CDN_HOSTNAME=xpresstours.com
   ```

## Then one command

```
./deploy/tunnel.sh
```

It starts `cloudflared`, waits until the hostname answers through Cloudflare,
writes `SITE_URL` and `MPESA_CALLBACK_URL` in `.env` to the public address, and
restarts the site so it picks them up. Re-running it is safe.

`cloudflared` must be installed on the machine that runs the site; the script
prints the one-line install command if it is missing.

## Cache settings in the dashboard

The defaults are right for this site — leave *Cache level* on **Standard**, and
do **not** add a "Cache Everything" rule, which would freeze booking and payment
pages.

Optional belt-and-braces rule, if you want to be explicit: *Caching → Cache
Rules → Create rule*, then for paths matching
`/admin*` `/pay*` `/book*` `/mpesa*` `/payments*` `/tickets*` and `/team*`, set
**Bypass cache**. Cloudflare does not cache HTML by default, so this only guards
against a future change.

Two things worth setting while you are there:

- *SSL/TLS → Overview*: mode **Full** (the tunnel is already HTTPS-capable).
- *SSL/TLS → Edge Certificates*: turn on **Always Use HTTPS** and **HSTS**.

## Check it

```
./deploy/cdn-check.sh https://xpresstours.com
```

It confirms the site answers through Cloudflare, that pages are not cached at
the edge, and that CSS and photos come back with `cf-cache-status: HIT` and a
one-year cache lifetime. On the very first request a file may say `MISS` or
`EXPIRED`; the script requests each file twice, so the second answer must be
`HIT`.

## Things to know once the domain is live

- **Paystack webhook**: `https://<domain>/payments/paystack`, and
  `PAYSTACK_SECRET_KEY` must be set. `SITE_URL` is now the public address, so
  return links work.
- **M-Pesa callback**: the script points `MPESA_CALLBACK_URL` at
  `https://<domain>/mpesa/callback`. Safaricom needs that exact address.
- **Emails**: reminder links use `SITE_URL`, so they point at the public site.
- **Don't run ngrok at the same time.** One public address, one tunnel.
- **Visitor IPs** are read from `X-Forwarded-For` (one trusted hop), so the team
  sign-in log shows the real visitor rather than a Cloudflare address.
- **Keep port 3000 closed** to the internet; the tunnel is the only way in.
