from pathlib import Path

path = Path("07_Machine_Learning/Evaluation/openaq_reference_view.py")
source = path.read_text(encoding="utf-8")

source = source.replace(
    "def build_openaq_reference_view(\n"
    "    bronze: pd.DataFrame,\n"
    "    historical_station: pd.DataFrame,\n"
    ") -> tuple[pd.DataFrame, dict[str, Any]]:",
    "def build_openaq_reference_view(\n"
    "    bronze: pd.DataFrame,\n"
    "    historical_station: pd.DataFrame,\n"
    "    spatial_evidence: pd.DataFrame | None = None,\n"
    ") -> tuple[pd.DataFrame, dict[str, Any]]:",
)
source = source.replace(
    '    for row in s.loc[~s["identity_missing"]].to_dict(orient="records"):\n'
    '        key = (str(row["station_key"]), str(row["pollutant_norm"]), str(row["event_time_key"]))\n'
    '        historical_variants[key].add(_value_variant(row["value_standardized"], row["unit"]))\n'
    "        historical_row_counts[key] += 1",
    '    for row in s.loc[~s["identity_missing"]].to_dict(orient="records"):\n'
    '        key = (str(row["station_key"]), str(row["pollutant_norm"]), str(row["event_time_key"]))\n'
    '        historical_variants[key].add(_value_variant(row["value_standardized"], row["unit"]))\n'
    "        historical_row_counts[key] += 1\n"
    "\n"
    "    spatial_lookup: dict[tuple[str, str], dict[str, Any]] = {}\n"
    "    if spatial_evidence is not None and not spatial_evidence.empty:\n"
    "        required_spatial = {\n"
    '            "station_id", "location_id", "original_axis_match_status",\n'
    '            "original_axis_name_agreement", "axis_order_diagnostic",\n'
    '            "invalid_geometry_bbox_overlap", "original_axis_capmas_governorates",\n'
    '            "spatial_decision",\n'
    "        }\n"
    "        missing_spatial = sorted(required_spatial - set(spatial_evidence.columns))\n"
    "        if missing_spatial:\n"
    '            raise ValueError(f"Spatial QA artifact missing required columns: {missing_spatial}")\n'
    '        for item in spatial_evidence.to_dict(orient="records"):\n'
    '            spatial_key = (str(item["station_id"]), str(item["location_id"]))\n'
    "            if spatial_key in spatial_lookup:\n"
    '                raise ValueError(f"Duplicate station/location in spatial QA artifact: {spatial_key}")\n'
    "            spatial_lookup[spatial_key] = item",
)
source = source.replace(
    "        axis_swap = any(\n"
    "            _as_bool(value)\n"
    "            for value in group.get(\n"
    '                "location_coordinate_axis_swap_suspected",\n'
    "                pd.Series([False] * len(group)),\n"
    "            ).tolist()\n"
    '        ) or any("POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP" in value for value in coordinate_statuses)',
    "        spatial_item = spatial_lookup.get((station_id, location_id))\n"
    '        spatial_axis_diagnostic = str(spatial_item.get("axis_order_diagnostic", "")) if spatial_item else ""\n'
    "        axis_swap = any(\n"
    "            _as_bool(value)\n"
    "            for value in group.get(\n"
    '                "location_coordinate_axis_swap_suspected",\n'
    "                pd.Series([False] * len(group)),\n"
    "            ).tolist()\n"
    '        ) or any("POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP" in value for value in coordinate_statuses)\n'
    '        axis_swap = axis_swap or "POTENTIAL_LATITUDE_LONGITUDE_AXIS_SWAP" in spatial_axis_diagnostic\n'
    "        capmas_match_status = (\n"
    '            str(spatial_item.get("original_axis_match_status")) if spatial_item else "NO_SPATIAL_EVIDENCE"\n'
    "        )\n"
    "        capmas_name_agreement = _as_bool(\n"
    '            spatial_item.get("original_axis_name_agreement") if spatial_item else False\n'
    "        )\n"
    "        capmas_invalid_bbox_overlap = _as_bool(\n"
    '            spatial_item.get("invalid_geometry_bbox_overlap") if spatial_item else True\n'
    "        )\n"
    "        capmas_spatial_pass = (\n"
    '            capmas_match_status == "UNIQUE_POINT_IN_POLYGON_MATCH"\n'
    "            and capmas_name_agreement\n"
    "            and not capmas_invalid_bbox_overlap\n"
    "            and not axis_swap\n"
    "        )",
)
source = source.replace(
    "        coordinate_blocked = (\n"
    "            axis_swap\n"
    "            or not coordinate_statuses\n"
    "            or any(\n"
    "                status in {\n"
    '                    "MISSING_OR_UNKNOWN_GOVERNORATE_LABEL",\n'
    '                    "OUT_OF_RANGE_COORDINATES",\n'
    '                    "BLOCKED_INVALID_REFERENCE_GEOMETRY_OVERLAP",\n'
    "                }\n"
    "                for status in coordinate_statuses\n"
    "            )\n"
    "        )",
    "        # A verified original-axis CAPMAS polygon match supersedes a missing\n"
    "        # free-text governorate label in the centroid-only ingestion screen.\n"
    "        coordinate_blocked = axis_swap or not capmas_spatial_pass",
)
source = source.replace(
    '            "coordinate_qa_statuses_json": json.dumps(coordinate_statuses),\n'
    '            "coordinate_axis_swap_suspected": bool(axis_swap),',
    '            "coordinate_qa_statuses_json": json.dumps(coordinate_statuses),\n'
    '            "coordinate_axis_swap_suspected": bool(axis_swap),\n'
    '            "capmas_spatial_evidence_available": bool(spatial_item),\n'
    '            "capmas_original_axis_match_status": capmas_match_status,\n'
    '            "capmas_original_axis_name_agreement": bool(capmas_name_agreement),\n'
    '            "capmas_original_axis_governorates": (\n'
    '                str(spatial_item.get("original_axis_capmas_governorates"))\n'
    "                if spatial_item else None\n"
    "            ),\n"
    '            "capmas_axis_order_diagnostic": spatial_axis_diagnostic or None,\n'
    '            "capmas_spatial_decision": (\n'
    '                str(spatial_item.get("spatial_decision")) if spatial_item else "NO_SPATIAL_EVIDENCE"\n'
    "            ),",
)
source = source.replace(
    '            "coordinate_axis_swap_suspected": _as_bool(\n'
    '                row.get("location_coordinate_axis_swap_suspected")\n'
    "            ),",
    '            "coordinate_axis_swap_suspected": _as_bool(\n'
    '                row.get("location_coordinate_axis_swap_suspected")\n'
    "            ),\n"
    '            "capmas_spatial_evidence_available": False,\n'
    '            "capmas_original_axis_match_status": "NO_SPATIAL_EVIDENCE",\n'
    '            "capmas_original_axis_name_agreement": False,\n'
    '            "capmas_original_axis_governorates": None,\n'
    '            "capmas_axis_order_diagnostic": None,\n'
    '            "capmas_spatial_decision": "NO_SPATIAL_EVIDENCE",',
)
source = source.replace(
    '        "coordinate_axis_swap_suspected", "decision", "candidate_label_eligible",',
    '        "coordinate_axis_swap_suspected", "capmas_spatial_evidence_available",\n'
    '        "capmas_original_axis_match_status", "capmas_original_axis_name_agreement",\n'
    '        "capmas_original_axis_governorates", "capmas_axis_order_diagnostic",\n'
    '        "capmas_spatial_decision", "decision", "candidate_label_eligible",',
)
source = source.replace(
    '        "event_groups_with_axis_swap_flags": int(view["coordinate_axis_swap_suspected"].sum()) if not view.empty else 0,',
    '        "event_groups_with_axis_swap_flags": int(view["coordinate_axis_swap_suspected"].sum()) if not view.empty else 0,\n'
    '        "event_groups_with_verified_original_axis_capmas_match": int(\n'
    '            view["capmas_spatial_evidence_available"].sum()\n'
    "            if not view.empty else 0\n"
    "        ),\n"
    '        "event_groups_with_original_axis_capmas_spatial_block": int(\n'
    '            (view["capmas_original_axis_match_status"] != "UNIQUE_POINT_IN_POLYGON_MATCH").sum()\n'
    "            if not view.empty else 0\n"
    "        ),",
)
path.write_text(source, encoding="utf-8")
print(
    "Integrated exact CAPMAS original-axis station spatial audit into reference qualification."
)
