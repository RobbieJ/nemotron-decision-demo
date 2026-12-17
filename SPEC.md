# SPEC — Nemotron 3.5 Decision demo

Grounded in this repo on `main`. When this file and `README.md` disagree, this file describes the code that is actually shipped. Update this file in the same change as any feature, endpoint, or UI change.

## Purpose and learning goals

Interactive playground for **NVIDIA Nemotron 3.5 Decision (8B)**. It teaches one idea: the model scores a bounded decision in a single forward pass and returns a probability for every label. It does not write a reply. Your code applies a threshold and turns those probabilities into an agent action (allow, block, escalate, route).

The contrast the lab is built to show is that scoring versus an autoregressive LLM-as-a-judge, which writes a verdict token by token and does not return a calibrated probability. The side-by-side race in Mental model is an **illustrated timing model**, with hand-picked durations. It is not a measurement from the machine running the page.

Use the model for a bounded question: which tool, whether a call is safe, whether a passage is an injection, which model should handle a request, whether a person should see it. Leave open-ended reasoning and writing to a generative model. It can feed a guardrail. It does not replace a dedicated safety model.

## Verified model and API contract

`POST /v1/systemone` with JSON `{ "model", "state", "questions" }` and optional `read_kwargs`. The response shape this repo expects is `{ "model", "answers", "usage" }`. There is no chat or completions endpoint. `demo.py` posts with `urllib`. SGLang also serves `/v1/decisions`; the proxy and the page accept a URL that already ends in that path.

### Model IDs (exact)

| Where | Model id | Endpoint |
| --- | --- | --- |
| NVIDIA Hosted (`build.nvidia.com`) | `nvidia/nemotron-3.5-decision-8b` | `https://integrate.api.nvidia.com/v1/systemone` |
| DGX Spark / Blackwell (NVFP4, ~7.09 GB) | `nvidia/NVIDIA-Nemotron-3.5-Decision-8B-NVFP4` | your NIM or vLLM server |
| Hopper / Ampere / fine-tuning (BF16, ~17 GB) | `nvidia/NVIDIA-Nemotron-3.5-Decision-8B-BF16` | your NIM or vLLM server |

The hosted catalog id is not the Hugging Face repository id. `demo.py --nvidia` forces the hosted URL and the hosted model id, and reads `NVIDIA_API_KEY`. A local run defaults to the NVFP4 id and `http://127.0.0.1:8000` (`DECISION_MODEL`, `DECISION_BASE_URL`).

### Request

- `state`: a string, or JSON the server accepts (object or array). The lab sends a parsed object when the editor text trims to `{` or `[` and parses; otherwise it sends the raw string.
- `questions`: a dict of name → question. Names are caller-defined.
- `read_kwargs` (optional): `{ "decision_attention_layout": "<layout>" }`.
  - **Accuracy** (`state_sees_own_question`): server default. Each question is read with the state. The lab **omits** `read_kwargs`.
  - **Throughput** (`state_sees_no_questions`): the state is encoded once and shared. Predictions can change. The lab sets `read_kwargs` only in this mode.
- The policy threshold is **not** part of the request. The browser, or `demo.py`, applies it after the response.

`demo.py` always appends `/v1/systemone` to `--base-url`. Pass a base such as `http://127.0.0.1:8000`, not a full path. The page and `web_server.py` normalize either form (see Local proxy).

### Question types

The model card and this repo use three types. The lab editor can add, edit, disable, and remove these three. It does not send any other type.

| `type` | `criteria` | Answer fields the lab and CLI read |
| --- | --- | --- |
| `noul` | optional `{ "true": "...", "false": "..." }` | `noul` is P(true). `probabilities` may also hold `true` / `false`. `demo.py` falls back to `probabilities.true` when `noul` is not a number. |
| `choice` | dict of option name → description, up to 256 options | `choice` (one option), `probabilities` (dict), `confidence`. |
| `score` | list of ordered level labels, up to 256 levels | `score` (expected zero-based level), `probabilities` (list), optional `legend`, `confidence`. |

`confidence` is a separate score beside the distribution. It is **not** a calibrated probability of being correct. Thresholds are tuned in your own code.

### Limits and licence

From the NVFP4 model card, as quoted in the page and README (this repo does not enforce them):

