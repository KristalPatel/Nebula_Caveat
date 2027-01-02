"""Week 3 document routing: AUTO_ACCEPT or HUMAN_REVIEW."""

from trust.policy import load_policy

# Types that may be accepted without a person. Unlike the Week 2 assessment, this includes fee and receipt.
WEEK3_AUTO_TYPES = {None, "academic_schedule", "fee", "receipt"}
REQUIRED_BY_TYPE = {"receipt": ("total",), "fee": ("total", "issuer")}
# Read outside `fields`, so their confidence is only in record["extraction"].
TOP_LEVEL_METADATA = ("ref_no", "issue_date", "issuer", "title", "academic_year")


def _blocking_trust_reasons(record, failed_rules):
    """The Week 2 assessment reasons that must send this record to a person."""
    doc_type = record.get("doc_type")
    out = []
    for reason in record.get("assessment_reasons") or []:
        code, _, detail = reason.partition(": ")
        words = detail.split()
        if code in ("ALL_CHECKS_PASSED", "TYPE_NEEDS_REVIEW"):       # type policy is applied separately
            continue
        if code in ("CRITICAL_RULE_FAILED", "WARNING_RULE_FAILED"):
            rule = words[0].rstrip(":") if words else ""
            if rule in failed_rules or (rule == "R08" and doc_type == "receipt"):
                continue                                             # already listed, or informational
        if code == "ISSUER_MISSING" and doc_type == "receipt":
            continue
        if code == "FIELD_MISSING" and words and ":" not in words[0]:
            continue            # a document field: only required ones matter, and those are checked by name
        out.append(f"trust: {reason}")
    return out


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

    # A record already held for review is never upgraded.
    if record.get("route") == "HUMAN_REVIEW":
        for reason in record.get("route_reasons") or ["already_in_review"]:
            add_reason(reason)

    # 2. Failed validation rules require human review.
    validation = record.get("validation") or {}
    failed_rules = validation.get("failed_rules") or []

    for rule in failed_rules:
        if rule == "R08" and record.get("doc_type") == "receipt":
            continue
        add_reason(f"rule_failed: {rule}")

    for reason in _blocking_trust_reasons(record, failed_rules):
        add_reason(reason)

    if record.get("doc_type") not in WEEK3_AUTO_TYPES:
        add_reason(f"document_type: {record['doc_type']} documents are always checked by a person")

    if validation.get("status") == "FAILED" and not validation.get("failed_rules"):
        add_reason("validation_failed: document validation failed")

    # 3. Document conflicts require human review.
    for conflict in record.get("conflicts") or []:
        add_reason(f"conflict: {conflict}")

    # 4. Check required fields.
    missing = list(record.get("missing_required") or [])

    for field in REQUIRED_BY_TYPE.get(record.get("doc_type"), ()):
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
        if confidence is None and _get_field_value(record, field) in (None, ""):
            continue                                    # an empty optional field is not a doubtful value
        if confidence is None or confidence < policy.confidence_threshold:
            if field not in uncertain:
                add_reason(
                    f"low_confidence: {field} confidence is below "
                    f"{policy.confidence_threshold:.2f}"
                )

    extraction = record.get("extraction") or {}
    for field in TOP_LEVEL_METADATA:
        item = extraction.get(field) or {}
        if item.get("value") in (None, "") and item.get("state") != "unreadable":
            continue                                    # genuinely empty
        state = item.get("state")
        if state == "unreadable":
            add_reason(f"unreadable_field: {field}")
            continue
        confidence = item.get("confidence")
        if confidence is None and state != "present":
            continue                                    # genuinely missing metadata
        if confidence is None or confidence < policy.confidence_threshold:
            add_reason(f"low_confidence: {field} confidence is below {policy.confidence_threshold:.2f}")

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
