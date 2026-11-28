# Public HTTPS address for the M-Pesa callback

Safaricom posts each STK result to `MPESA_CALLBACK_URL` from `.env`. That address
must be public HTTPS and must stay reachable; if it moves, payments sit at
"pending" because the result lands nowhere.

## Chosen setup: ngrok free dev domain (stable)

`./deploy/tunnel.sh` puts the site on the free ngrok dev domain and keeps
`MPESA_CALLBACK_URL` in `.env` matching it. The dev domain is assigned to the
ngrok account once and never changes, so the callback address survives restarts,
reboots and new tunnel processes. Re-running the script is safe — a healthy
tunnel is left alone.

```
./deploy/tunnel.sh
```

What it needs in `.env` (see `.env.example`):

| Key | Where it comes from |
| --- | --- |
| `NGROK_AUTHTOKEN` | dashboard.ngrok.com → Getting started → Your Authtoken |
| `NGROK_DOMAIN` | dashboard.ngrok.com → Gateway → Domains (e.g. `calm-otter-42.ngrok-free.dev`) |
| `TUNNEL_PROVIDER=ngrok` | optional; the script picks ngrok once the authtoken is set |

Free-plan facts worth knowing: the dev domain is the only domain on the free
plan (custom names need a paid plan), 1 agent at a time is the practical norm,
and the "you are about to visit" warning page applies only to browser HTML
traffic — webhook POSTs from Safaricom go straight through.

### Production: your own domain behind Cloudflare (also the CDN)

`TUNNEL_PROVIDER=cloudflare-named` runs a named Cloudflare tunnel on your own
hostname, and because the traffic goes through Cloudflare's edge, overseas
visitors are served from a location near them instead of from Nairobi. It needs
`CLOUDFLARE_TUNNEL_TOKEN` and `CDN_HOSTNAME` in `.env`, and the account side is
written out step by step in **deploy/cdn.md** — after that, `./deploy/tunnel.sh`
starts the tunnel and points `SITE_URL` and `MPESA_CALLBACK_URL` at the domain.

### Fallback: Cloudflare quick tunnel (address changes every start)

With no authtoken the script falls back to a quick Cloudflare tunnel, which gets
a **new random address every time it starts**
(`https://<random>.trycloudflare.com`). The script keeps `.env` honest, but the
address itself still changes. Nothing to whitelist on the Daraja side (the URL is
sent with every push), so this is workable for testing — not for taking money.

## Options for an address that never changes

| Option | Address | Cost | Needs | Good for |
| --- | --- | --- | --- | --- |
| **Own domain + HTTPS on the server** (recommended for production) | `https://xpresstours.com/mpesa/callback` | domain + hosting you already pay for | DNS A record, nginx (or similar) reverse proxy, Let's Encrypt cert | Going live properly |
| **Cloudflare named tunnel** | `https://mpesa.xpresstours.com` | Free (paid domain required) | Domain added to Cloudflare, `cloudflared tunnel login`, a named tunnel + DNS route | Server behind NAT / no open ports |
| **ngrok free dev domain** | `https://<assigned>.ngrok-free.dev` | Free | ngrok account + authtoken | Quick stable testing URL, no domain needed |
| **Tailscale Funnel** | `https://<machine>.<tailnet>.ts.net` | Free (all plans) | Tailscale installed and logged in on the server, MagicDNS + HTTPS enabled, `--bg` to survive restarts | Stable URL with no domain, still beta, bandwidth-capped |
| Cloudflare quick tunnel (current) | random `*.trycloudflare.com` | Free | nothing | Short tests only |

### Notes that matter for M-Pesa

- **Use the production hostname, not a tunnel, once real money moves.** Safaricom
  only needs the URL to be public HTTPS and to answer `200` quickly, but a
  tunnel that dies silently loses payment confirmations.
- **Callback is a POST with a JSON body.** The app answers `{"ResultCode":0,…}`
  and never redirects, so proxy rules only need to forward the path unchanged and
  not add auth in front of it.
- **ngrok's free tier shows a browser warning page** on HTML traffic; it does not
  apply to server-to-server POSTs, but it is another reason to prefer a named
  Cloudflare tunnel or your own domain for anything customer-facing.
- **Keep `MPESA_ENV=sandbox` until the shortcode and passkey are the production
  ones.** The base URL follows `MPESA_ENV`.

## If the address changes

Update `MPESA_CALLBACK_URL` in `.env` and restart the site (the value is read at
startup). With the quick tunnel, `./deploy/tunnel.sh` does both for you.