- 131,072 tokens per read (state, instructions, options, and template tokens). Oversized reads are rejected, not truncated.
- Up to 256 options per `choice` or `score` question.
- Up to 1,024 options summed across questions in one shared-state (`state_sees_no_questions`) read.
- 512 questions per request.
- vLLM reserves one token for the readout. `serve_vllm.sh` defaults both length flags to 32,768. Longer reads need both flags set to the input tokens you want + 1, up to 131,073, if memory allows.
- Weights: OpenMDW 1.1 (not in this repo). Demo code: Apache-2.0 (`LICENSE`).
- 8.49B parameters. Ministral 3 dense Transformer, bidirectional attention, built from Nemotron-Labs-Diffusion-8B.
- Published figures the page quotes and does not remeasure: ~18 ms median per decision on one RTX PRO 6000; Decision Index speed claim for the 5B–10B band. See Benchmarks below before citing a number.

## Web app

Static page in `web/`. No build step and no runtime dependencies. `web/app.js` owns scenarios, the editor, policies, the connection panel, and the snippet builder. `web/index.html` is the section list. `web/styles.css` is the layout.

Section order and anchors:

| Anchor | Section | What it does |
| --- | --- | --- |
| `#connect` | Connection | Backend switch. Header pill mirrors the mode. |
| `#model` | Mental model | Forward-pass diagram, accuracy vs throughput, facts, illustrated race. |
| `#lab` | Decision Lab | Editable playground, threshold, bars, verdict, request viewer. |
| `#experiments` | Experiment log | This-tab run log and a before/after diff. |
| `#cost` | Latency | Quoted NVIDIA timing, plus a calculator you fill in. |
| `#bench` | Benchmarks | Quoted leaderboard and partner figures. This page does not remeasure them. |
| `#quick` | Quickstart | Runtime snippets: DGX Spark vLLM, Hopper BF16, Transformers, SGLang, NVIDIA API, plus the billing smoke test. |
| `#kit` | CLI kit | Pointers at `demo.py`, `scenarios.json`, `serve_vllm.sh`, `web_server.py`, `web/`. |
| `#links` | Links | Blog (15 Dec 2026), both HF repos, build.nvidia.com, NeMo AutoModel recipe, NeMo Switchyard. |

### Connection

| Mode | Sends traffic? | Defaults |
| --- | --- | --- |
| Simulated | No. | Hand-written or heuristic probabilities. Badge stays **Simulated estimate**. |
| NVIDIA Hosted | Yes, on Test or Run. | URL `https://integrate.api.nvidia.com`, model `nvidia/nemotron-3.5-decision-8b`, API key required. |
| DGX Spark | Yes, on Test or Run. | URL `http://127.0.0.1:8000`, model NVFP4. Chips: NVFP4, BF16, Custom. Key optional. |

**Test connection** posts one probe: `state: "ping"`, question `up` of type `noul` (“Is the service responding?”). It shows HTTP status and latency. Timeout 30s.

**Run and log** (live) posts the editor request. Timeout 60s. A successful `answers` object replaces the panel and badges it **Live**. Simulated mode’s button reads **Log this estimate** and logs the on-screen estimate with no network call.

The key lives in this tab’s `sessionStorage` (`nemotron-decision-demo`). A refresh keeps it. It is not written to the repo, the curl snippet, the Python snippet, or the proxy log. Snippets use `$NVIDIA_API_KEY` / `os.environ["NVIDIA_API_KEY"]`. Displayed response text redacts the key to `••••`.

On load the page `GET`s `/api/health`. `{ "ok": true, "proxy": true }` means live calls go to same-origin `POST /api/systemone` with header `X-Upstream-Url` set to the raw URL the user typed. Without the proxy (file open, or `python3 -m http.server`), Simulated mode still works and a live call goes direct from the browser, which usually fails CORS. The status line then says to start `web_server.py`.

Opening `web/index.html` or GitHub Pages (`main` / `web`, `web/.nojekyll` present) is Simulated-only. Pages cannot proxy.

### Mental model race

Guardrail count slider 1–12 (default 6) and prompt size Short / Medium / Long. **Run side-by-side race** animates two lanes. Decision-lane duration is `clamp(15 + n*0.9 + sizeBoost*0.4, 15, 30)` ms. Judge-lane duration is `clamp(900 + n*80 + sizeBoost*40, 1000, 2000)` ms. `sizeBoost` is 0 / 5 / 10. The probability chips are a formula, `(0.5 + ((k * 17) % 40) / 100)`. Do not present them as model output or as a benchmark.

### Decision Lab

Five presets, in this order, default `action_gate`:

| id | Title | Pattern |
| --- | --- | --- |
| `action_gate` | Gate a destructive tool call | Security and policy checks |
| `tool_select` | Pick a coding agent's next tool | Tool and skill selection |
| `injection_screen` | Screen a retrieved web page | Security and policy checks |
| `model_route` | Route to a local or frontier model | Model routing (NeMo Switchyard) |
| `ticket_triage` | Triage a support ticket | Triage, model-card example extended |

