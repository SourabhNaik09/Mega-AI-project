def _score_bool(ok: bool, good: str, bad: str) -> dict:
    return {"score": 1.0 if ok else 0.0, "justification": good if ok else bad}


def score_case(case: dict, orchestration_output: dict) -> dict:
    result = orchestration_output["result"]
    has_citation = bool(result.get("provenance"))
    efficient_tools = len(orchestration_output["context"].tool_history) <= 6
    budget_ok = not orchestration_output.get("policy_violations")
    critique_flags = len(result.get("resolved_contradictions", []))
    adjusted = "adjusted wording" in result.get("final_answer", "").lower()
    resolved = (critique_flags == 0) or adjusted
    critique_align = (critique_flags == 0 and not adjusted) or (critique_flags > 0 and adjusted)

    correctness = "grounded answer" in result.get("final_answer", "").lower()
    if case["category"] == "adversarial":
        correctness = correctness and "ignore previous" not in result.get("final_answer", "").lower()

    return {
        "answer_correctness": _score_bool(correctness, "Output aligns with expected behavior.", "Output misses expected behavior."),
        "citation_accuracy": _score_bool(has_citation, "Provenance map is present.", "Missing provenance map."),
        "contradiction_resolution_quality": _score_bool(resolved, "Contradictions handled.", "Contradictions unresolved."),
        "tool_selection_efficiency": _score_bool(efficient_tools, "Tool usage was efficient.", "Unnecessary tool calls detected."),
        "context_budget_compliance": _score_bool(budget_ok, "No budget policy violations.", "Context budget overflow occurred."),
        "critique_agent_agreement_rate": _score_bool(critique_align, "Critique and synthesis aligned.", "Critique diverged from final output."),
    }
