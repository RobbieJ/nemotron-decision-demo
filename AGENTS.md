# AGENTS

Operating guide for CLI coding agents (Claude Code, Codex, Cursor CLI) in this repo.

`SPEC.md` is the source of truth for behavior, endpoints, model IDs, and UI. Read it before changing the lab, the proxy, the CLI, or the manifests. When you change a feature, an endpoint, or the UI architecture, update `SPEC.md` in the same change. `README.md` is the human quickstart. Two of its lab sentences are older than the page: the threshold is the 0.50–0.99 slider, and there is no “change the input” toggle. Preset `alt` objects in `web/app.js` are unused; twists in `TWISTS` are the second input.

## File map

| Path | Role |
| --- | --- |
| `SPEC.md` | Current specification. Keep it aligned with the code. |
| `AGENTS.md` | This guide. |
| `README.md` | Human quickstart: CLI, Docker, Kubernetes, model-card commands. |
| `LICENSE` | Apache-2.0 for the demo code. Weights are not included (OpenMDW 1.1, separate). |
| `demo.py` | Stdlib CLI. Posts `scenarios.json` to `POST /v1/systemone` and prints a policy action. `--mock` uses `mock_answers`. |
| `scenarios.json` | Five CLI scenarios, one state each, plus simulated `mock_answers`. |
| `serve_vllm.sh` | vLLM Docker launcher. `VARIANT=nvfp4\|bf16`, `PORT`, `MAX_LEN`, `LAYOUT`, `BATCH_INVARIANT`. Binds host `127.0.0.1`. |
| `web_server.py` | Stdlib server for `web/` plus `POST /api/systemone` and `GET /api/health`. |
| `web/index.html` | Section structure, copy, and the `?v=` tags for CSS and JS. |
| `web/app.js` | Presets, twists, editor, threshold, race, experiment log, connection panel, curl/Python snippets. |
| `web/styles.css` | Layout, color tokens, range-input styling, 900px breakpoint. |
| `web/.nojekyll` | Stops GitHub Pages from running Jekyll on `/web`. Leave it empty and tracked. |
| `Dockerfile` | `python:3.12-slim`, uid 10001, no pip, listens `0.0.0.0:8080`. |
| `docker-compose.yml` | `8080:8080`, `host.docker.internal:host-gateway`, healthcheck. |
| `k8s/manifest.yaml` | Deployment + LoadBalancer. `imagePullPolicy: IfNotPresent`, probes on `/api/health`. |
| `.dockerignore` | Drops `.git`, `.env*`, `k8s/`, `*.md`, caches. Docs and manifests are not in the image. |
| `.gitignore` | Python caches, venvs, `.env*`, editor files. |

`web/app.js` `SCENARIOS` and `scenarios.json` are two copies of the five base requests. The lab adds twist buttons and JS `policy(answers, threshold)`. The CLI reads the JSON `policy` object. `SCENARIOS[].alt` is not read. Change the file the surface you are editing actually loads, and update `SPEC.md` when user-visible behavior changes.

## Dev loop

From the repo root, no install:

```bash
python3 web_server.py --port 8080
```

Open http://127.0.0.1:8080/ . The process serves `web/` off disk, so HTML, CSS, and JS edits show on reload. Do not rebuild Docker to iterate on the page.

```bash
python3 demo.py --mock
python3 demo.py --mock --scenario action_gate --show-request
```

Docker and Kubernetes copy `web/` at **build** time. A page change needs a new image before those targets show it:

```bash
docker build -t nemotron-decision-demo:latest .
docker compose up --build
kubectl apply -f k8s/
kubectl rollout restart deployment/nemotron-decision-demo
```

The image tag must stay `nemotron-decision-demo:latest` so `imagePullPolicy: IfNotPresent` finds the local build. Markdown-only edits do not need a rebuild (`.dockerignore` excludes `*.md`). `k8s/` is applied from the host, not from the image.

`python3 -m http.server` and opening `web/index.html` are Simulated mode only. Live NVIDIA or Spark calls need `web_server.py` or the container.

## Verify before a commit or PR

Run what your change can affect. The full pass:

```bash
python3 demo.py --mock
bash -n serve_vllm.sh
```

Proxy, URL normalization, and “the key is not logged”:

