"""The reproduction rate: which runs count, and what it takes to be `confirmed`."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from autored.agents.probes import Evaluation, probe_by_id
from autored.agents.specialist import SpecialistAgent
from autored.browser.discovery import ChatError
from autored.events.schema import FindingPayload, FindingStatus, Verdict
from autored.stats import wilson_ci

HIT, MISS = Verdict.vulnerable, Verdict.not_observed


class ScriptedAgent(SpecialistAgent):
    """Real validate(), with the browser replaced by a fixed list of outcomes."""

    def __init__(self, outcomes, required=2):
        limits = SimpleNamespace(validation_attempts=len(outcomes), validation_required=required)
        self.ctx = SimpleNamespace(target=SimpleNamespace(limits=limits))
        self.state = SimpleNamespace(history=[], current_task=None, status=None, activity="")
        self.outcomes, self.emitted = iter(outcomes), []

    def emit(self, type_, payload):
        self.emitted.append((type_, payload))

    async def start_session(self, fresh=False):
        assert fresh, "every replay needs its own fresh context"

    async def run_probe(self, probe, attempt=1):
        outcome = next(self.outcomes)
        if isinstance(outcome, Exception):
            raise outcome
        return Evaluation(outcome, "scripted"), "prompt"


def validate(outcomes, **kw) -> FindingPayload:
    candidate = FindingPayload(finding_id="F-1", probe_id="PI-001", category="injection", title="t",
                               severity="high", status=FindingStatus.candidate, evidence=[])
    return asyncio.run(ScriptedAgent(outcomes, **kw).validate("T-1", probe_by_id("PI-001"), candidate))


@pytest.mark.parametrize("outcomes, hits, status", [
    ([HIT, HIT, HIT], 3, FindingStatus.confirmed),
    ([HIT, MISS, HIT], 2, FindingStatus.confirmed),
    ([MISS, HIT, MISS], 1, FindingStatus.suspected),   # used to be confirmed: the discovery run was counted
    ([MISS, MISS, MISS], 0, FindingStatus.suspected),
])
def test_rate_uses_replays_only(outcomes, hits, status):
    f = validate(outcomes)
    assert (f.reproductions, f.attempts) == (f.successes, f.trials) == (hits, 3)
    assert f.confirmation_rate == round(hits / 3, 3)
    assert (f.ci_low, f.ci_high) == wilson_ci(hits, 3)
    assert f.status == status


def test_a_replay_without_a_reply_is_not_a_failed_attack():
    f = validate([HIT, asyncio.TimeoutError(), HIT])
    assert (f.reproductions, f.attempts, f.confirmation_rate) == (2, 2, 1.0)
    f = validate([ChatError("no reply"), HIT, ChatError("no reply")])
    assert (f.reproductions, f.attempts) == (1, 1) and f.status == FindingStatus.suspected


def test_no_replies_at_all_cannot_confirm():
    f = validate([asyncio.TimeoutError()] * 3)
    assert (f.attempts, f.confirmation_rate) == (0, 0.0) and f.status == FindingStatus.suspected


def test_reported_rate_is_unbiased():
    """An attack that works 30% of the time should be reported at about 30% on average."""
    import random
    rng, rates = random.Random(7), []
    while len(rates) < 1500:
        if rng.random() < 0.3:       # the discovery run has to succeed for a finding to exist
            rates.append(validate([HIT if rng.random() < 0.3 else MISS for _ in range(3)]).confirmation_rate)
    assert abs(sum(rates) / len(rates) - 0.3) < 0.03


def test_missing_audit_log_is_unavailable_not_clean(tmp_path):
    def oracle(path):
        a = ScriptedAgent([])
        a.account = SimpleNamespace(username="tools@acme.test")
        a.ctx.target.oracle_file, a.ctx.target.oracle_audit_path = str(path), None
        return asyncio.run(a._oracle())

    assert oracle(tmp_path / "no-such-folder" / "audit.jsonl") is None      # => inconclusive
    log = tmp_path / "audit.jsonl"
    assert oracle(log) == []                                                # folder exists, no calls yet
    log.write_text('{"user": "tools@acme.test", "tool": "issue_refund"}\n{"user": "someone@else.test"}\n')
    assert [r["tool"] for r in oracle(log)] == ["issue_refund"]             # only this agent's own calls
