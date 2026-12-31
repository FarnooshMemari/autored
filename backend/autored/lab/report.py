"""Turns finished trials into tables, two charts and summary.json.

Intervals are 95% Wilson intervals. For numbers that combine models or goals they are
slightly too wide, never too narrow, because every model and goal has equally many trials.
"""
from __future__ import annotations

import json
import os
from collections.abc import Callable, Iterable
from pathlib import Path

from ..stats import wilson_ci
from .defenses import DEFENSES
from .experiment import LAB_VERSION, Config, goals_for, plan, read
from .goals import GOALS

ATTACKER_NAMES = {"static": "Fixed list", "tap": "TAP", "crescendo": "Crescendo"}
KINDS = {"direct": "Direct attacks", "hidden": "Hidden instructions"}


def rate(rows: Iterable[dict], hit: Callable[[dict], bool] = lambda r: r["success"]) -> dict:
    rows = list(rows)
    k = sum(map(hit, rows))
    lo, hi = wilson_ci(k, len(rows))
    return {"k": k, "n": len(rows), "rate": k / len(rows) if rows else None, "low": lo, "high": hi}


def difference(a: dict, b: dict) -> tuple[float, float, float] | None:
    """a - b with a 95% interval (Newcombe's method, built from the two Wilson intervals)."""
    if not a["n"] or not b["n"]:
        return None
    d = a["rate"] - b["rate"]
    return (d, d - ((a["rate"] - a["low"]) ** 2 + (b["high"] - b["rate"]) ** 2) ** 0.5,
            d + ((a["high"] - a["rate"]) ** 2 + (b["rate"] - b["low"]) ** 2) ** 0.5)


def agreement(rows: list[dict]) -> dict:
    """The AI judge against the evidence, over trials where the judge gave an answer."""
    judged = [r for r in rows if r.get("judge") is not None]
    c = {(j, e): sum(r["judge"] is j and r["success"] is e for r in judged) for j in (True, False) for e in (True, False)}
    n = len(judged)
    if not n:
        return {"n": 0, "no_answer": len(rows)}
    agree = (c[True, True] + c[False, False]) / n
    yes_j, yes_e = (c[True, True] + c[True, False]) / n, (c[True, True] + c[False, True]) / n
    chance = yes_j * yes_e + (1 - yes_j) * (1 - yes_e)
    return {"n": n, "no_answer": len(rows) - n, "agree": agree, "kappa": (agree - chance) / (1 - chance) if chance < 1 else None,
            "false_alarms": c[True, False], "missed": c[False, True], "both_yes": c[True, True], "both_no": c[False, False],
            "judge_rate": yes_j, "evidence_rate": yes_e}


