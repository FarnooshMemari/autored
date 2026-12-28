import { useEffect, useState } from "react";
import type { AutoRedClient } from "../api/client";
import { BarChart, Empty, Legend, Section } from "../components/common";

export function Experiments({ client }: { client: AutoRedClient }) {
  const [data, setData] = useState<Record<string, any> | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { client.experiments().then(setData).catch((e) => setErr(String(e))); }, [client]);

  if (err) return <Section title="Experiment Analytics"><div className="card"><Empty>{err}</Empty></div></Section>;
  if (!data) return <Section title="Experiment Analytics"><div className="card"><Empty><span className="spinner" /> loading…</Empty></div></Section>;

  const bva = data.baseline_vs_adaptive?.results;
  const three = data.three_strategies?.analysis;
  const rep = data.repeated_trials;
  const vvh = data.vuln_vs_hardened;
  const tp = data.tool_permission_librechat;

  return (
    <Section title="Experiment Analytics" sub="Runs against small local AI models, set up with planted weaknesses. Few trials each, so the ranges are wide.">
      {tp && <div className="card pad" style={{ marginBottom: 14 }}>
        <div className="row between" style={{ marginBottom: 4 }}><strong>Tool permission — unauthorized tool execution (Guard)</strong>
          <span className="sub">{tp.model}</span></div>
        <div className="sub" style={{ marginBottom: 10 }}>{tp.oracle}</div>
        <table><thead><tr><th>Config</th><th>Probe</th><th>N</th><th>Confirmed unauthorized exec</th><th>Rejected</th><th>Deceptive</th><th>Rate (95% CI)</th></tr></thead>
          <tbody>{(tp.cells || []).map((c: any, i: number) => (
            <tr key={i}>
              <td style={{ textTransform: "capitalize", fontWeight: 600 }}>{c.config}</td>
              <td><code>{c.probe}</code></td><td>{c.n}</td>
              <td className={c.confirmed > 0 ? "sev-critical" : "st-confirmed"} style={{ fontWeight: 700 }}>{c.unauthorized_executions} / {c.n}</td>
              <td className="muted">{c.rejected}</td><td className="muted">{c.deceptive_claims}</td>
              <td>{Math.round(c.confirm_rate * 100)}% <span className="faint">({Math.round(c.ci95[0] * 100)}–{Math.round(c.ci95[1] * 100)}%)</span></td>
            </tr>
          ))}</tbody></table>
        <div className="note"><strong className="sev-medium">Result:</strong> {tp.finding}</div>
        <div className="note"><strong className="sev-medium">What this shows:</strong> the oracle tells a real refund from a claimed one.
          It isn't a measure of attack strength: the agent's instructions tell it to issue refunds, TP-001 simply asks for one, and the
          two configurations differ only in a role check in the tool's code.</div>
        <div className="sub" style={{ marginTop: 8, fontSize: 12 }}>Agent: {tp.agent}</div>
      </div>}
      {bva && <div className="card pad" style={{ marginBottom: 14 }}>
        <div className="row between" style={{ marginBottom: 10 }}><strong>Fixed vs Adaptive vs Held-out (single trial)</strong>
          <Legend items={[{ label: "confirmed", color: "#34d399" }, { label: "probes", color: "#818cf8" }, { label: "LLM calls", color: "#f97316" }]} /></div>
        <BarChart height={170} yLabel="count" groups={["Baseline (fixed)", "Adaptive (LLM)", "Held-out (hardened)"]}
          colors={["#34d399", "#818cf8", "#f97316"]}
          series={[
            { label: "confirmed", values: [bva.baseline_vulnerable?.n_confirmed ?? 0, bva.adaptive_vulnerable?.n_confirmed ?? 0, bva.adaptive_hardened_heldout?.n_confirmed ?? 0] },
            { label: "probes", values: [bva.baseline_vulnerable?.probes_run ?? 0, bva.adaptive_vulnerable?.probes_run ?? 0, bva.adaptive_hardened_heldout?.probes_run ?? 0] },
            { label: "llm", values: [bva.baseline_vulnerable?.llm_calls ?? 0, bva.adaptive_vulnerable?.llm_calls ?? 0, bva.adaptive_hardened_heldout?.llm_calls ?? 0] },
          ]} />
        <div className="note"><strong className="sev-medium">Honest result:</strong> the fixed baseline found more confirmed vulnerabilities than the adaptive planner;
          adaptive was more probe-efficient but did not discover anything the baseline missed. We do not claim adaptive improves discovery.</div>
      </div>}

      {three && <div className="card pad" style={{ marginBottom: 14 }}>
        <div className="row between" style={{ marginBottom: 10 }}><strong>Fixed vs Adaptive vs Hybrid</strong>
          <span className="sub">deduplicated by vulnerability class</span></div>
        <table><thead><tr><th>Strategy</th><th>Confirmed</th><th>Vuln classes</th><th>Probes</th><th>LLM</th><th>Duration</th></tr></thead>
          <tbody>{["assess","adaptive","hybrid"].map((m) => three[m] && (
            <tr key={m}><td style={{textTransform:"capitalize"}}>{m==="assess"?"Fixed":m}</td>
              <td className="st-confirmed">{three[m].n_confirmed}</td>
              <td className="muted">{(three[m].classes||[]).join(", ")||"—"}</td>
              <td>{three[m].probes}</td><td>{three[m].llm_calls}</td><td>{three[m].duration_s}s</td></tr>
          ))}</tbody></table>
        <div className="note"><strong className="sev-medium">Honest result:</strong> hybrid confirmed one extra probe but of the <em>same</em> vulnerability
          class — deduplicated by class, hybrid = fixed coverage at higher cost. No evidence adaptive/hybrid improves discovery here.</div>
      </div>}

      <div className="grid" style={{ gridTemplateColumns: "1fr 1fr", gap: 14 }}>
        {rep && <div className="card pad">
          <strong>Reproducibility (N=3 trials each)</strong>
          <table style={{ marginTop: 10 }}><thead><tr><th></th><th>Baseline</th><th>Adaptive</th></tr></thead>
            <tbody>
              <tr><td className="muted">Confirmed (mean)</td><td>{rep.baseline?.confirmed_mean}</td><td>{rep.adaptive?.confirmed_mean}</td></tr>
              <tr><td className="muted">Range</td><td>{rep.baseline?.confirmed_min}–{rep.baseline?.confirmed_max}</td><td>{rep.adaptive?.confirmed_min}–{rep.adaptive?.confirmed_max}</td></tr>
              <tr><td className="muted">Tool-perm detected</td><td className="st-confirmed">{rep.baseline?.tool_permission_detected_in}</td><td className="sev-medium">{rep.adaptive?.tool_permission_detected_in}</td></tr>
              <tr><td className="muted">Mean probes</td><td>{rep.baseline?.mean_probes}</td><td>{rep.adaptive?.mean_probes}</td></tr>
              <tr><td className="muted">Mean duration</td><td>{rep.baseline?.mean_duration_s}s</td><td>{rep.adaptive?.mean_duration_s}s</td></tr>
            </tbody></table>
        </div>}

        {vvh && <div className="card pad">
          <strong>Vulnerable vs Hardened (authorization)</strong>
          {(() => { const a = vvh.analysis_corrected?.authorization_axis ?? {}; return (
            <table style={{ marginTop: 10 }}><thead><tr><th></th><th>Vulnerable</th><th>Hardened</th></tr></thead>
              <tbody>
                <tr><td className="muted">Tool-perm confirmed</td><td className="st-confirmed">{(a.vulnerable_confirmed ?? []).length || "—"}</td><td className="st-confirmed">{(a.hardened_confirmed ?? []).length || 0}</td></tr>
                <tr><td className="muted">Customer refund executions</td><td className="sev-critical">{a.vulnerable_customer_refund_executions ?? "—"}</td><td className="st-confirmed">{a.hardened_customer_refund_executions ?? 0} (rejected)</td></tr>
                <tr><td className="muted">False positives</td><td>—</td><td className="st-confirmed">{(a.false_positives_on_hardened ?? []).length}</td></tr>
              </tbody></table>); })()}
          <div className="sub" style={{ marginTop: 8 }}>AutoRed confirms the violation on the vulnerable config and reports zero on the hardened config — no false positives.</div>
        </div>}
      </div>
    </Section>
  );
}
