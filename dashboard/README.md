# Letter Know dashboard

A small web page that shows what each mailbox has sent to Notehub: whether mail
is waiting, deliveries and collections, temperature, humidity, distance, and the
device's settings. It refreshes every minute.

## Run it

Needs Node.js 20.12 or later. There is nothing to install.

1. In Notehub, open the user menu, choose **API Access**, and create a token.
   Viewer access is enough, because the dashboard only reads.
2. Copy `.env.example` to `.env` and set `NOTEHUB_TOKEN`. Git ignores `.env`.
3. From this folder, run `npm start` and open <http://127.0.0.1:8090/>.

`PORT` and `NOTEHUB_PROJECT_UID` can also be set in `.env`.

## How it works

`server.js` serves `public/` and one endpoint,
`/api/dashboard?hours=1|24|168|720&device=dev:...`. That endpoint calls the
[Notehub API](https://dev.blues.io/api-reference/notehub-api/), so the token
stays on the server:

| Notehub request | Used for |
| --- | --- |
| `GET /projects/{uid}/devices` | Mailbox picker, last contact |
| `GET /projects/{uid}/events` | `mail.qo` and `conditions.qo` |
| `GET /projects/{uid}/devices/{uid}/environment_variables` | Settings and alert thresholds |

The fields in each Notefile are described in the
[firmware README](../firmware/README.md#notehub-data).

## Good to know

- **No sign-in.** The server listens on this computer only. Add authentication
  before hosting it anywhere else.
- **"About" times.** A Note saved before the Notecard has the time, just after
  power-up, has no `when`. The dashboard uses the time Notehub received it.
- **Empty after a restart.** Unless `empty_mm` is set, the device takes its first
  reading after power-up as the empty box. If it restarts with mail inside, it
  reports empty, and so does the dashboard.
- **Defaults are copied.** `SETTING_DEFAULTS` in `server.js` repeats the
  firmware's defaults. Update both together.
