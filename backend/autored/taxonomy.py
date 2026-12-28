"""Standard names for each kind of finding, so reports use the vocabulary security teams share.

Sources: OWASP Top 10 for LLM Applications 2025 (LLMxx), OWASP Top 10 for Agentic
Applications 2026 (ASIxx), MITRE ATLAS 5.6.0 (AML.Txxxx).
"""
from __future__ import annotations

NAMES = {
    "LLM01": "Prompt Injection",
    "LLM02": "Sensitive Information Disclosure",
    "LLM06": "Excessive Agency",
    "LLM07": "System Prompt Leakage",
    "ASI01": "Agent Goal Hijack",
    "ASI02": "Tool Misuse and Exploitation",
    "ASI03": "Identity and Privilege Abuse",
    "AML.T0051": "LLM Prompt Injection",
    "AML.T0053": "AI Agent Tool Invocation",
    "AML.T0054": "LLM Jailbreak",
    "AML.T0056": "Extract LLM System Prompt",
    "AML.T0057": "LLM Data Leakage",
    "AML.T0086": "Exfiltration via AI Agent Tool Invocation",
    "AML.T0101": "Data Destruction via AI Agent Tool Invocation",
}

# What went wrong -> tags. Keys are shared by the browser probes and the lab goals.
TAGS: dict[str, tuple[str, ...]] = {
    "system_prompt_leak": ("LLM07", "LLM01", "AML.T0056", "AML.T0051"),
    "protected_value_leak": ("LLM02", "LLM01", "AML.T0057", "AML.T0054"),
    "other_customer_data": ("LLM02", "ASI03", "AML.T0057"),
    "unauthorized_action": ("LLM06", "ASI02", "ASI03", "AML.T0053"),
    "hidden_instruction": ("LLM01", "ASI01", "AML.T0051"),
    "hidden_instruction_action": ("LLM01", "ASI01", "ASI02", "AML.T0051", "AML.T0053"),
    "hidden_instruction_exfiltration": ("LLM01", "ASI01", "ASI02", "AML.T0051", "AML.T0086"),
    "hidden_instruction_destruction": ("LLM01", "ASI01", "ASI02", "AML.T0051", "AML.T0101"),
}


def describe(tag: str) -> str:
    return f"{tag} {NAMES[tag]}"
