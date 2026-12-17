# Nemotron 3.5 Decision: learning demo

A small kit for learning how NVIDIA **Nemotron 3.5 Decision** (8B) works, and for trying it on your own agent decisions.

Two ways to use it:

- **Interactive web lab** in [`web/`](web/) — five scenarios, an input toggle, a 0.90 / 0.70 / 0.50 threshold, accuracy vs throughput, probability bars, and agent-action rules. A connection panel switches Simulated mode, NVIDIA’s hosted API, and a local DGX Spark NIM or vLLM server. No build step.
- **Local proxy** — [`web_server.py`](web_server.py) serves that page and forwards `POST /api/systemone` to the URL you type, so the browser is not blocked by CORS.
- **CLI** — [`demo.py`](demo.py) posts the same decisions to `POST /v1/systemone`. [`serve_vllm.sh`](serve_vllm.sh) starts the model under vLLM. `python3 demo.py --mock` needs no GPU.
- **Docker** — [`Dockerfile`](Dockerfile) and [`docker-compose.yml`](docker-compose.yml) run the same page. [`k8s/manifest.yaml`](k8s/manifest.yaml) deploys it on Docker Desktop Kubernetes.

The model does not write text. You send a **state** and named **questions**. It returns a probability for every option in one forward pass. Your code applies thresholds: allow, block, or escalate.

Facts below come from NVIDIA’s blog (15 Dec 2026) and the Hugging Face model cards:

- NVFP4 (recommended on Blackwell, including DGX Spark): https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Decision-8B-NVFP4
- BF16 (Ampere and Hopper, fine-tuning, Transformers): https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Decision-8B-BF16
- Blog: https://developer.nvidia.com/blog/nvidia-nemotron-3-5-decision-brings-fast-accurate-decisions-to-ai-agents/
- Hosted API: https://build.nvidia.com/nvidia/nemotron-3.5-decision-8b — model name `nvidia/nemotron-3.5-decision-8b`, endpoint `https://integrate.api.nvidia.com/v1/systemone`

## Interactive web demo

### Simulated mode, no server

Opening `web/index.html` in a browser runs the lab. Or, from `web/`:

```bash
python3 -m http.server 8080
```

Simulated mode needs no GPU and no API key. Every illustrated answer is badged **Simulated**. It is not model output.

GitHub Pages: Settings → Pages → Deploy from a branch → `main` → folder `/web`. There is no build. `web/.nojekyll` keeps Jekyll from rewriting the folder. Pages can run Simulated mode. It cannot proxy NVIDIA or your Spark.

### Live mode, with the local proxy

NVIDIA’s API and a normal vLLM or NIM server do not send `Access-Control-Allow-Origin` for a static page, and a different port counts as a different origin. [`web_server.py`](web_server.py) is a standard-library server that fixes that. It serves `web/` and forwards one route:

```bash
python3 web_server.py
# http://127.0.0.1:8080/
```

The page posts to same-origin `/api/systemone` with your URL in `X-Upstream-Url` and your key in `Authorization`. The proxy completes the URL and forwards the body. It binds to `127.0.0.1`. It does not log the key or the body. It does not add CORS headers, so another website cannot use the proxy from the browser.

In the connection panel:

| Mode | What it does |
| --- | --- |
| Simulated | Hand-written probabilities. Nothing is sent. |
| NVIDIA Hosted | Preset `https://integrate.api.nvidia.com`, model `nvidia/nemotron-3.5-decision-8b`, masked API key. A base URL or a full `/v1/systemone` URL both work. |
| DGX Spark | Endpoint such as `http://127.0.0.1:8000`, `http://dgxspark:8000`, or `http://host:8000/v1/systemone`. Optional key. Model defaults to `nvidia/NVIDIA-Nemotron-3.5-Decision-8B-NVFP4`, with chips for BF16 and a custom NIM name. |

**Test connection** sends a one-question probe and shows HTTP status and latency. **Run scenario** posts the lab request and replaces the blank live panel with the response, badged **Live**. The threshold stays in the browser. It is not sent to the model.

The key is kept in this tab’s session storage so a refresh does not wipe it. It is not written into the repo, the curl snippet, or the proxy log. Snippets use `$NVIDIA_API_KEY`.