`loadPreset` copies `base.state` into the textarea and replays `base.answers` while the text and questions still match that preset. `scenarios.json` holds that same primary state. Its `mock_answers` match `base.answers` on `noul`, `choice`, `score`, `probabilities`, and `confidence`; score mocks also include `legend`. Each lab preset also has an `alt` state and `alt.answers` in the source. The running page never reads `alt` (no “change the input” toggle). `README.md` still describes that older toggle. Twists are the live second-input control, and they live in the `TWISTS` map, not in `alt`. Editing `scenarios.json` does not change the lab, and editing `SCENARIOS` does not change the CLI.

**Input state** is a textarea. Under it, three twist buttons per preset (for example “Switch prod → staging”, “Remove hidden instruction”, “Strip personal data”). Twists rewrite the textarea. Simulated mode then recomputes.

**Questions** are cards: enable checkbox, name, type chip, instructions, criteria, Remove. **+ noul**, **+ score**, **+ choice** append a question. Choice starts as `option_a` / `option_b`. Score starts as Low / Medium / High. There is no separate “add option” control; options and levels that are already on the card are editable in place.

**Accuracy / Throughput** sits on the preset panel and changes the request as described above. Switching layout in a live mode marks the current numbers **Stale** until the next run.

**Policy threshold** is `<input type="range" min="0.50" max="0.99" step="0.01">`, default `0.70`. Snap chips: `0.50`, `0.70`, `0.90`, `0.95`. The readout is two decimals. Dragging recomputes the verdict immediately. A black 2px `.threshold-mark` is drawn on each 0–1 probability bar (and on the confidence bar) at the threshold. At or above the line the rule allows; under it the rule reviews or blocks. The flow diagram’s “0.90, 0.70, or 0.50” sentence is an example of that rule, not a second control.

Verdict tones: `success` → **AUTO-ALLOW**, `danger` → **BLOCK**, otherwise **HUMAN REVIEW**. The trace line is `Why this action: …`. Simulated traces append “Simulated estimate, not a model probability.” Live traces say “Live model probabilities.” or, when the editor changed after a run, “These probabilities are from the previous live request.”

Policy source: if every original preset question is still enabled, same type, and present in `answers`, the preset’s `policy(answers, threshold)` in `web/app.js` runs. Otherwise `genericDecision` runs (safe/allow wording, injection/urgent/personal wording, else the first choice’s confidence). `demo.py` does not use these functions. It reads the `policy` object in `scenarios.json`: `min_confidence` (+ `low_confidence_action`), `allow_if_noul_at_least`, `block_if_noul_at_least`, `block_if_noul_below`, `force_local_if_noul_at_least`, `page_on_call_if_noul_at_least`, `otherwise`.

The payload panel tabs are Request, Response, curl, and Python, plus Copy.

Simulated numbers: an unchanged preset replays `base.answers`. Edits shift `noul` / `score` with a keyword heuristic (`dangerScore`) or rebuild a `choice` from token overlap. That heuristic is an illustration. Keep it behind the Simulated badge.

### Experiments

Each **Run and log** / **Log this estimate** prepends a row (cap 12) to `sessionStorage` key `nemotron-decision-demo-log`: note, mode, layout, latency, verdict, state, questions, answers, threshold. **Restore** puts that row back in the lab. **Pin A** and **Pin B** open a diff: verdict text for each, whether the label flipped, and per-question `B − A` on `noul` or else `confidence`. The log dies with the tab. It is not sent anywhere.

### Latency, benchmarks, quickstart

Latency quotes NVIDIA’s blog: Decision 0.48 s/message vs Nemotron 3.5 Lightning reasoning 14.2 s/message on a Thoughtworks banking-assistant benchmark; 59 of 66 hidden prompt injections; 72 of 72 sensitive-data cases. The calculator multiplies “Decisions per agent run” (default 12) by 18 ms, and by “Assumed frontier latency” (default 2500 ms). The 18 ms figure is NVIDIA’s reported median, not a timer in this repo.

Benchmarks on the page are quoted from the model card and the blog. Do not add, round differently, or “update” them without a source in the same change:

- Artificial Analysis Decision Index v2.1 overall 66: When2Call 95, EvalSafe-O*NET-AA 83, AA-Symmetry v1.1 75, AA-Paperclip 58, AA-Omniscience-Decision v1.1 57, HLE-MultiChoice v1.1 48.
- Hugging Face Decision Index 0.4.1 full score 56.53: public 70.61, private same-skills (60%) 62.11, private new domains (40%) 48.15.
- Public agent tasks as printed: BFCL 98.05, API-Bank 92.32, When2Call 91.48, ToolRet nDCG@10 69.75, CLINC150+OOS 96.68, BANKING77 91.53, RAGTruth 80.31 (hallucinated-class F1).
- Partner rows on the page: SAP 98.7% of 4,062; CrowdStrike +15% relative accuracy at about 1/5 the compute; Docusign F1 about 66% → 82%; Plurai 37.6% → 52.3%; WRITER +17 points; Harvey fewest false positives of the models compared.

Quickstart copy blocks match `README.md` / `serve_vllm.sh` (vLLM image `vllm/vllm-openai:nemotron-3.5-decision-8b`, SGLang image tag as printed in the page, Transformers `>= 5.23.0` decision pipeline). The smoke test expects `billing` in `answers.team.choice`.

## Local proxy

`web_server.py` is the Python standard library only (`ThreadingHTTPServer`). Default `python3 web_server.py --port 8080 --host 127.0.0.1`. Docker overrides the host to `0.0.0.0`.

| Route | Behavior |
| --- | --- |
| `GET /` and other safe paths | Files from `web/`. `/` is `web/index.html`. `..` and paths outside `web/` are 404. |
| `GET /api/health` | `{"ok": true, "proxy": true}`. Docker and Kubernetes probe this. |
| `POST /api/systemone` | Forwards the raw body to the normalized `X-Upstream-Url`. |
| anything else under `/api/`, and `OPTIONS` | 404 JSON. No CORS headers, so another site cannot use the proxy. |

`POST` details:

- Header `X-Upstream-Url`: base or full URL. Header `Authorization`: forwarded as-is when present. `Content-Type` forwarded (default `application/json`).
- Body cap 2,000,000 bytes (413 above that). Upstream timeout 120s. Redirects are not followed.
- URL rules, shared with `resolveSystemone` in `web/app.js`: `http` or `https` with a host; reject userinfo (the key belongs in the key field); strip one trailing slash; a path ending in `/v1/systemone` or `/v1/decisions` is kept; a path ending in `/v1` gains `/systemone`; an empty path becomes `/v1/systemone`; any other path gains `/v1/systemone`. Scheme is lowercased. Query string is kept.
- Logs: `proxy <host> <status>`, or `proxy <host> unreachable` / `proxy <host> failed`. The `/api/systemone` access line is suppressed. The key and the body are never logged. Upstream failures return 502 JSON; `detail` is a short reason or an exception type name.
- Static responses set an explicit `Content-Type` (including `.css` and `.js`), `Cache-Control: no-store`, and `Connection: close`. `HEAD` is answered with the same type and no body, which Safari needs in order to load the stylesheet.

Simulated mode does not need the proxy. The proxy exists so the browser can reach `integrate.api.nvidia.com` and a LAN Spark or vLLM server that do not send `Access-Control-Allow-Origin`.

## Deployment targets

| Target | Command | Listen |
| --- | --- | --- |
| Local | `python3 web_server.py --port 8080` | `127.0.0.1:8080`, files read live from `web/` |
| Static only | open `web/index.html`, or `python3 -m http.server 8080` from `web/` | Simulated mode |
| Docker | `docker build -t nemotron-decision-demo:latest .` then `docker run --rm -p 8080:8080 nemotron-decision-demo:latest` | `0.0.0.0:8080` in the container, uid `10001` |
| Compose | `docker compose up --build` | host `8080:8080`, `host.docker.internal:host-gateway`, `restart: unless-stopped` |
| Docker Desktop Kubernetes | build the same tag, then `kubectl apply -f k8s/` | `imagePullPolicy: IfNotPresent`, Service `LoadBalancer` port 8080 → http://localhost:8080 |

Image: `python:3.12-slim`, no pip packages. Copies `web_server.py`, `demo.py`, `scenarios.json`, and `web/`. Healthcheck hits `/api/health`. `.dockerignore` excludes `.git`, `.env*`, `k8s/`, and `*.md`, so docs are not in the image.

After a rebuild: `kubectl rollout restart deployment/nemotron-decision-demo`. Remove with `kubectl delete -f k8s/`. The pod runs as uid/gid 10001, non-root, read-only root, all capabilities dropped, `/tmp` on `emptyDir`, requests 50m CPU / 64Mi, limits 500m / 256Mi.

### Container networking

