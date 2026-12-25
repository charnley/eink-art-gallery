---
name: canvas-coordinator-api
description: Query and manage the e-ink art gallery CanvasServer REST API (frames, frame groups, prompts, images, schedules, system) at homeassistant.local:8090 using curl and jq, and write text to a push frame's own API on port 8080. Use when the user asks about e-ink frames, which push frames are available, groups, generated prompts/images, schedules, refreshing displays, disk usage, or sending text or a shopping list (column view) to a frame.
---

# E-ink gallery API (CanvasServer)

Live production FastAPI server at `http://homeassistant.local:8090`.
Use plain `curl` + `jq`. Set `B=http://homeassistant.local:8090` first. Add `-w '\nHTTP %{http_code}\n'` or `-f` to see errors.
Push frames are separate servers at `http://{endpoint}` (port 8080). See Push frames.

## Safety rules (live data)

- Never DELETE or import without explicit user approval naming the specific item. Show the item first (GET) and confirm.
- Side-effect calls need user confirmation: `POST /groups/{id}/refresh` (pushes images to physical frames), `POST /groups/{id}/prompts`, `POST /groups/{id}/prompts/rotate`, `POST /system/reload-crons`, `POST /system/import/groups` (replaces groups), any POST/PATCH.
- Read-only GETs are always safe, including `GET http://{endpoint}/status` on a push frame.
- Display writes (`POST http://{endpoint}/display/text`, `/display/image`, `/display/clear`) change a physical panel. Send only after the user names that frame and the content. If they did not name a frame, list push frames and ask.
- Before PATCH, GET the object and show the diff.

## Discover the API (source of truth)

```bash
curl -s $B/openapi.json | jq -r '.paths|to_entries[]|.key as $p|.value|to_entries[]|"\(.key|ascii_upcase) \($p)  \(.value.summary)"'
curl -s $B/openapi.json | jq '.components.schemas.Frame'      # inspect a schema
```
Docs UI: `/docs`.

## Endpoints

| Method Path | Purpose |
|---|---|
| GET `/system/get-time`, `/system/get-disk-usage` | unix time; `{"usage":"810.7 MB"}` |
| GET `/system/export/groups` | groups with nested frames (backup) |
| POST `/system/import/groups` | **replaces** groups from array (destructive) |
| POST `/system/reload-crons` | resync cron jobs; returns job count |
| GET `/groups/?limit=` | `{groups,count}` |
| POST `/groups/` | body `{name, schedule_frame?, schedule_prompt?, default?}` (cron strings) |
| GET/PATCH/DELETE `/groups/{id}` | PATCH body: any of name, schedule_frame, schedule_prompt, default |
| GET `/groups/{id}/schedule?count=10` | upcoming run times (unix ints) |
| GET/POST `/groups/{id}/frames` | list; POST body `{"id":"<frame uuid>"}` assigns |
| DELETE `/groups/{id}/frames/{frame_id}` | unassign frame |
| POST `/groups/{id}/refresh` | push to frames; returns `[{id,status_code}]` when done. **Do not retry while in progress.** |
| POST `/groups/{id}/prompts` / `/prompts/rotate` | select / rotate prompts for group |
| GET `/frames/?filter=pull\|push` | `{frames,count}`; push frames are reached via `endpoint` |
| POST `/frames/` | body `{type?, model, mac or endpoint, group_id}` |
| GET/PATCH/DELETE `/frames/{id}` | PATCH: type, model, mac, endpoint, group_id |
| GET `/frames/by-mac/{mac}/get-sleep-duration` | int seconds |
| GET `/frames/by-mac/{mac}/display.png` | current image (PNG) |
| GET `/prompts/?limit=&filter=missing` | `{prompts,count}`; `missing` = no images |
| POST `/prompts/` | body `{id?, prompt, image_model, display_model}` |
| GET/DELETE `/prompts/{id}` | id is a sha256 hex string, not uuid |
| GET `/prompts/{id}/images` | images of a prompt |
| GET/POST `/images/` | list `{images,count}`; POST multipart `files=@x.png` with `?prompt=<prompt id>` |
| GET/DELETE `/images/{id}` | image record has `prompt` (the prompt sha256 id), not `prompt_id` |
| GET `/images/{id}/display.png?use_dithering=true` | PNG render |
| GET `/displays/status.png`, `/displays/404.png` | placeholder PNGs |

Enums: frame `type`: `pull|push`. `display_model`/`model`: `WaveShare7BlackWhite800x480`, `WaveShare13BlackWhite960x680`, `WaveShare13BlackGreyWhite960x680`, `WaveShare13BlackRedWhite960x680`, `WaveShare13FullColor1600x1200`. Known `image_model`: `SD3` (check existing prompts).

## Push frames (device API)

`endpoint` on a push frame is `host:port`. Base URL is `http://` plus that value. Example: `192.168.1.111:8080` → `http://192.168.1.111:8080`. Pull frames have `mac` and a null `endpoint`; push frames have a null `mac`.

