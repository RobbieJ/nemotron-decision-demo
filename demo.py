#!/usr/bin/env python3
"""Nemotron 3.5 Decision learning demo.

Sends agentic decision scenarios to NVIDIA Nemotron 3.5 Decision (8B) over its
/v1/systemone decision endpoint and turns the returned probabilities into agent
actions (allow / block / escalate / route).

Why not the OpenAI chat client? Nemotron 3.5 Decision does not generate text.
vLLM, SGLang, Transformers serve and the NVIDIA API catalog all expose it on
POST /v1/systemone with {model, state, questions}, and it returns
{model, answers, usage}. This script uses only the Python standard library.

Examples:
  python3 demo.py --mock                      # simulated answers, no GPU needed
  python3 demo.py --mock --scenario action_gate --show-request
  python3 demo.py                             # local vLLM on http://127.0.0.1:8000
  python3 demo.py --base-url http://spark.local:8000
  python3 demo.py --layout state_sees_no_questions   # throughput mode
  NVIDIA_API_KEY=... python3 demo.py --nvidia         # hosted NVIDIA API catalog
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HF_NVFP4 = "nvidia/NVIDIA-Nemotron-3.5-Decision-8B-NVFP4"  # Blackwell (DGX Spark, RTX PRO 6000, B200)
HF_BF16 = "nvidia/NVIDIA-Nemotron-3.5-Decision-8B-BF16"    # Ampere/Hopper, fine-tuning, Transformers
NVIDIA_API_URL = "https://integrate.api.nvidia.com"
NVIDIA_API_MODEL = "nvidia/nemotron-3.5-decision-8b"

HERE = Path(__file__).resolve().parent


def build_request(scn, model, layout=None):
    body = {"model": model, "state": scn["state"], "questions": scn["questions"]}
    if layout:
        body["read_kwargs"] = {"decision_attention_layout": layout}
    return body


def call_endpoint(base_url, body, api_key=None, timeout=60):
    url = base_url.rstrip("/") + "/v1/systemone"
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        raise SystemExit("HTTP %s from %s: %s" % (e.code, url, e.read().decode()[:500]))
    except urllib.error.URLError as e:
        raise SystemExit("Could not reach %s (%s). Is the server up? Try --mock." % (url, e.reason))
    return data, (time.perf_counter() - t0) * 1000


def p_true(ans):
    """Probability of 'true' for a noul answer, tolerant of field shapes."""
    v = ans.get("noul")
    if isinstance(v, (int, float)):
        return float(v)
    probs = ans.get("probabilities") or {}
    if isinstance(probs, dict) and "true" in probs:
        return float(probs["true"])
    return None


def describe(qname, q, ans):
    t = q.get("type")
    conf = ans.get("confidence")
    cs = "" if conf is None else "  (confidence %.2f, not calibrated)" % conf
    if t == "choice":
        probs = ans.get("probabilities") or {}
        ranked = sorted(probs.items(), key=lambda kv: -kv[1]) if isinstance(probs, dict) else []
        dist = ", ".join("%s %.2f" % kv for kv in ranked)
        return "%-24s choice -> %s%s\n%26s[%s]" % (qname, ans.get("choice"), cs, "", dist)
    if t == "noul":
        p = p_true(ans)
        return "%-24s noul   -> P(true) = %s%s" % (qname, "?" if p is None else "%.2f" % p, cs)
    if t == "score":
        legend = ans.get("legend") or q.get("criteria") or []
        s = ans.get("score")
        label = ""
        if isinstance(s, (int, float)) and legend:
            label = " ~ '%s'" % legend[min(len(legend) - 1, max(0, round(s)))]
        return "%-24s score  -> %.2f%s%s" % (qname, s if isinstance(s, (int, float)) else float("nan"), label, cs)
    return "%-24s %s" % (qname, json.dumps(ans))


def apply_policy(scn, answers):
    """Turn probabilities into an agent action. This is YOUR code, not the model."""
    pol = scn.get("policy", {})
    out = []
    if "min_confidence" in pol:
        for name, a in answers.items():
            if a.get("choice") is not None:
                c = a.get("confidence", 0)
                if c < pol["min_confidence"]:
                    out.append("ESCALATE: %s confidence %.2f < %.2f -> %s" % (name, c, pol["min_confidence"], pol["low_confidence_action"]))
                else:
                    out.append("ACT: call tool '%s'" % a["choice"])
    for key, verdict in (("allow_if_noul_at_least", "ALLOW"), ("block_if_noul_at_least", "BLOCK"),
                         ("force_local_if_noul_at_least", "FORCE LOCAL ROUTE"),
                         ("page_on_call_if_noul_at_least", "PAGE ON-CALL")):
        for name, thr in pol.get(key, {}).items():
            p = p_true(answers.get(name, {}))
            if p is not None and p >= thr:
                out.append("%s: P(%s)=%.2f >= %.2f" % (verdict, name, p, thr))
    for name, thr in pol.get("block_if_noul_below", {}).items():
        p = p_true(answers.get(name, {}))
        if p is not None and p < thr:
            out.append("BLOCK: P(%s)=%.2f < %.2f" % (name, p, thr))
    if "route" in answers and not any(o.startswith("FORCE LOCAL") for o in out):
        out.append("ROUTE: %s" % answers["route"].get("choice"))
    elif "route" in answers:
        out.append("ROUTE: override '%s' -> keep on local GPU because personal data detected" % answers["route"].get("choice"))
    if not out and "otherwise" in pol:
        out.append("DEFAULT: " + pol["otherwise"])
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mock", action="store_true", help="use SIMULATED answers from scenarios.json (no server)")
    ap.add_argument("--base-url", default=os.environ.get("DECISION_BASE_URL", "http://127.0.0.1:8000"))
    ap.add_argument("--model", default=os.environ.get("DECISION_MODEL", HF_NVFP4),
                    help="served model name (default: %s)" % HF_NVFP4)
    ap.add_argument("--nvidia", action="store_true", help="use the hosted NVIDIA API catalog (needs NVIDIA_API_KEY)")
    ap.add_argument("--layout", choices=["state_sees_own_question", "state_sees_no_questions"],
                    help="attention layout: accuracy mode (default) or throughput mode")
    ap.add_argument("--scenario", help="run one scenario id")
    ap.add_argument("--scenarios", default=str(HERE / "scenarios.json"))
    ap.add_argument("--show-request", action="store_true", help="print the exact JSON request body")
    args = ap.parse_args()

    scns = json.loads(Path(args.scenarios).read_text())["scenarios"]
    if args.scenario:
        scns = [s for s in scns if s["id"] == args.scenario]
        if not scns:
            raise SystemExit("unknown scenario id")

    base_url, model, key = args.base_url, args.model, None
    if args.nvidia:
        key = os.environ.get("NVIDIA_API_KEY")
        if not key and not args.mock:
            raise SystemExit("Set NVIDIA_API_KEY to use --nvidia")
        base_url, model = NVIDIA_API_URL, NVIDIA_API_MODEL

    mode = "MOCK (simulated answers - not real model output)" if args.mock else "LIVE %s/v1/systemone" % base_url.rstrip("/")
    print("Nemotron 3.5 Decision demo | %s | model=%s | layout=%s\n" % (mode, model, args.layout or "checkpoint default (accuracy)"))

    total_ms = 0.0
    for scn in scns:
        body = build_request(scn, model, args.layout)
        print("=" * 78)
        print("[%s] %s  -  %s" % (scn["id"], scn["title"], scn["pattern"]))
        if args.show_request:
            print("POST /v1/systemone\n" + json.dumps(body, indent=2))
        if args.mock:
            data, ms = {"model": model, "answers": scn["mock_answers"], "usage": {"simulated": True}}, 0.0
        else:
            data, ms = call_endpoint(base_url, body, key)
            total_ms += ms
        answers = data.get("answers", {})
        missing = [q for q in scn["questions"] if q not in answers]
        if missing:
            print("WARNING: missing answers for %s" % missing)
        for qname, q in scn["questions"].items():
            if qname in answers:
                print("  " + describe(qname, q, answers[qname]))
        for line in apply_policy(scn, answers):
            print("  -> " + line)
        if not args.mock:
            print("  round trip %.0f ms | usage %s" % (ms, json.dumps(data.get("usage"))))
    print("=" * 78)
    if args.mock:
        print("Done: %d scenarios (simulated). Point at a live server to see real probabilities." % len(scns))
    else:
        print("Done: %d scenarios, %.0f ms total round trip." % (len(scns), total_ms))
    return 0


if __name__ == "__main__":
    sys.exit(main())
