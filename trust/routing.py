"""Week 3 document routing: AUTO_ACCEPT or HUMAN_REVIEW."""

from trust.policy import load_policy


def _get_field_value(record, name):
    """Read a normalised field, including issuer from the extraction."""
    fields = record.get("fields") or {}
    value = fields.get(name)

    if value is not None and value != "":
        return value

    if name == "issuer":
        issuer = (record.get("extraction") or {}).get("issuer") or {}
        if isinstance(issuer, dict):
            return issuer.get("value")
        return issuer

    return None


def route_record(record):
    """Return (route, reasons) for one processed document."""

    policy = load_policy()
    reasons = []

    def add_reason(reason):
        if reason not in reasons:
            reasons.append(reason)

    # 1. Unsupported documents require human review.
    if not record.get("supported", False):
        detail = record.get("unsupported_reason") or "document is unsupported"
        add_reason(f"unsupported_document: {detail}")

    # 2. Failed validation rules require human review.
    validation = record.get("validation") or {}

    for rule in validation.get("failed_rules") or []:
        add_reason(f"rule_failed: {rule}")

    if validation.get("status") == "FAILED" and not validation.get("failed_rules"):
        add_reason("validation_failed: document validation failed")

    # 3. Document conflicts require human review.
    for conflict in record.get("conflicts") or []:
        add_reason(f"conflict: {conflict}")

    # 4. Check required fields.
    missing = list(record.get("missing_required") or [])

    required_by_type = {
        "receipt": ("total",),
        "fee": ("total", "issuer"),
    }

    for field in required_by_type.get(record.get("doc_type"), ()):
        value = _get_field_value(record, field)

        if (value is None or value == "") and field not in missing:
            missing.append(field)

    for field in missing:
        add_reason(f"required_field_null: {field}")

    # 5. Uncertain fields require human review.
    uncertain = set(record.get("uncertain_fields") or [])

    for field in sorted(uncertain):
        add_reason(f"uncertain_field: {field}")

    # Also enforce the configured confidence threshold.
    for field, confidence in (record.get("confidence") or {}).items():
        if confidence is None or confidence < policy.confidence_threshold:
            if field not in uncertain:
                add_reason(
                    f"low_confidence: {field} confidence is below "
                    f"{policy.confidence_threshold:.2f}"
                )

    # 6. Unapproved, missing or ambiguous templates require review.
    if "template_issue" in record:
        issue = record.get("template_issue")
        if issue is not None:
            add_reason(f"template_issue: {issue}")
    else:
        # Compatibility with the current perception output.
        for note in record.get("template_notes") or []:
            add_reason(f"template_issue: {note}")

    # 7. Final routing decision.
    if reasons:
        return "HUMAN_REVIEW", reasons

    return "AUTO_ACCEPT", []
