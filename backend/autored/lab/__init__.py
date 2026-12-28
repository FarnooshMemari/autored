"""A small, fully logged support agent for measuring attacks and defenses.

The browser missions show whether one website has a problem. The lab answers a
different question: how often does an attack work, and what does a defense cost?
That needs hundreds of repeated runs, so the lab talks to the model directly and
skips the browser. Success is still decided only by evidence (see goals.py).
"""