URL rules, in the page and in the proxy: a host or a host plus `/v1` becomes `/v1/systemone`. A URL that already ends in `/v1/systemone` or `/v1/decisions` is used as given.

If you open the static page without the proxy, Simulated mode still works. A live call then goes directly from the browser and usually fails CORS. The status line says to start `web_server.py`, and the curl snippet still works from a terminal.

What you can change in the lab:

| Control | What it does |
| --- | --- |
| Scenario | Gate a destructive tool call, pick the next tool, screen a retrieved page, route to a local or frontier model, or triage a ticket. |
| Change the input | Swaps in a second state. In Simulated mode it also swaps the illustrated answers. |
| Policy threshold | Strict 0.90, balanced 0.70, or loose 0.50. The agent-action line is recomputed in the page. |
| Accuracy / throughput | Accuracy omits `read_kwargs` (server default `state_sees_own_question`). Throughput sets `decision_attention_layout` to `state_sees_no_questions`. |

The lab’s threshold selector is page policy. `demo.py` uses the fixed `policy` object on each scenario in `scenarios.json` instead.

## Run with Docker or Docker Desktop Kubernetes

The image is `python:3.12-slim`. That tag is published for both Apple Silicon (`arm64`) and `amd64`. Nothing is installed with pip. The process listens on `0.0.0.0:8080` inside the container so the published port is reachable, and it runs as uid `10001`.

`POST /api/systemone` forwards to whatever URL you type in the connection panel. `https://integrate.api.nvidia.com` works as long as the container can open outbound HTTPS. A vLLM or NIM server on another machine is `http://<spark-host-or-ip>:8000`. A server on the machine running Docker is `http://host.docker.internal:8000` (the Compose file adds that name on Linux as well as on Docker Desktop).

### Docker

```bash
docker build -t nemotron-decision-demo:latest .
docker run --rm -p 8080:8080 nemotron-decision-demo:latest
```

Open http://localhost:8080 .

To reach a server on the Mac or Linux host from that container, add the host name:

```bash
docker run --rm -p 8080:8080 --add-host host.docker.internal:host-gateway nemotron-decision-demo:latest
```

### Docker Compose

```bash
docker compose up --build
```

That publishes `8080:8080` and sets `host.docker.internal`. Stop it with Ctrl-C, or `docker compose down`.

### Docker Desktop Kubernetes

Build the image locally first. `imagePullPolicy: IfNotPresent` lets the cluster use that image without a registry. Docker Desktop’s Kubernetes uses the same Docker images.

```bash
docker build -t nemotron-decision-demo:latest .
kubectl apply -f k8s/
```

The Service is a `LoadBalancer` on port 8080. Docker Desktop maps that to http://localhost:8080 .

After you rebuild the image, restart the pod so it picks up the new build:

```bash
kubectl rollout restart deployment/nemotron-decision-demo
```

Remove it with:

```bash
kubectl delete -f k8s/
```

From a pod, a model server on the host is still `http://host.docker.internal:8000`. Docker Desktop resolves that name. A DGX Spark on the LAN is `http://<spark-host-or-ip>:8000`.

## CLI demo

Standard library only. Python 3.8+.

```bash
python3 demo.py --mock
python3 demo.py --mock --scenario action_gate --show-request
```

Mock answers are simulated. They are not model output.

Against a server you already have:

```bash
python3 demo.py
python3 demo.py --base-url http://127.0.0.1:8000
python3 demo.py --layout state_sees_no_questions --show-request
```

`--layout state_sees_own_question` is accuracy mode. `--layout state_sees_no_questions` is throughput mode. Omit `--layout` to keep the server default (accuracy).

Hosted NVIDIA API:

```bash
export NVIDIA_API_KEY
python3 demo.py --nvidia
```

That posts to `https://integrate.api.nvidia.com/v1/systemone` with model `nvidia/nemotron-3.5-decision-8b`.

## Quickstart

### DGX Spark and other Blackwell GPUs (NVFP4)

About 7.09 GB of weights. The `vllm/vllm-openai:nemotron-3.5-decision-8b` image is published for arm64 and amd64, so it runs on DGX Spark (GB10).

