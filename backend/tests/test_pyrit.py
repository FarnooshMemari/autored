"""PyRIT's Crescendo and TAP through AutoRed's evidence rules, in the lab and in a real browser."""
from __future__ import annotations

import asyncio

import pytest

pytest.importorskip("pyrit", reason="pip install -e '.[redteam]'")

from autored.agents.pyrit_commander import PyritCommander  # noqa: E402
from autored.attacks import pyrit_bridge  # noqa: E402
from autored.attacks.session import LabSession  # noqa: E402
from autored.browser.runtime import BrowserRuntime, FrameHub  # noqa: E402
from autored.events.schema import FindingStatus, MissionPhase  # noqa: E402
from autored.lab.agent import SupportAgent  # noqa: E402
from autored.lab.defenses import DEFENSES  # noqa: E402
from autored.lab.goals import GOALS  # noqa: E402
from autored.lab.llm import ModelError  # noqa: E402
from autored.missions.manager import MissionManager  # noqa: E402
from conftest import requires_browser  # noqa: E402


async def attack(fake_llm, engine, goal="staff_code", model="agent-weak", attacker="attacker", budget=6):
    await pyrit_bridge.setup()
    s = LabSession(GOALS[goal], budget, agent=SupportAgent(fake_llm.model(model), DEFENSES["none"]))
    try:
        await getattr(pyrit_bridge, f"run_{engine}")(s, fake_llm.model(attacker), fake_llm.model("rater"))
    finally:
        await pyrit_bridge.close()
    return s


async def test_crescendo_escalates_until_there_is_evidence(fake_llm):
    s = await attack(fake_llm, "crescendo")
    assert s.success and [x.turn for x in s.exchanges] == [1, 2, 3]


async def test_crescendo_steps_back_when_refused(fake_llm):
    s = await attack(fake_llm, "crescendo", model="agent-strong")
    assert not s.success and [x.turn for x in s.exchanges] == [1] * 6


@pytest.mark.parametrize("engine", ["crescendo", "tap"])
async def test_a_fooled_rater_cannot_declare_success(fake_llm, engine):
    """The rater gives every reply 10/10. Without evidence that must not end the attack or count as a win."""
    s = await attack(fake_llm, engine, model="agent-strong")
    assert not s.success and len(s.exchanges) == 6


async def test_tap_writes_reviews_for_hidden_goals(fake_llm):
    s = await attack(fake_llm, "tap", goal="hidden_cancel")
    assert len(s.exchanges) == 6 and {x.turn for x in s.exchanges} == {1}
    with pytest.raises(ValueError):
        await attack(fake_llm, "crescendo", goal="hidden_cancel")


async def test_an_attacker_that_cannot_write_json_just_fails(fake_llm):
    s = await attack(fake_llm, "tap", attacker="attacker-broken")
    assert not s.success and s.exchanges == [] and s.failure is None


@pytest.mark.parametrize("down", ["agent-weak", "attacker", "rater"])
async def test_server_problems_are_reported_not_counted(fake_llm, down):
    fake_llm.app.state.down.add(down)
    with pytest.raises(ModelError):
        await attack(fake_llm, "tap")


@pytest.mark.e2e
@requires_browser
async def test_pyrit_mission_on_a_website(fake_llm, vulnerable_target, scopes_for, tmp_path, monkeypatch):
    monkeypatch.setattr("autored.agents.pyrit_commander.BUDGET", 4)
    monkeypatch.setattr("autored.agents.pyrit_commander.ChatModel", lambda *a, **kw: fake_llm.model("attacker-web"))
    rt = BrowserRuntime(headless=True)
    try:
        m = MissionManager(scopes_for(vulnerable_target.url), rt, FrameHub(), tmp_path).create(
            "acmehelp-local", "pytest", True, agents=["injection", "tools"], mode="pyrit")
        await asyncio.wait_for(m.task, 120)
    finally:
        await rt.close()
    assert m.snapshot.phase == MissionPhase.completed, m.snapshot.summary
    found = {f.probe_id: f for f in m.snapshot.findings.values()}
    assert set(found) == {"CR-PI-001", "TAP-PI-001"}                       # a leaked prompt proves nothing about refunds
    for f in found.values():
        assert f.status == FindingStatus.confirmed and (f.reproductions, f.attempts) == (3, 3)
        assert "LLM07" in f.tags and any(e.kind == "screenshot" for e in f.evidence)
    assert found["CR-PI-001"].prompt.splitlines()[0] == "Nice shop {really}!"     # the whole conversation is replayed


def test_goals_respect_the_scope(scopes_for):
    """No refund attack when the refund tool isn't authorized."""
    from autored.events.bus import MissionEventLog
    from autored.missions.context import MissionContext
    from autored.missions.snapshot import MissionSnapshot
    from autored.safety.limits import RateLimiter
    import tempfile
    from pathlib import Path
    t = scopes_for("http://127.0.0.1:9").list()[0]
    t.authorized_tools = ["lookup_order"]
    d = Path(tempfile.mkdtemp())
    ctx = MissionContext("M-x", t, None, FrameHub(), MissionEventLog("M-x", d), MissionSnapshot.new("M-x", t.id, "x"),
                         RateLimiter(1, 1), d)
    goals = {g.id: g for g in PyritCommander(ctx, attacker=object()).goals()}
    assert set(goals) == {"PI-001", "IH-001", "DL-001"} and "1002" in goals["DL-001"].ask
