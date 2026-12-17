---
name: canvas-coordinator-api
description: Query and manage the e-ink art gallery CanvasServer REST API (frames, frame groups, prompts, images, schedules, system) at homeassistant.local:8090 using curl and jq. Use when the user asks about e-ink frames, groups, generated prompts/images, schedules, refreshing displays, or disk usage of the gallery server.
---

# E-ink gallery API (CanvasServer)

Live production FastAPI server at `http://homeassistant.local:8090`.
Use plain `curl` + `jq`. Set `B=http://homeassistant.local:8090` first. Add `-w '\nHTTP %{http_code}\n'` or `-f` to see errors.

## Safety rules (live data)
- Never DELETE or import without explicit user approval naming the specific item. Show the item first (GET) and confirm.
- Side-effect calls need user confirmation: `POST /groups/{id}/refresh` (pushes images to physical frames), `POST /groups/{id}/prompts`, `POST /groups/{id}/prompts/rotate`, `POST /system/reload-crons`, `POST /system/import/groups` (replaces groups), any POST/PATCH.
- Read-only GETs are always safe.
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
| POST `/groups/{id}/refresh` | push to frames; returns `[{id,status_code}]` |
| POST `/groups/{id}/prompts` / `/prompts/rotate` | select / rotate prompts for group |
| GET `/frames/?filter=pull\|push` | `{frames,count}` |
| POST `/frames/` | body `{type?, model, mac or endpoint, group_id}` |
| GET/PATCH/DELETE `/frames/{id}` | PATCH: type, model, mac, endpoint, group_id |
| GET `/frames/by-mac/{mac}/get-sleep-duration` | int seconds |
| GET `/frames/by-mac/{mac}/display.png` | current image (PNG) |
| GET `/prompts/?limit=&filter=missing` | `{prompts,count}`; `missing` = no images |
| POST `/prompts/` | body `{id?, prompt, image_model, display_model}` |
| GET/DELETE `/prompts/{id}` | id is a sha256 hex string, not uuid |
| GET `/prompts/{id}/images` | images of a prompt |
| GET/POST `/images/` | list `{images,count}`; POST multipart `files=@x.png` with `?prompt=<prompt id>` |
| GET/DELETE `/images/{id}` | |
| GET `/images/{id}/display.png?use_dithering=true` | PNG render |
| GET `/displays/status.png`, `/displays/404.png` | placeholder PNGs |

Enums: frame `type`: `pull|push`. `display_model`/`model`: `WaveShare7BlackWhite800x480`, `WaveShare13BlackWhite960x680`, `WaveShare13BlackGreyWhite960x680`, `WaveShare13BlackRedWhite960x680`, `WaveShare13FullColor1600x1200`. Known `image_model`: `SD3` (check existing prompts).

## Recipes
```bash
B=http://homeassistant.local:8090
get(){ curl -sS "$B$1"; }
post(){ curl -sS -X POST "$B$1" -H 'Content-Type: application/json' ${2:+-d "$2"}; }
get /frames/ | jq -r '.frames[]|[.mac,.model,.type,.group_id]|@tsv' | column -t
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
```

## Notes
- Validation errors return 422 with `.detail[].loc/.msg`; show via `jq '.detail'`.
- Binary PNG endpoints: use `curl -o file`; don't pipe to `jq`.
- Default `limit` is 100; pass a larger `limit` when counting.
- Frame IDs/group IDs are UUIDs; prompt IDs are sha256 hex.
