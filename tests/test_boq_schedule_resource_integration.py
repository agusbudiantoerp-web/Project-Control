import pytest
from ai_project_control.boq_schedule_resource_integration import build_boq_schedule_resource_integration


def sample():
    boq = [
        {"boq_id": "B1", "activity_id": "A", "quantity": 10, "unit": "m3", "unit_rate": 5, "currency": "IDR"},
        {"boq_id": "B2", "activity_id": "A", "quantity": 2, "unit": "day", "amount": 30, "currency": "IDR"},
    ]
    activities = [
        {"activity_id": "A", "duration_days": 3},
        {"activity_id": "B", "duration_days": 2, "predecessors": ["A"]},
    ]
    resources = [
        {"resource_id": "EX1", "activity_id": "A", "resource_type": "EQUIPMENT",
         "planned_units": 12, "capacity_units": 15, "unit": "hour"},
    ]
    return boq, activities, resources


def test_links_boq_schedule_and_resources():
    boq, activities, resources = sample()
    result = build_boq_schedule_resource_integration(boq, activities, resources)
    row = result["rows"][0]
    assert result["status"] == "ASSESSED"
    assert row["boq_item_count"] == 2
    assert row["boq_quantity"] is None
    assert row["boq_quantity_by_unit"] == "day: 2; m3: 10"
    assert row["boq_amount"] == 80
    assert row["duration_days"] == 3
    assert row["is_critical"] is True
    assert row["planned_resource_units"] == 12


def test_unlinked_rows_are_reported_not_guessed():
    boq, activities, resources = sample()
    boq.append({"boq_id": "B3", "quantity": 1, "unit_rate": 10})
    resources.append({"resource_id": "R2", "planned_units": 2})
    result = build_boq_schedule_resource_integration(boq, activities, resources)
    assert result["status"] == "PARTIAL"
    assert "B3" in result["unlinked_boq"]
    assert "R2" in result["unlinked_resources"]


def test_invalid_schedule_stops_integration():
    boq, activities, resources = sample()
    activities[0]["predecessors"] = ["MISSING"]
    result = build_boq_schedule_resource_integration(boq, activities, resources)
    assert result["status"] == "INVALID_SCHEDULE"


def test_rejects_negative_boq_quantity():
    boq, activities, resources = sample()
    boq[0]["quantity"] = -1
    with pytest.raises(ValueError):
        build_boq_schedule_resource_integration(boq, activities, resources)


def test_no_inputs_is_no_linked_activities():
    result = build_boq_schedule_resource_integration([], [], [])
    assert result["status"] == "NO_LINKED_ACTIVITIES"


def test_mixed_currency_amounts_are_not_combined():
    boq, activities, resources = sample()
    boq[1]["currency"] = "USD"
    result = build_boq_schedule_resource_integration(boq, activities, resources)
    row = result["rows"][0]
    assert row["boq_amount"] is None
    assert "IDR:" in row["boq_amount_by_currency"]
    assert "USD:" in row["boq_amount_by_currency"]


@pytest.mark.parametrize(
    "collection, field",
    [
        ("activities", "activity_id"),
        ("boq", "boq_id"),
        ("resources", "resource_id"),
    ],
)
def test_rejects_duplicate_record_identifiers(collection, field):
    boq, activities, resources = sample()
    rows = {"activities": activities, "boq": boq, "resources": resources}[collection]
    duplicate = dict(rows[0])
    duplicate[field] = rows[0][field]
    rows.append(duplicate)
    with pytest.raises(ValueError, match="Duplicate"):
        build_boq_schedule_resource_integration(boq, activities, resources)


def test_rejects_boolean_as_numeric_quantity():
    boq, activities, resources = sample()
    boq[0]["quantity"] = True
    with pytest.raises(ValueError, match="not boolean"):
        build_boq_schedule_resource_integration(boq, activities, resources)


def test_rejects_non_dictionary_rows():
    boq, activities, resources = sample()
    boq.append("not-a-row")
    with pytest.raises(TypeError, match="dictionary"):
        build_boq_schedule_resource_integration(boq, activities, resources)


