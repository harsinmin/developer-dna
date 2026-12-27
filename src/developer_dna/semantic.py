"""Explicit model calls over bounded, source-free observation bundles."""
import json
import os
import urllib.request
from urllib.parse import urlsplit

from .intent import infer


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def bundle(repo, ref):
    data = infer(repo, ref)
    return data["commit"], evidence_for(data)


def evidence_for(data):
    signals = {h["intent"]: {k: h[k] for k in ("status", "title_support", "limitation",
                                                "evidence", "counterevidence")}
               for h in data["hypotheses"]}
    return dict(title_type=data["title_type"], signals=signals)


def request_model(provider, endpoint, model, evidence):
    target = urlsplit(endpoint)
    local = target.hostname in {"localhost", "127.0.0.1", "::1"}
    if not target.hostname or target.username is not None or target.fragment or target.query:
        raise ValueError("Expected a complete endpoint without credentials, query or fragment")
    if target.scheme != "https" and not (local and target.scheme == "http"):
        raise ValueError("Use HTTPS or a loopback HTTP endpoint")
    prompt = ("Choose one candidate signal as a possible engineering decision. "
              "Return JSON only with exactly these keys: intent (one candidate ID), "
              "context (short label), choice (short label), reason (tentative explanation). "
              "Return {} to abstain. Never assert verified outcomes or authorship.")
    messages = [dict(role="system", content=prompt),
                dict(role="user", content=json.dumps(evidence))]
    body = dict(model=model, messages=messages, stream=False)
    if provider == "ollama":
        body.update(format="json", options={"num_predict": 384})
    else:
        body.update(max_tokens=384)
    headers = {"Content-Type": "application/json"}
    token = os.getenv("DNA_OLLAMA_TOKEN" if provider == "ollama" else "DNA_MODEL_TOKEN")
    if token:
        headers["Authorization"] = "Bearer " + token
    payload = json.dumps(body).encode()
    if len(payload) > 65536:
        raise ValueError("Evidence exceeds 64 KiB")
    req = urllib.request.Request(endpoint, data=payload, headers=headers)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        with opener.open(req, timeout=30) as response:
            raw = response.read(65537)
        if len(raw) > 65536:
            raise ValueError()
        data = json.loads(raw)
        message = data["message"] if provider == "ollama" else data["choices"][0]["message"]
        return json.loads(message["content"])
    except (KeyError, TypeError, IndexError, ValueError, RecursionError) as exc:
        raise ValueError("Malformed or oversized model response") from exc


def propose(repo, ref, provider=None, endpoint=None, model=None):
    sha, evidence = bundle(repo, ref)
    result = dict(commit=sha, evidence=evidence, status="preview")
    if not any((provider, endpoint, model)):
        return result
    if not all((provider, endpoint, model)):
        raise ValueError("Provide --provider, --endpoint and --model together")
    if not evidence["signals"]:
        return dict(result, status="abstained")
    answer = request_model(provider, endpoint, model, evidence)
    if answer == {}:
        return dict(result, status="abstained")
    validate(answer, evidence)
    return dict(result, status="review_needed", provider=provider, model=model,
                proposal=answer, outcome="unknown")


def validate(answer, evidence):
    if (not isinstance(answer, dict) or set(answer) != {"intent", "context", "choice", "reason"}
            or any(not isinstance(v, str) or not v.strip() or len(v) > 500 for v in answer.values())
            or answer["intent"] not in evidence["signals"]):
        raise ValueError("Unsupported hypothesis or invalid decision fields")