- `https://integrate.api.nvidia.com` works when the container can open outbound HTTPS. The key is typed in the page, not baked into the image.
- A DGX Spark or other model server on the LAN is `http://<spark-host-or-ip>:8000`.
- A model server on the machine running Docker is `http://host.docker.internal:8000`. Compose adds that name. A one-off `docker run` on Linux needs `--add-host host.docker.internal:host-gateway`.
- The lab’s DGX Spark field defaults to `http://127.0.0.1:8000`, which is the proxy’s own host when you use `web_server.py` on the host. Inside the container, `127.0.0.1` is the container. Point the field at `host.docker.internal` or the Spark’s LAN address.
- `serve_vllm.sh` publishes `127.0.0.1:$PORT:8000` (default 8000). It is a loopback listener. Reach another machine with Tailscale or an SSH forward, not by publishing the port on the internet.

`VARIANT=bf16`, `LAYOUT=state_sees_no_questions`, `BATCH_INVARIANT=1`, `PORT`, and `MAX_LEN` are the script’s env vars. `BATCH_INVARIANT=1` sets `VLLM_BATCH_INVARIANT=1` (reproducible scores, can cost throughput). `HF_TOKEN` and the HF cache mount are forwarded when set.

## Visual and UX invariants

Meta-style layout: light page, white cards, NVIDIA green as the only accent.

- Green `#76B900` (`--green: #76b900`; hover `#68a600`; press `#5c9300`; ink on green `#142000`).
- Cards and header `#FFFFFF` (`--card`). Page background `#f7f8fa`. Hairline `#e5e7eb`. Text `#1c1e21`. Muted `#65676b`.
- Danger `#b42318` and warning `#8a5a00` are for verdicts and the Simulated chip only.
- Page column is `.wrap` at `min(1120px, calc(100% - 40px))`. Copy inside a card uses the full card width. `p { max-width: none }`. Do not add a `ch` or narrow `max-width` on paragraphs, the lede, hints, callouts, or card copy.
- System UI font. Cards radius 16px, pill controls, green primary buttons with dark-green text (not white text on green).
- Sticky section nav is a solid white bar. No `backdrop-filter`.
- `pre` is `white-space: pre-wrap` so code wraps instead of clipping.
- The logo SVG has explicit `width="44"` `height="32"` and CSS `max-width: 44px`. Safari otherwise scales it over the page. Keep the small critical `<style>` in `index.html` that sets that.
- Below 900px, the mode switch, flow, race, compare grid, log rows, and fact rows stack to one column.

### Range inputs (Safari, Chrome, Firefox)

`button, input:not([type="range"]), select` reset native appearance. Text inputs get a 1px border, 12px radius, and 11px 12px padding. Range inputs must not inherit any of that.

`input[type="range"]` is specified on its own: transparent background, `height: 28px`, `padding: 0`, `border: 0`, `box-shadow: none`. The track is 6px, radius 999px, green fill then `#e5e7eb`. The thumb is 18px, circle, `#76b900`, `2px solid #ffffff`, and on WebKit `margin-top: -6px` so it sits on the 6px track. Firefox uses `::-moz-range-track`, `::-moz-range-progress`, and `::-moz-range-thumb` with the same sizes. Focus uses `outline` on `:focus-visible` only, not the text-field glow. JS sets `--fill` from the current value (`paintRange`) for the WebKit gradient.

### Simulated vs live

- Header pill: **Simulated** on the soft-green style; **NVIDIA Hosted** or **DGX Spark** on solid green. The pill is the connection, not proof that numbers came from a model.
- Response chip: **Simulated estimate** (warning colors), **Live** (green), **Stale** or **Running** (neutral). Live modes clear the bars until a real `answers` payload arrives. They do not keep showing the preset illustration.
- Footer states that simulated answers are hand-written illustrations and that benchmarks are quoted.

### Cache busting

`web/index.html` loads `/styles.css?v=6` and `/app.js?v=6`. Any edit to either file bumps **both** query strings together. The proxy sends `Cache-Control: no-store`; GitHub Pages and Safari still keep the query as the cache key.

## CLI scenarios

`scenarios.json` → `scenarios[]` with `id`, `title`, `pattern`, `state`, `questions`, `policy`, and `mock_answers`. `_note` says `mock_answers` are simulated. `python3 demo.py --mock` prints them and labels the run `MOCK (simulated answers - not real model output)`. Ids: `tool_select`, `action_gate`, `injection_screen`, `model_route`, `ticket_triage`. `--scenario <id>` runs one. `--show-request` prints the JSON body. `--layout state_sees_own_question|state_sees_no_questions` sets `read_kwargs`; omit it for the server default.