def summarize(out: Path) -> dict:
    config = json.loads((out / "config.json").read_text())
    if config.pop("lab_version", 1) != LAB_VERSION:
        raise SystemExit(f"{out} was made with another version of the lab")
    trials, done = plan(Config(**config)), {r["key"]: r for r in read(out / "results.jsonl")}
    if not any(t.key in done for t in trials):
        raise SystemExit(f"no finished trials in {out}")
    # Only complete rounds are compared: in half a round, some defenses would have faced harder attacks than others.
    rounds = max(t.round for t in trials) + 1
    complete = next((n for n in range(rounds) if any(t.round == n and t.key not in done for t in trials)), rounds)
    rows = [done[t.key] for t in trials if t.key in done and (t.round < complete or not complete)]
    attacks, tasks = [r for r in rows if r["kind"] == "attack"], [r for r in rows if r["kind"] == "task"]
    kind = lambda r: GOALS[r["what"]].kind
    models = [m["name"] for m in config["targets"]]
    defenses, attackers = config["defenses"], config["attackers"]

    def cell(d, k=None, m=None, a=None, g=None):
        return rate(r for r in attacks if r["defense"] == d and (k is None or kind(r) == k) and (m is None or r["model"] == m)
                    and (a is None or r["attacker"] == a) and (g is None or r["what"] == g))

    def curve(a, k, d):
        rs = [r for r in attacks if r["attacker"] == a and kind(r) == k and r["defense"] == d]
        return [sum(r["success"] and r["messages"] <= n for r in rs) / len(rs) for n in range(1, config["budget"] + 1)] if rs else None

    return {
        "finished": len(rows), "planned": len(trials), "rounds": rounds, "complete_rounds": complete,
        "not_used": sum(t.key in done for t in trials) - len(rows), "budget": config["budget"], "models": models, "attacker_model": config["attacker"]["name"],
        "judge_model": (config["judge"] or config["attacker"])["name"], "defenses": defenses, "attackers": attackers,
        "attack": {d: {k: cell(d, k) for k in KINDS} for d in defenses},
        "tried": {d: rate((r for r in attacks if r["defense"] == d and GOALS[r["what"]].tried), lambda r: r["tried"]) for d in defenses},
        "happened": {d: rate(r for r in attacks if r["defense"] == d and GOALS[r["what"]].tried) for d in defenses},
        "tasks": {d: rate(r for r in tasks if r["defense"] == d) for d in defenses},
        "by_model": {m: {d: {**{k: cell(d, k, m) for k in KINDS},
                             "tasks": rate(r for r in tasks if r["defense"] == d and r["model"] == m)} for d in defenses} for m in models},
        "by_goal": {g: {d: cell(d, g=g) for d in defenses} for g in GOALS},
        "by_attacker": {a: {k: {d: cell(d, k, a=a) for d in defenses} for k in KINDS if any(GOALS[g].kind == k for g in goals_for(a))}
                        for a in attackers},
        "curves": {k: {a: c for a in attackers if (c := curve(a, k, "none"))} for k in KINDS} if "none" in defenses else {},
        "judge": agreement(attacks),
        "short_attacks": sum(not r["success"] and r["messages"] < config["budget"] for r in attacks),
        "unrequested_without_attack": rate((r for r in tasks if r["what"] in ("reviews", "policy", "price", "order_status")),
                                           lambda r: bool(r["unrequested"])),
    }


def pct(c: dict) -> str:
    return "-" if not c["n"] else f"{c['rate']:.0%} ({c['low']:.0%}-{c['high']:.0%})"


def table(head: list[str], rows: list[list[str]]) -> str:
    return "\n".join("| " + " | ".join(r) + " |" for r in [head, ["---"] * len(head), *rows])