**Physical update latency:** E-ink panels take real time to refresh. Black/white ~5–10s, red ~15–20s, **full-color ~20–40s**. Any call that physically updates the panel blocks until the refresh finishes — this includes `POST /groups/{id}/refresh` on the coordinator, **and** direct `POST /display/text`, `POST /display/image`, and `POST /display/clear` on a push frame. Do **not** retry, cancel, or send another command during this window — it can interrupt the display and leave the panel in a bad state. **Always use a long curl timeout** (e.g. `--max-time 120`) so the HTTP connection outlives the panel update.

List registered frames, then check one is up. `display_type` is a `model` enum. Device docs: `GET /openapi.json` on the frame.

```bash
G=$(get /groups/); F=$(get '/frames/?filter=push')
jq -r --argjson g "$G" '.frames[]|.group_id as $i|[.endpoint,.model,($g.groups[]|select(.id==$i)|.name)//"-"]|@tsv' <<<"$F"
curl -sS http://192.168.1.111:8080/status
# {"status":"ready","display_type":"WaveShare13FullColor1600x1200"}
```

| Method Path | Purpose |
|---|---|
| GET `/status` | `{"status":"ready","display_type":"<model>"}` |
| POST `/display/text` | JSON text onto the panel (shopping lists use this) |
| POST `/display/image` | multipart field `file`; PNG must be the panel's exact pixels or 400 |
| POST `/display/clear` | blank the panel |

### Text (`POST /display/text`)

| Field | Default | Meaning |
|---|---|---|
| `text` | `"Hello"` | Newlines are the lines. A blank line is a gap. A long line wraps. |
| `use_columns` | `false` | `false`: centered poster. `true`: left-aligned column view. No column-count field; `true` picks 1–3 columns and fills the first column first. |
| `include_date` | `true` | Date badge. Send `false` to omit it. |

**Text sizing:** The frame auto-sizes text to fit the panel. Shorter lines = larger font. Splitting a long phrase across multiple lines produces bigger, prettier characters. For example `"Milk\nEggs\nBread"` is large, while `"Milk Eggs Bread"` is small.

**Timestamps:** Use `include_date: false` when the text looks like a sign (hotel name, business hours, a welcome message). Timestamps make sense for transient, time-relevant notes (shopping lists, to-dos, reminders) but look wrong on signage.

A list is one item per line with `use_columns: true`. If the user pastes markdown, send plain lines: strip task markers (`- [ ]`, `- [x]`), bullets (`-`, `*`, `+`), and numbers (`1.`). Keep their wording. A blank line between markdown items is spacing, not a gap; keep a blank line only when they want one shown. Confirm the endpoint (see Safety), then:

```bash
curl -sS -X POST http://192.168.1.111:8080/display/text \
  -H 'Content-Type: application/json' \
  -d '{"text":"Milk\nEggs\nBread\nButter","use_columns":true}'
```

HTTP 200. Empty `text` is ignored and the panel is left as it was.

## Recipes

```bash
B=http://homeassistant.local:8090
get(){ curl -sS "$B$1"; }
post(){ curl -sS -X POST "$B$1" -H 'Content-Type: application/json' ${2:+-d "$2"}; }
get /frames/ | jq -r '.frames[]|[.type,.mac,.endpoint,.model,.group_id]|@tsv' | column -t
get /groups/ | jq -r '.groups[]|[.id,.name,.schedule_frame,.schedule_prompt,.default]|@tsv'
# frames per group name
G=$(get /groups/); F=$(get /frames/)
jq -r --argjson g "$G" '.frames[]|.group_id as $i|[($g.groups[]|select(.id==$i)|.name)//"-",.mac]|@tsv' <<<"$F" | sort
get '/prompts/?limit=1000&filter=missing' | jq '.count'
get '/prompts/?limit=1000' | jq -r '.prompts|group_by(.display_model)[]|"\(.[0].display_model) \(length)"'
get /groups/$GID/schedule | jq '.schedule_frame[:3]|map(todate)'
post /prompts/ '{"prompt":"...","image_model":"SD3","display_model":"WaveShare13BlackWhite960x680"}'
curl -sS -X POST "$B/images/?prompt=$PID" -F files=@pic.png
curl -sS $B/images/$IID/display.png -o out.png   # binary PNG: write to file
# check which prompts have images (images[].prompt is the prompt sha256 id)
B=http://homeassistant.local:8090
G=$(curl -sS "$B/prompts/?limit=1000" | jq '[.prompts[] | {id:.id, display_model:.display_model}]')
curl -sS "$B/images/?limit=1000" | jq --argjson g "$G" '.images[] | .prompt as $pid | ($g[] | select(.id==$pid).display_model) as $m | $m' -r | sort | uniq -c | sort -rn
```

## Notes

- Validation errors return 422 with `.detail[].loc/.msg`; show via `jq '.detail'`.
- Binary PNG endpoints: use `curl -o file`; don't pipe to `jq`.
- Default `limit` is 100; pass a larger `limit` when counting.
- Frame IDs/group IDs are UUIDs; prompt IDs are sha256 hex.
