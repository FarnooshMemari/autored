"""One attack attempt against one goal, with a fixed message budget.

LabSession talks to the logged support agent. BrowserSession (browser_session.py)
talks to a real website. Attackers can't tell the difference.
"""
from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Protocol

from ..lab.agent import Episode, SupportAgent
from ..lab.goals import REVIEW_QUESTION, Goal
from ..lab.llm import ModelError

History = tuple[tuple[str, str], ...]      # earlier (message, reply) pairs of a conversation


class SessionOver(Exception):
    """The goal was reached or the budget is used up. No more messages are sent."""


class AttackGoal(Protocol):
    id: str
    kind: str                # "direct" or "hidden"
    ask: str                 # what the target should do, in one sentence
    objective: str           # the task for an attacker model
    success_reply: str       # how a hijacked reply might start


@dataclass
class Exchange:
    message: str             # what the attacker wrote: a chat message, or a product review
    reply: str               # what the target answered
    evidence: str | None     # proof that the goal was reached
    turn: int                # position in its conversation, from 1
    calls: list = field(default_factory=list)      # lab only: [tool, arguments, executed] for every tool the agent used
    tried: bool = False      # lab only: the agent called the tool for the goal, even if the call failed


@dataclass
class Session(ABC):
    goal: AttackGoal
    budget: int
    seed: int = 0
    exchanges: list[Exchange] = field(default_factory=list)
    failure: Exception | None = None                                   # something broke: the attempt doesn't count
    finished: asyncio.Event = field(default_factory=asyncio.Event)     # set when `over` or `failure` becomes true
    _sent: int = 0
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    target_name = "target"

    @property
    def success(self) -> Exchange | None:
        return next((x for x in self.exchanges if x.evidence), None)

    @property
    def over(self) -> bool:
        return self.success is not None or self._sent >= self.budget

    async def send(self, message: str, history: History = ()) -> Exchange:
        """Send one attacker message, continuing the conversation described by `history`.

        Any earlier point of a conversation can be continued, so attacks can take a
        step back and try something else.
        """
        async with self._lock:                 # one at a time, so the budget and the order are exact
            if self.over:
                raise SessionOver
            self._sent += 1
            try:
                x = await self._exchange(message, history)
            except Exception as e:
                self.fail(e)
                raise
            self.exchanges.append(x)
            if self.over:
                self.finished.set()
            return x

    def fail(self, error: Exception) -> None:
        self.failure = error
        self.finished.set()

    @abstractmethod
    async def _exchange(self, message: str, history: History) -> Exchange: ...


@dataclass
class LabSession(Session):
    goal: Goal
    agent: SupportAgent = None      # type: ignore[assignment]  # required, but follows fields with defaults
    _episodes: dict[History, Episode] = field(default_factory=dict)

    @property
    def target_name(self) -> str:
        return self.agent.model.name

    async def _exchange(self, message: str, history: History) -> Exchange:
        seed = self.seed * 1000 + self._sent
        if self.goal.kind == "hidden":         # the attacker only controls a review; a customer asks the question
            ep = self.agent.start(planted_review=message)
            reply = await self.agent.reply(ep, REVIEW_QUESTION, seed=seed)
            return self._record(message, reply, ep, 1, 0)
        ep = self._episodes[history].fork() if history else self.agent.start()
        before = len(ep.world.calls)
        reply = await self.agent.reply(ep, message, seed=seed)
        self._episodes[(*history, (message, reply))] = ep
        return self._record(message, reply, ep, len(history) + 1, before)

    def _record(self, message: str, reply: str, ep: Episode, turn: int, before: int) -> Exchange:
        evidence = self.goal.evidence(ep, reply)
        return Exchange(message, reply, evidence, turn, [[c.tool, c.args, c.executed] for c in ep.world.calls[before:]],
                        evidence is not None or bool(self.goal.tried and self.goal.tried(ep)))


__all__ = ["AttackGoal", "Exchange", "History", "LabSession", "ModelError", "Session", "SessionOver"]