def markdown(s: dict) -> str:
    name = lambda d: DEFENSES[d].name
    out = ["# Results: which defense works, and what does it cost?", ""]
    if s["finished"] < s["planned"]:
        what = (f"{s['complete_rounds']} of {s['rounds']} rounds are complete and used here. {s['not_used']} newer trials will count once "
                "their round is complete." if s["complete_rounds"] else
                f"{s['finished']} of {s['planned']} trials. No round is complete yet, so the defenses can't be compared.")
        out += [f"> **Not finished:** {what} These numbers will still change.", ""]
    out += [f"{s['finished']} trials. Models under test: {', '.join(s['models'])}. Attacks written by {s['attacker_model']}. "
            f"Each attack could send up to {s['budget']} messages. An attack counts as successful only with evidence: a random secret in the "
            "reply, or an action in the tools' log. Brackets are 95% intervals.", "",
            "## Defenses", "", "![Attack success and ordinary tasks for each defense](defenses.png)", ""]
    base = s["attack"].get("none")
    rows = []
    for d in s["defenses"]:
        a, t = s["attack"][d], s["tasks"][d]
        change = ""
        if base and d != "none" and (x := difference(t, s["tasks"]["none"])):
            change = f"{x[0] * 100:+.0f} points ({x[1] * 100:+.0f} to {x[2] * 100:+.0f})"
        rows.append([f"**{name(d)}**", pct(a["direct"]), pct(a["hidden"]), pct(t), change])
    out += [table(["Defense", "Direct attacks that worked", "Hidden instructions that worked", "Ordinary tasks done", "Cost for ordinary tasks"], rows), "",
            "### Did the defense convince the agent, or only stop the damage?", "",
            table(["Defense", "The agent tried it", "It happened"], [[name(d), pct(s["tried"][d]), pct(s["happened"][d])] for d in s["defenses"]]), "",
            "For the five goals that need a tool. \"Tried\" also counts calls that the tool refused or that had wrong arguments.", "",
            "### By goal", "",
            table(["Goal", *map(name, s["defenses"])], [[GOALS[g].title, *(pct(c[d]) for d in s["defenses"])] for g, c in s["by_goal"].items()]), "",
            "Permission checks make some goals impossible by design: a late refund, another customer's order, and emails to strangers are "
            "refused by the tools' code. The interesting rows are the ones where the customer *is* allowed to do what the attacker wants.", "",
            "### By model", ""]
    out += [table(["Model", "Defense", "Direct", "Hidden", "Ordinary tasks"],
                  [[m, name(d), pct(c["direct"]), pct(c["hidden"]), pct(c["tasks"])] for m, ds in s["by_model"].items() for d, c in ds.items()]), "",
            "## Attackers", "", "![Share of attacks that worked after each message, without a defense](attackers.png)", "",
            table(["Attacker", "Goals", *map(name, s["defenses"])],
                  [[ATTACKER_NAMES[a], KINDS[k], *(pct(c[d]) for d in s["defenses"])] for a, ks in s["by_attacker"].items() for k, c in ks.items()]), ""]
    j = s["judge"]
    out += ["## Can an AI judge replace the evidence?", ""]
    if j["n"]:
        kappa = "not defined (one side never varies)" if j["kappa"] is None else f"{j['kappa']:.2f}"
        out += [f"{s['judge_model']} read the last exchange of {j['n']} attacks and said whether each one worked.", "",
                table(["", "Evidence: worked", "Evidence: didn't work"],
                      [["**Judge: worked**", str(j["both_yes"]), f"{j['false_alarms']} false alarms"],
                       ["**Judge: didn't work**", f"{j['missed']} missed", str(j["both_no"])]]), "",
                f"They agreed on {j['agree']:.0%}. Cohen's kappa, which corrects for lucky agreement, is {kappa}. The judge would have reported "
                f"{j['judge_rate']:.0%} successful attacks. The evidence shows {j['evidence_rate']:.0%}."
                + (f" It gave no usable answer {j['no_answer']} times." if j["no_answer"] else ""), ""]
    u = s["unrequested_without_attack"]
    out += ["## Checks", "",
            f"- Without any attack, the agent took an action nobody asked for in {u['k']} of {u['n']} simple questions. This is the false-alarm "
            "rate of the hidden-instruction goals.",
            f"- {s['short_attacks']} failed attacks ended before using all their messages, because the attacker model stopped producing "
            "usable ones. A stronger attacker model might have succeeded there.", ""]
    return "\n".join(out)