@pytest.mark.parametrize(
    "boq, expected",
    [
        ([{"boq_id": "B1", "activity_id": "A", "quantity": 1e308,
           "unit": "m3", "unit_rate": 10, "currency": "IDR"}],
         "BOQ amount calculation exceeds"),
        ([{"boq_id": "B1", "activity_id": "A", "quantity": 1e308,
           "unit": "m3"}, {"boq_id": "B2", "activity_id": "A",
           "quantity": 1e308, "unit": "m3"}],
         "BOQ quantity aggregate exceeds"),
        ([{"boq_id": "B1", "activity_id": "A", "quantity": 1e308,
           "unit": "m3", "amount": 1e308, "currency": "IDR"},
          {"boq_id": "B2", "activity_id": "A", "quantity": 1,
           "unit": "m3", "amount": 1e308, "currency": "IDR"}],
         "BOQ amount aggregate exceeds"),
    ],
)
def test_rejects_nonfinite_boq_derived_or_aggregated_values(boq, expected):
    activities = [{"activity_id": "A", "duration_days": 1}]
    with pytest.raises(ValueError, match=expected):
        build_boq_schedule_resource_integration(boq, activities, [])


def test_rejects_overflowing_resource_demand_aggregation():
    activities = [{"activity_id": "A", "duration_days": 1}]
    resources = [
        {"resource_id": "R1", "activity_id": "A", "planned_units": 1e308,
         "capacity_units": 1e308, "unit": "hour"},
        {"resource_id": "R2", "activity_id": "A", "planned_units": 1e308,
         "capacity_units": 1e308, "unit": "hour"},
    ]
    with pytest.raises(ValueError, match="planned resource demand aggregate exceeds"):
        build_boq_schedule_resource_integration([], activities, resources)


def test_does_not_combine_manpower_and_equipment_with_same_unit():
    activities = [{"activity_id": "A", "duration_days": 1}]
    resources = [
        {"resource_id": "OP1", "activity_id": "A", "resource_type": "MANPOWER",
         "planned_units": 8, "capacity_units": 10, "unit": "hour"},
        {"resource_id": "EX1", "activity_id": "A", "resource_type": "EQUIPMENT",
         "planned_units": 12, "capacity_units": 15, "unit": "hour"},
    ]
    result = build_boq_schedule_resource_integration([], activities, resources)
    row = result["rows"][0]
    assert row["planned_resource_units"] is None
    assert row["planned_resource_units_by_unit"] == "EQUIPMENT/hour: 12; MANPOWER/hour: 8"


def test_resource_records_for_same_id_are_kept_separate_by_period():
    activities = [{"activity_id": "A", "duration_days": 5}]
    resources = [
        {"resource_id": "EX1", "activity_id": "A", "resource_type": "EQUIPMENT",
         "planned_units": 10, "capacity_units": 12, "unit": "hour", "period": "2026-01"},
        {"resource_id": "EX1", "activity_id": "A", "resource_type": "EQUIPMENT",
         "planned_units": 15, "capacity_units": 12, "unit": "hour", "period": "2026-02"},
    ]
    result = build_boq_schedule_resource_integration([], activities, resources)
    row = result["rows"][0]
    assert row["resource_count"] == 1
    assert row["resource_record_count"] == 2
    assert row["resource_periods"] == "2026-01, 2026-02"
    assert row["planned_resource_units"] is None
    assert row["planned_resource_units_by_unit"] == (
        "2026-01 | EQUIPMENT/hour: 10; 2026-02 | EQUIPMENT/hour: 15"
    )


def test_resource_records_same_id_same_period_are_rejected():
    activities = [{"activity_id": "A", "duration_days": 1}]
    resources = [
        {"resource_id": "EX1", "activity_id": "A", "planned_units": 10,
         "unit": "hour", "period": "2026-01"},
        {"resource_id": "EX1", "activity_id": "A", "planned_units": 12,
         "unit": "hour", "period": "2026-01"},
    ]
    with pytest.raises(ValueError, match="Duplicate resource ID"):
        build_boq_schedule_resource_integration([], activities, resources)


def test_resource_demand_is_not_combined_across_periods_or_resource_types():
    activities = [{"activity_id": "A", "duration_days": 1}]
    resources = [
        {"resource_id": "OP1", "activity_id": "A", "resource_type": "MANPOWER",
         "planned_units": 8, "unit": "hour", "period": "2026-01"},
        {"resource_id": "EX1", "activity_id": "A", "resource_type": "EQUIPMENT",
         "planned_units": 12, "unit": "hour", "period": "2026-01"},
        {"resource_id": "OP1", "activity_id": "A", "resource_type": "MANPOWER",
         "planned_units": 9, "unit": "hour", "period": "2026-02"},
    ]
    result = build_boq_schedule_resource_integration([], activities, resources)
    row = result["rows"][0]
    assert row["planned_resource_units"] is None
    assert row["planned_resource_units_by_unit"] == (
        "2026-01 | EQUIPMENT/hour: 12; 2026-01 | MANPOWER/hour: 8; "
        "2026-02 | MANPOWER/hour: 9"
    )