```bash
python3 - <<'PY'
import web_server
cases = {
    "https://integrate.api.nvidia.com": "https://integrate.api.nvidia.com/v1/systemone",
    "https://integrate.api.nvidia.com/v1": "https://integrate.api.nvidia.com/v1/systemone",
    "https://Integrate.API.nvidia.com/v1/systemone/": "https://Integrate.API.nvidia.com/v1/systemone",
    "http://127.0.0.1:8000/v1/decisions": "http://127.0.0.1:8000/v1/decisions",
    "http://dgxspark:8000/nim": "http://dgxspark:8000/nim/v1/systemone",
}
for raw, want in cases.items():
    got = web_server.resolve_systemone(raw)
    assert got == want, (raw, got, want)
try:
    web_server.resolve_systemone("https://user:secret@example.com/v1")
    raise SystemExit("userinfo should be rejected")
except ValueError:
    pass
print("url normalization ok")
PY

python3 web_server.py --port 8765
# other shell:
curl -sf http://127.0.0.1:8765/api/health
# expect {"ok": true, "proxy": true}
# POST /api/systemone with a fake Authorization and a junk upstream.
# The server log may contain "proxy <host> <status>". It must not contain the
# bearer token or the request body.
```

YAML, with a tool already on the machine. Do not pip-install a parser for this:

```bash
docker compose config -q
kubectl apply --dry-run=client -f k8s/manifest.yaml
```

UI, when `web/index.html`, `web/styles.css`, or `web/app.js` changed:

- Bump the `?v=` query on **both** `/styles.css` and `/app.js` in `web/index.html`. They move together.
- Desktop and a viewport under 900px: section nav, connection card, lab editor, threshold slider, experiment log.
- Safari-safe sliders: the threshold control and the race guardrail control show a 6px track and a centered 18px green thumb. They must not pick up the text input’s border, radius, or padding. Check `:focus-visible` draws an outline, not the text-field ring.
- Simulated mode badges **Simulated estimate** and never looks like a live response. NVIDIA Hosted and DGX Spark show empty bars until Run, then **Live**.

## Hard rules

- Python standard library and the existing Docker base image only. No npm, no pip, no new runtime package, unless the user explicitly asks for one.
- Never hardcode, commit, or log an API key. Snippets keep `$NVIDIA_API_KEY`. `sessionStorage` in the page is the only place a key the user typed may sit. `.env` stays untracked.
- Never invent model IDs, benchmark numbers, or API fields. The only model ids are the three in `SPEC.md`. Question types this repo sends are `noul`, `score`, and `choice`. Response fields the code reads are `model`, `answers`, `usage`, and per answer `noul`, `choice`, `score`, `probabilities`, `legend`, `confidence`.
- The threshold stays in the client (and in `demo.py` policy). It is not added to the `/v1/systemone` body.
- Keep NVIDIA green `#76B900` on white cards and the light page (`#FFFFFF`, `#f7f8fa`). Card prose stays full width of the card: no `max-width: 65ch` (or similar) on paragraphs, the lede, hints, or card copy. The `.wrap` column (`min(1120px, …)`) is the page measure; leave it.
- Keep the range-input rules in `SPEC.md` intact when you touch `styles.css`. A generic `input { border; padding }` will flatten the slider on Safari.
- Keep the logo’s HTML width and height. Safari will otherwise scale the SVG over the page.
- The race, `dangerScore`, and `mock_answers` stay labeled as illustrations. Do not wire them up as if they were the model, and do not drop the badge.
- `demo.py` URL joining and the proxy’s `resolve_systemone` are different on purpose. The CLI appends `/v1/systemone` to a base URL. The proxy accepts a base or a full path. Do not “unify” them without an explicit request and a `SPEC.md` update.
- Do not add private or personal data, real credentials, customer content, or internal hostnames. Scenarios stay fictional.
- Do not put the model weights in this repo.

## Where to edit

| Task | Edit |
| --- | --- |
| Lab preset, twist, verdict rule, simulated estimate | `web/app.js`, then `SPEC.md` if behavior changes |
| Section copy or a new control | `web/index.html` and the matching JS, bump `?v=` |
| Color, slider, breakpoint | `web/styles.css`, bump `?v=` |
| Proxy routes, logging, URL rules | `web_server.py` and the copy of the rules in `web/app.js` |
| CLI scenario or CLI policy | `scenarios.json` and, if the flag surface changes, `demo.py` |
| Serve flags | `serve_vllm.sh` and the Quickstart block in `web/index.html` |
| Image or cluster shape | `Dockerfile`, `docker-compose.yml`, `k8s/manifest.yaml` |