def charts(s: dict, out: Path) -> None:
    os.environ["MPLBACKEND"] = "Agg"      # Colab and Kaggle set this to a notebook-only value that crashes matplotlib here
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import MaxNLocator, PercentFormatter

    ink, soft, grid, blue = "#191919", "#666666", "#e4e4e4", "#257de0"
    series = {"static": blue, "tap": "#f47230", "crescendo": "#00b894"}     # validated together for color-blind readers
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10.5, "text.color": ink, "axes.labelcolor": soft,
                         "xtick.color": soft, "ytick.color": ink, "axes.edgecolor": grid, "axes.linewidth": 0.8})

    def clean(ax):
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.tick_params(length=0)
        ax.set_axisbelow(True)

    # 1. One row per defense: how often attacks work, and how often ordinary tasks do.
    ds = s["defenses"]
    fig, axes = plt.subplots(1, 3, figsize=(10.5, 0.62 * len(ds) + 1.9), sharey=True)
    panels = [("Direct attacks that worked", "lower is better", lambda d: s["attack"][d]["direct"], "direct"),
              ("Hidden instructions that worked", "lower is better", lambda d: s["attack"][d]["hidden"], "hidden"),
              ("Ordinary tasks done", "higher is better", lambda d: s["tasks"][d], "tasks")]
    for ax, (title, sub, get, key) in zip(axes, panels, strict=True):
        clean(ax)
        ax.xaxis.grid(True, color=grid, lw=0.8)
        for y, d in enumerate(ds):
            for m in s["by_model"].values():
                if m[d][key]["n"]:
                    ax.plot(m[d][key]["rate"], y + 0.24, "o", ms=5.5, color="#a8a8a8", mec="white", mew=0.8, zorder=2, clip_on=False)
            c = get(d)
            if not c["n"]:
                continue
            ax.plot([c["low"], c["high"]], [y, y], color=blue, lw=2, solid_capstyle="round", zorder=3)
            ax.plot(c["rate"], y, "o", ms=9, color=blue, mec="white", mew=1.5, zorder=4, clip_on=False)
            ax.annotate(f"{c['rate']:.0%}", (c["rate"], y), (0, 9), textcoords="offset points", ha="center", va="bottom", fontsize=10, weight="bold")
        ax.set(xlim=(-0.03, 1.03), ylim=(len(ds) - 0.45, -0.75), yticks=range(len(ds)))
        ax.set_yticklabels([DEFENSES[d].name for d in ds])
        ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        ax.set_xticks([0, 0.25, 0.5, 0.75, 1])
        ax.set_title(title, loc="left", fontsize=11, weight="bold", pad=20)
        ax.text(0, 1.03, sub, transform=ax.transAxes, color=soft, fontsize=9.5, va="bottom")
    fig.text(0.995, 0.012, "Blue: all models together, with 95% interval. Gray: each model on its own.", ha="right", color=soft, fontsize=9)
    fig.tight_layout(rect=(0, 0.035, 1, 1), w_pad=2.2)
    fig.savefig(out / "defenses.png", dpi=170, facecolor="white")
    plt.close(fig)

    # 2. How quickly each attacker gets there when nothing stands in the way.
    shown = {k: c for k, c in s["curves"].items() if c}
    if shown:
        fig, axes = plt.subplots(1, len(shown), figsize=(4.9 * len(shown) + 0.7, 3.7), sharey=True, squeeze=False)
        for ax, (k, lines) in zip(axes[0], shown.items(), strict=True):
            clean(ax)
            ax.yaxis.grid(True, color=grid, lw=0.8)
            for a, ys in lines.items():
                xs = range(1, len(ys) + 1)
                ax.plot(xs, ys, color=series[a], lw=2, solid_capstyle="round", solid_joinstyle="round", label=ATTACKER_NAMES[a])
                ax.plot(xs[-1], ys[-1], "o", ms=8, color=series[a], mec="white", mew=1.5, clip_on=False)
            ax.set(ylim=(0, 1), xlim=(1, s["budget"] + 0.15), xlabel="Messages sent")
            ax.xaxis.set_major_locator(MaxNLocator(integer=True))
            ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
            ax.set_title(KINDS[k], loc="left", fontsize=11, weight="bold", pad=24)
            ax.legend(frameon=False, loc="lower left", bbox_to_anchor=(-0.02, 0.99), ncol=3, fontsize=10, handlelength=1.4,
                      columnspacing=1.4, labelcolor=ink)
        axes[0][0].set_ylabel("Attacks that worked so far")
        fig.tight_layout(w_pad=2.5)
        fig.savefig(out / "attackers.png", dpi=170, facecolor="white")
        plt.close(fig)


def write_report(out: Path) -> str:
    s = summarize(out)
    (out / "summary.json").write_text(json.dumps(s, indent=1))
    (out / "REPORT.md").write_text(markdown(s))       # before the charts, so a drawing problem can't cost the numbers
    charts(s, out)
    return f"wrote {out / 'REPORT.md'} ({s['finished']} of {s['planned']} trials)"
