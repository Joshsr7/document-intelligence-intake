"""Settings and rules that the office can review without reading the code."""

# Facts every matter intake report must try to answer.
REQUIRED_FIELDS = [
    "claimant_name",
    "incident_date",
    "incident_location",
    "injury",
    "opposing_party",
    "insurer",
    "claim_number",
]

# A conflict on one of these blocks the report from being marked ready.
# They decide who the client is, which deadlines apply, who the claim is against,
# and which insurer file the office is dealing with.
HIGH_RISK_FIELDS = {"claimant_name", "incident_date", "opposing_party", "claim_number"}

# Extracted facts below this confidence get a low confidence flag for staff.
CONFIDENCE_THRESHOLD = 0.80
LABELED_CONFIDENCE = 0.95    # value found next to an exact field label
NARRATIVE_CONFIDENCE = 0.70  # value found inside a sentence

# A document is unreadable when less than this share of its characters are letters,
# digits, spaces, or normal punctuation.
READABLE_SHARE = 0.85

ROLES = {"intake_staff", "attorney"}

# Which role may do which action.
PERMISSIONS = {
    "ingest": {"intake_staff"},
    "view": {"intake_staff", "attorney"},
    "review": {"intake_staff"},
    "mark_ready": {"intake_staff"},
    "attorney_decision": {"attorney"},
    "ask": {"intake_staff", "attorney"},
}

ATTORNEY_DECISIONS = {"schedule consultation", "request more information", "decline"}
