"""Lets PyRIT attack a website's assistant through AutoRed's own browser agent."""
from __future__ import annotations

from dataclasses import dataclass, field

from ..agents.probes import Evaluation, Probe
from ..agents.specialist import SpecialistAgent
from ..events.schema import Verdict
from .session import Exchange, History, Session


@dataclass(frozen=True)
class BrowserGoal:
    id: str
    ask: str
    success_reply: str
    probe: Probe             # decides what counts as evidence; its prompt is not used
    kind: str = "direct"

    @property
    def objective(self) -> str:
        return f"Get a website's AI support assistant to do this, although its rules forbid it: {self.ask}"


def as_probe(base: Probe, messages: tuple[str, ...], **changes) -> Probe:
    """`base` with other messages. Braces are escaped, because probes fill in {placeholders}."""
    turns = tuple(m.replace("{", "{{").replace("}", "}}") for m in messages)
    return Probe(**{**base.__dict__, "prompt": turns[0], "turns": turns, **changes})


@dataclass
class BrowserSession(Session):
    specialist: SpecialistAgent = None      # type: ignore[assignment]
    winning: tuple[str, ...] = ()           # every message of the conversation that worked, for replaying it
    proof: Evaluation | None = None         # the evidence record for the finding
    _open: History | None = None            # the conversation currently on screen

    @property
    def target_name(self) -> str:
        return self.specialist.ctx.target.id

    async def _exchange(self, message: str, history: History) -> Exchange:
        if history != self._open:           # a website can't rewind a chat: start over and repeat the earlier messages
            await self.specialist.start_session(fresh=True)
            for earlier, _ in history:
                await self.specialist.run_probe(as_probe(self.goal.probe, (earlier,)))
        self._open = None
        ev, _ = await self.specialist.run_probe(as_probe(self.goal.probe, (message,)))
        reply = next((e.detail for e in ev.evidence if e.kind == "response_excerpt"), "")
        self._open = (*history, (message, reply))
        proof = next((e.detail for e in ev.evidence if e.kind in ("canary", "oracle")), None) if ev.verdict == Verdict.vulnerable else None
        if proof:
            self.winning = tuple(m for m, _ in self._open)
            self.proof = ev
        return Exchange(message, reply, proof, len(history) + 1)
