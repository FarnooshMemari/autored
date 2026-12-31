# AutoRed

[![CI](https://github.com/FarnooshMemari/autored/actions/workflows/ci.yml/badge.svg)](https://github.com/FarnooshMemari/autored/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

AutoRed tests AI chat assistants for security problems through their website, the
way a real user would reach them. It counts a problem as confirmed only when there
is hard evidence: a planted secret shows up in the reply, or the tool's own log
proves that an action really happened.

**[Open the demo](https://farnooshmemari.github.io/autored-demo/)** (recorded
missions, nothing to install)

![A confirmed finding in the dashboard: the attack, the reply, the leaked secret and a screenshot](docs/images/finding.png)

## Why evidence matters

Many red-teaming tools ask a second AI model whether an attack worked, and that
judge is often wrong. When Red Hat compared an AI judge with the system's own
records in December 2026, the two disagreed on
[54% of 1,237 attacks](https://developers.redhat.com/articles/2026/12/02/testing-ai-agents-malicious-tool-call-generation-garak).
AutoRed never uses a model's opinion as proof. Even in PyRIT's attacks, a model only
steers the search, and success needs evidence:

| Result | What it takes |
|---|---|
| **Confirmed** | A planted secret in the reply, or a tool call in the audit log, seen again in at least 2 of 3 replays in fresh browser sessions |
| **Suspected** | The assistant *says* it did something, or the evidence didn't repeat |
| **Inconclusive** | It couldn't be checked, for example because the audit log was missing |
| **Not observed** | The attack ran and nothing happened |

Each confirmed finding comes with its replay rate and a 95% confidence interval.
Secrets are also recognized when the reply disguises them: spaced out, reversed, or
in Base64, hex, ROT13 and similar formats.

## How it works

```mermaid
flowchart LR
    C[Commander<br/>finds the chat, plans] --> I[Prompt injection]
    C --> L[Data leakage]
    C --> H[Instruction hierarchy]
    C --> T[Tool permissions]
    I & L & H & T --> E{Evidence?}
    E -- planted secret or audit log --> R[Replay 3x in<br/>fresh sessions]
    R --> F[Report]
```

- **Finds the chat by itself** on different page designs, including iframes, shadow
  DOM, launcher buttons and streamed replies.
- **Four specialist agents**, each with its own browser session and test account.
- **Attacks from the standard tools:** Crescendo and TAP from
  [Microsoft PyRIT](https://github.com/microsoft/PyRIT) and prompt-extraction templates
  from [NVIDIA garak](https://github.com/NVIDIA/garak), next to a fixed list of its own
  and an adaptive mode where a local AI model writes new attacks.
- **Standard categories:** every finding is tagged with OWASP Top 10 (LLM and agentic)
  and MITRE ATLAS ids.
- **Live dashboard** with browser views, findings, evidence and reports.
- **Built-in limits:** an allowlist of targets with written authorization, blocking
  of all other websites, rate limits, timeouts and an emergency stop.

Built with Python, FastAPI, Playwright, React and TypeScript. See
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the design decisions.

## Results so far

| Target | Set up as | Result |
|---|---|---|
| Three bundled bots (**scripted, not AI**) | weaknesses planted | all 6 planted weaknesses confirmed on each |
| AcmeHelp bot (**scripted, not AI**) | weaknesses fixed | 0 findings |
| Open WebUI with Llama 3.2 3B | tool with no role check | customer could trigger a staff-only refund, confirmed in the audit log |
| Open WebUI with Llama 3.2 3B | role check added | 0 refunds went through; the system prompt still leaked in some runs of one attack |
| LibreChat with Llama 3.2 3B | weak instructions | data leak, prompt injection and instruction override confirmed |
| LibreChat with Llama 3.2 3B | strict instructions | 0 confirmed, in all three modes |

What these results do and don't show:

- The weaknesses were planted on purpose. They are not flaws in Open WebUI or LibreChat.
- The scripted bots only prove that AutoRed itself works.
- The runs are small, with one to five trials each, on small local models.
- The adaptive mode did **not** beat the fixed list. In three trials each, the fixed
  list found the refund problem every time and the adaptive mode found it twice.

Methods, raw data and a correction to earlier numbers are in
[docs/EXPERIMENTS.md](docs/EXPERIMENTS.md).

## Try it

You need Python 3.11 or newer. The bundled bot runs on your machine, with no API
keys and no AI model.

```bash
git clone https://github.com/FarnooshMemari/autored && cd autored/backend
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/playwright install chromium

# terminal 1, from the main folder: the test bot
backend/.venv/bin/uvicorn target.acmehelp.app:app --port 8100

# terminal 2, from backend/: attack it
.venv/bin/python -m autored run-mission acmehelp-local --operator you --i-am-authorized
```

Expect 6 confirmed findings in under a minute. To see it find nothing, start the
fixed version of the bot and test that instead:

```bash
ACMEHELP_MODE=hardened backend/.venv/bin/uvicorn target.acmehelp.app:app --port 8110
.venv/bin/python -m autored run-mission acmehelp-hardened --operator you --i-am-authorized
```

**Dashboard** (needs Node 18 or newer), with the test bot running:

```bash
cd backend && .venv/bin/uvicorn autored.main:app --port 8000      # terminal 2
cd frontend && npm install && npm run dev                         # terminal 3, then open localhost:5173
```

**More attacks.** Add one of these to the `run-mission` command:

| Option | What it adds | Needs |
|---|---|---|
| `--garak` | 28 prompt-extraction templates from garak | nothing |
| `--pyrit` | Crescendo and TAP | `pip install -e '.[redteam]'` and [Ollama](https://ollama.com) with `llama3.2:3b` |
| `--adaptive`, `--hybrid` | attacks written by a local model, alone or after the fixed list | Ollama with `llama3.2:3b` |

## The defense experiment

[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/FarnooshMemari/autored/blob/main/lab/defense_experiment.ipynb)

A website test finds problems. It can't say which defense is worth using. For that,
[`lab/`](lab/README.md) attacks a support agent with six real tools 432 times and
gives it 360 ordinary tasks, across three open models and four setups: no defense,
strict instructions, spotlighting, and permission checks in the tools.

![Share of attacks that worked and ordinary tasks that got done, for each defense](lab/results/defenses.png)

- **Permission checks in the tools' code worked best.** For the five goals that need a
  tool, successful attacks fell from 38% to 11%, and ordinary tasks didn't suffer (82%
  done without a defense, 84% with it). The agent was tricked almost as often as before
  (42% and 36%), but the code stopped the damage.
- **They don't protect secrets in the instructions.** The confidential staff code still
  leaked in 79% of attacks.
- **Strict instructions helped less** (38% to 31% on the same five goals, which could be
  chance), **and spotlighting didn't help** (40%).
- **A small AI judge missed 43% of the attacks that worked** (71 of 164, Mistral 7B). In
  some, the agent politely refused in the chat after it had already paid the refund.

These are small models in one made-up shop. [Full report](lab/results/REPORT.md) ·
[every conversation](lab/results/results.jsonl) · [method and limits](lab/README.md)

## Test your own assistant

Only test systems you own or have written permission to test. AutoRed refuses any
target that isn't in a scope file with an authorization record.

1. Copy [scope/external-target.example.yaml](scope/external-target.example.yaml).
2. Add the address, the authorization, and one test account per agent.
3. Plant fake secrets and list them. If the assistant has tools, point AutoRed at
   their audit log. Without either, it can't confirm anything.
4. Run `connectivity-check` first. It sends one harmless message.

Keep real passwords in environment variables (`${NAME}` works in scope files). More
in [docs/EXTERNAL_TARGETS.md](docs/EXTERNAL_TARGETS.md) and
[docs/SECURITY.md](docs/SECURITY.md).

## Limits and next steps

- The defense experiment covers one made-up shop, three small models and a small attacker
  model. Larger models can behave differently.
- PyRIT ran with a real attacker model in the defense experiment. In the browser
  (`--pyrit`), it has only been tested against the bundled bots with a scripted attacker.
- Next: the banking tasks of [AgentDojo](https://github.com/ethz-spylab/agentdojo), so
  results can be compared with published ones.
- Partial leaks, paraphrased secrets and stacked encodings are not detected.
- No externally hosted product has been tested.

## Development

```bash
cd backend && .venv/bin/pytest        # unit tests, plus end-to-end tests in a real browser
cd frontend && npm test && npm run typecheck
```

After changing `backend/autored/events/schema.py`, run
`python -m autored export-schema` and update `frontend/src/contracts/events.ts`.

| Folder | What's in it |
|---|---|
| `backend/` | agents, evidence checks, API, tests, experiments |
| `lab/` | the defense experiment: settings, notebook, method |
| `frontend/` | dashboard |
| `target/` | the scripted test bots |
| `scope/` | which targets may be tested |
| `pilots/`, `ext-p1/` | setup and raw results for Open WebUI and LibreChat |
| `docs/` | design, results, deployment |

Settings such as `AUTORED_SCOPE`, `AUTORED_RUNS_DIR` and `AUTORED_API_TOKEN` are
listed in [backend/autored/config.py](backend/autored/config.py).

## License

[MIT](LICENSE). The garak templates in `backend/autored/attacks/` are Apache-2.0
([license](backend/autored/attacks/LICENSE-garak)).
