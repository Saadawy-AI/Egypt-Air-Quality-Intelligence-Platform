from pathlib import Path

path = Path("scripts/build_openaq_station_label_gap_matrix_v1.py")
source = path.read_text(encoding="utf-8")
source = source.replace(
    '            "label_gate_decision": row.get("decision_gate", row.get("decision")),',
    '            "sensor_readiness_decision": row.get("decision_sensor"),\n'
    '            "label_gate_decision": row.get("decision_gate", row.get("decision")),',
    1,
)
source = source.replace(
    '            "candidate_label_eligible": bool(row.get("candidate_label_eligible", False)),\n'
    '            "operational_pit_predictor_eligible": bool(row.get("operational_pit_predictor_eligible", False)),',
    '            "candidate_label_eligible": bool(row.get("candidate_label_eligible_gate", False)),\n'
    '            "operational_pit_predictor_eligible": bool(row.get("operational_pit_predictor_eligible_gate", False)),',
    1,
)
source = source.replace(
    '    if output["candidate_label_eligible"].any() or output["operational_pit_predictor_eligible"].any():',
    '    if output["candidate_label_eligible"].any() or output["operational_pit_predictor_eligible"].any():',
    1,
)
path.write_text(source, encoding="utf-8")
print(
    "Bound label eligibility explicitly to the station-label gate result after the merge."
)
