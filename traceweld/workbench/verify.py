"""Only typed propositions cross this boundary. Rebuild observations and competing sets."""

from traceweld.research.contracts import digest

from .contracts import (
    KINDS,
    AbstentionRecord,
    AcceptedClaim,
    Capture,
    EvidenceBinding,
    Hypothesis,
    Report,
    UnresolvedHypothesis,
)
from .measure import GUIDE, Analysis, measure, segment


def rank(a: Analysis) -> tuple[Hypothesis, ...]:
    proposals = []
    by = {d.task: d for d in a.features}
    for e in a.episodes:
        for k in KINDS:
            hits = [by[t] for t in e.members if by[t].excess.get(k, 0) >= 100]
            if hits:
                proposals.append(
                    (
                        sum(x.excess[k] for x in hits),
                        Hypothesis(episode=e.key, mechanism=k, refs=tuple(x.task for x in hits)),
                    )
                )
    return tuple(p for _, p in sorted(proposals, key=lambda x: -x[0]))


def verify(snapshot: Capture, proposals: tuple[Hypothesis, ...]) -> Report:
    if len(proposals) > 96:
        raise ValueError("Excessive proposals")
    proposals = tuple(Hypothesis.model_validate(p.model_dump()) for p in proposals)
    c = Capture.model_validate_json(snapshot.model_dump_json())
    a = measure(c)
    segment(a, c)
    rows = {r.ref: r for r in c.window.records}
    by = {d.task: d for d in a.features}
    episodes = {e.key: e for e in a.episodes}
    if len({(p.episode, p.mechanism) for p in proposals}) != len(proposals):
        raise ValueError("Duplicate or excessive proposal")
    proposed = {(p.episode, p.mechanism): p for p in proposals}
    for p in proposals:
        if (
            p.episode not in episodes
            or not set(p.refs) <= set(episodes[p.episode].members)
            or len(set(p.refs)) != len(p.refs)
        ):
            raise ValueError("Invalid evidence scope")
    issues = set(a.issues)
    contrary = tuple(sorted(set().union(*a.issues.values()))) if a.issues else ()
    bindings: list[tuple[Hypothesis, EvidenceBinding]] = []
    residual = {d.task for d in a.features if d.symptom}
    for e in a.episodes:
        hits = {t: {k for k in KINDS if by[t].excess.get(k, 0) >= 150} for t in e.members}
        certified = set()
        for k in KINDS:
            refs = tuple(t for t in e.members if k in hits[t])
            proposal = proposed.get((e.key, k))
            if not refs and not proposal:
                continue
            missing = []
            if not proposal or set(proposal.refs) != set(refs):
                missing.append("MISSING_PROPOSAL" if not proposal else "CONFLICTING_EVIDENCE")
            witnesses = tuple(
                t
                for t in refs
                if len(hits[t]) == 1
                and by[t].elapsed_ms - by[t].normal_ms >= 150
                and all(v <= 10 for kind, v in by[t].excess.items() if kind != k)
            )
            if len({rows[t].trace for t in witnesses}) < 2:
                missing.append("AMBIGUOUS_MECHANISM")
            if not missing:
                certified.add(k)
            issues.update(missing)
            if proposal:
                support = []
                for t in refs:
                    support.extend([t, by[t].ingress])
                    if (owner := c.receipts[t].holder) and owner in rows:
                        support.append(owner)
                    for b in by[t].baseline:
                        support.extend([b, rows[b].parent or ""])
                bindings.append(
                    (
                        proposal,
                        EvidenceBinding(
                            witnesses=witnesses,
                            support=tuple(dict.fromkeys(support)),
                            contrary=contrary,
                            missing=tuple(sorted(set(missing) | set(a.issues))),
                        ),
                    )
                )
        for t, members in hits.items():
            if members and members <= certified and t not in contrary:
                residual.discard(t)
    if residual:
        issues.add("UNEXPLAINED_SYMPTOMS")
    if not a.episodes and not issues:
        issues.add("NO_MATERIAL_SYMPTOM")
    claims = tuple(
        AcceptedClaim(
            episode=p.episode, operation=episodes[p.episode].operation, mechanism=p.mechanism, evidence=b
        )
        for p, b in bindings
        if not issues
    )
    unresolved = tuple(UnresolvedHypothesis(proposal=p, evidence=b) for p, b in bindings if issues)
    codes = tuple(sorted(issues))
    return Report(
        snapshot=digest(c),
        features=tuple(a.features),
        episodes=tuple(a.episodes),
        proposals=proposals,
        accepted=claims,
        unresolved=unresolved,
        complete=not any(
            k in a.issues
            for k in ("MISSING_TELEMETRY", "CONFLICTING_EVIDENCE", "INCOMPLETE_STREAM_CONTINUITY")
        ),
        contradictions=contrary,
        abstention=AbstentionRecord(
            codes=codes, residual=tuple(sorted(residual)), next_measurement=tuple(GUIDE[k] for k in codes)
        )
        if issues
        else None,
    )


def analyze(c: Capture) -> Report:
    a = measure(c)
    segment(a, c)
    return verify(c, rank(a))
