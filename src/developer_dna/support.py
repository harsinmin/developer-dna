"""Local advisory triage. User descriptions are data, never executable actions."""
import re

RULES = {
    "certificate": (r"certificate.verify.failed|certificate verification|证书验证|证书过期",
                    ["Check the certificate chain, expiry and configured trust store.",
                     "Keep verification enabled and escalate trust changes."]),
    "timeout": (r"\btime[ -]?outs?\b|timed out|超时",
                ["Identify connect versus read timeout and compare upstream latency.",
                 "Check recent deployments and request volume before considering retries."]),
    "connection": (r"connection (?:failures?|refused|reset)|连接失败|拒绝连接",
                   ["Check service health, DNS and recent endpoint changes."]),
    "availability": (r"\b(?:502|503|504)\b|service unavailable|服务不可用|服务中断",
                     ["Check affected services, dependency health and recent releases."]),
    "data_loss": (r"data loss|lost records|数据丢失|数据损坏",
                  ["Preserve evidence and alert the data owner immediately."]),
}
DOCS = re.compile(r"\b(?:docs?|documentation|documenting)\b|文档", re.I)


def triage(issue, incidents=None, severity="unknown"):
    if not isinstance(issue, str) or not issue.strip() or len(issue) > 16000:
        raise ValueError("Supply a nonempty issue of at most 16000 characters")
    if severity not in ("unknown", "low", "high", "critical"):
        raise ValueError("Unsupported severity")
    hits = [k for k, (pattern, _) in RULES.items() if re.search(pattern, issue, re.I)]
    urgent = severity in ("high", "critical") or bool({"availability", "data_loss"} & set(hits))
    if DOCS.search(issue) and not urgent and "certificate" not in hits:
        hits = ["documentation"]
    route = "escalate" if urgent else "investigate" if hits else "needs_context"
    checks = []
    for key in hits:
        if key == "documentation":
            checks.append("Compare the documented behavior with the API contract and examples.")
        else:
            checks.extend(RULES[key][1])
    return dict(mode="advisory", route=route, categories=hits, checks=checks,
                questions=["Which version and environment?", "What changed and who is affected?"],
                history=incidents or [], actions_executed=0,
                warning="Keyword matches and historical notes require human review.")


def advise(store, rid, issue, constraints, severity):
    from .context import retrieve
    report = triage(issue, severity=severity)
    query = " ".join([issue, *report["categories"]])
    if re.search(r"\w", query):
        report["history"] = retrieve(store, rid, query, constraints)["matches"]
    return report