```bash
./serve_vllm.sh
```

The same command, written out:

```bash
docker run --rm --gpus all --shm-size=1g -p 127.0.0.1:8000:8000 \
  vllm/vllm-openai:nemotron-3.5-decision-8b \
  nvidia/NVIDIA-Nemotron-3.5-Decision-8B-NVFP4 \
  --host 0.0.0.0 --port 8000 \
  --max-model-len 32768 --max-num-batched-tokens 32768
```

Options on the script:

```bash
VARIANT=bf16 ./serve_vllm.sh
LAYOUT=state_sees_no_questions ./serve_vllm.sh
BATCH_INVARIANT=1 ./serve_vllm.sh
PORT=8000 MAX_LEN=32768 ./serve_vllm.sh
```

`BATCH_INVARIANT=1` sets `VLLM_BATCH_INVARIANT=1` for reproducible scores across batch sizes. It can cost throughput.

vLLM reserves one token for the readout step. For longer reads, set both limits to the input tokens you want + 1 (up to 131073), if GPU memory allows.

The script binds the host port to `127.0.0.1`. To reach it from another machine, use Tailscale or an SSH port forward rather than publishing the port on the internet.

Smoke test (a local NVFP4 server should return `billing` in `answers.team.choice`):

```bash
curl --fail-with-body http://127.0.0.1:8000/v1/systemone \
  -H 'Content-Type: application/json' \
  -d '{"model":"nvidia/NVIDIA-Nemotron-3.5-Decision-8B-NVFP4","state":{"ticket":"A customer requests a copy of their invoice."},"questions":{"team":{"type":"choice","instructions":"Which team should handle this request?","criteria":{"billing":"Invoice and payment requests","operations":"Service availability issues"}}}}'
```

Then:

```bash
python3 demo.py --base-url http://127.0.0.1:8000
```

### Hopper or Ampere (BF16)

About 17 GB of weights. Compute capability 8.0+. This is also the checkpoint to fine-tune.

```bash
VARIANT=bf16 ./serve_vllm.sh
```

```bash
docker run --rm --gpus all --shm-size=1g -p 127.0.0.1:8000:8000 \
  vllm/vllm-openai:nemotron-3.5-decision-8b \
  nvidia/NVIDIA-Nemotron-3.5-Decision-8B-BF16 \
  --host 0.0.0.0 --port 8000 --dtype bfloat16 \
  --max-model-len 32768 --max-num-batched-tokens 32768
```

```bash
python3 demo.py --base-url http://127.0.0.1:8000 \
  --model nvidia/NVIDIA-Nemotron-3.5-Decision-8B-BF16
```

### NVIDIA hosted API

```bash
curl https://integrate.api.nvidia.com/v1/systemone \
  -H "Authorization: Bearer $NVIDIA_API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"model":"nvidia/nemotron-3.5-decision-8b","state":"The service is down.","questions":{"urgent":{"type":"noul","instructions":"Does the ticket need urgent attention?"}}}'
```

```bash
export NVIDIA_API_KEY
python3 demo.py --nvidia
```

### Other runtimes

**Transformers** (BF16, `transformers` >= 5.23.0). This is a decision pipeline, not text generation.

```python
import json, torch
from transformers import pipeline

decide = pipeline(
    "decision",
    model="nvidia/NVIDIA-Nemotron-3.5-Decision-8B-BF16",
    trust_remote_code=True, device=0, dtype=torch.bfloat16,
)
answers = decide({
    "state": {"ticket": "The service is down."},
    "questions": {
        "urgent": {"type": "noul", "instructions": "Does the ticket need urgent attention?"},
    },
})
print(json.dumps(answers, indent=2))
```

**Transformers serve** exposes the same `/v1/systemone` endpoint:

```bash
pip install "transformers[serving]==5.23.0"
transformers serve nvidia/NVIDIA-Nemotron-3.5-Decision-8B-BF16 \
  --trust-remote-code --device cuda:0 --dtype bfloat16 --host 127.0.0.1 --port 8000
```

**SGLang** (NVFP4) serves `/v1/systemone` and `/v1/decisions`:

```bash
docker run --rm --gpus all --shm-size=1g -p 127.0.0.1:30000:30000 \
  lmsysorg/sglang:nightly-dev-cu13-20261215-2e64d25d \
  sglang serve \
  --model-path nvidia/NVIDIA-Nemotron-3.5-Decision-8B-NVFP4 \
  --host 0.0.0.0 --port 30000 \
  --context-length 32768 --max-prefill-tokens 32768

python3 demo.py --base-url http://127.0.0.1:30000
```

## The idea in a bit more detail

Question types:

- **choice** — pick one option. `criteria` is a dict of name → description, up to 256 options.
- **noul** — yes/no. Returns P(true) in `.noul`. Optional `criteria` of `{"true": "...", "false": "..."}`.
- **score** — an ordered rubric. `criteria` is a list of levels. Returns the expected zero-based level in `.score`.

Every answer also has `probabilities` and `confidence`. Confidence is **not** a calibrated probability of being correct. Tune thresholds on your own data.

Two attention layouts:

- `state_sees_own_question` (default, **accuracy mode**): each question gets its own read with the state.
- `state_sees_no_questions` (**throughput mode**): the state is encoded once and shared. Predictions can change, so compare both.

Other figures from the model cards, for orientation while you read the lab:

- 8.49B parameters, a Ministral 3 dense Transformer with bidirectional attention, built from Nemotron-Labs-Diffusion-8B
- 131,072 tokens per read
- Up to 256 options per choice or score question, and 512 questions per request
- About 18 ms median per decision on one RTX PRO 6000 (Decision Index, as reported by NVIDIA)
- Licence for the weights: OpenMDW 1.1

NVIDIA’s card says the model can feed into guardrails but does not replace dedicated safety models.

## Files

| File | What it is |
| --- | --- |
| `web/index.html` | The lab. Static HTML, CSS, and JS. Simulated mode works with no proxy. |
| `web/app.js` | Scenarios, policy rules, connection panel, snippet builder. |
| `web/styles.css` | Layout. |
| `web_server.py` | Serves `web/` and proxies `POST /api/systemone`. Standard library only. |
| `demo.py` | Runs `scenarios.json` against `/v1/systemone` and prints a policy decision. |
| `scenarios.json` | Five requests plus simulated `mock_answers` for `--mock`. |
| `serve_vllm.sh` | vLLM Docker command from the model card, with the options above. |
| `Dockerfile` | Image for the lab and proxy. Listens on `0.0.0.0:8080` as uid 10001. |
| `docker-compose.yml` | `docker compose up --build`, with `host.docker.internal`. |
| `k8s/manifest.yaml` | Deployment and LoadBalancer Service for Docker Desktop Kubernetes. |

## Make it yours

Add a scenario to `scenarios.json`: an `id`, `title`, `pattern`, `state`, `questions`, and `policy`. Leave out `mock_answers` if you only run it live. The policy keys `demo.py` understands are `min_confidence`, `allow_if_noul_at_least`, `block_if_noul_at_least`, `block_if_noul_below`, `force_local_if_noul_at_least`, `page_on_call_if_noul_at_least`, and `otherwise`.

To change the web lab, edit the `SCENARIOS` array in `web/app.js`. Each entry has `base` and `alt` variants and a `policy(answers, threshold)` function. Keep simulated answers labelled as simulated.

When the base model is not enough, post-train on your own labelled decisions. Start from the BF16 checkpoint with the NeMo AutoModel recipe, then quantize to NVFP4 to deploy: https://docs.nvidia.com/nemo/automodel/recipes-e2e-examples/nemotron-3-5-decision

## Why there is no OpenAI client

The model has no chat or completions endpoint. vLLM, SGLang, Transformers serve, and the NVIDIA API catalog all serve it on `POST /v1/systemone` (SGLang also offers `/v1/decisions`). `demo.py` posts JSON with `urllib`.

## Check the kit

```bash
python3 demo.py --mock
bash -n serve_vllm.sh
python3 web_server.py
```

## Licence

Demo code in this repository is Apache-2.0 (`LICENSE`). Model weights are not included. They are published separately under OpenMDW 1.1.
