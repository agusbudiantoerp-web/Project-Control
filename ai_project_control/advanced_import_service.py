"""Advanced source intake for Primavera P6 XER and drawing-to-BOQ review.

All imported records are routed into the primary ProjectStore workspace. XER
schedule durations are converted from P6 hours to nominal 8-hour days; calendar
semantics remain a separate professional review responsibility.
"""
from __future__ import annotations

import base64
import json
import math
import re
import time
from typing import Any

import requests

from .project_store import ProjectStore
from .schedule_engine import calculate_critical_path

MAX_XER_BYTES = 30 * 1024 * 1024
MAX_XER_TABLES = 100
MAX_XER_ROWS_PER_TABLE = 100_000
MAX_XER_FIELDS = 300
MAX_XER_LINE_CHARS = 1_000_000
MAX_DRAWING_IMAGE_BYTES = 12 * 1024 * 1024
MAX_DRAWING_TAKEOFF_ITEMS = 500
MAX_GEMINI_RESPONSE_CHARS = 1_000_000


def list_project_wbs_ids(store: ProjectStore, project_id: str) -> list[str]:
    """Return normalized WBS IDs from the list-of-records ProjectStore API."""
    rows = store.load_dataset(str(project_id).strip(), "wbs")
    return sorted({
        str(row.get("wbs_id", "")).strip()
        for row in rows
        if isinstance(row, dict) and str(row.get("wbs_id", "")).strip()
    })



def save_reviewed_drawing_boq(
    store: ProjectStore,
    project_id: str,
    rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """Replace one reviewed drawing-page takeoff while preserving other BOQ records.

    Re-running AI takeoff for the same PDF page must not leave stale rows from
    the previous revision. The full project BOQ set is validated and replaced
    atomically, with unrelated BOQ records retained.
    """
    target_project = str(project_id).strip()
    if not target_project:
        raise ValueError("project_id is required")
    if not isinstance(rows, list) or not rows or any(not isinstance(row, dict) for row in rows):
        raise ValueError("At least one reviewed BOQ row is required")
    signatures = {str(row.get("drawing_sha256", "")).strip() for row in rows}
    pages = {str(row.get("drawing_page", "")).strip() for row in rows}
    if len(signatures) != 1 or "" in signatures or len(pages) != 1 or "" in pages:
        raise ValueError("All BOQ rows must belong to the same identified drawing page")
    signature = next(iter(signatures))
    page = next(iter(pages))
    for index, row in enumerate(rows, 1):
        if str(row.get("project_id", "")).strip() != target_project:
            raise ValueError(f"BOQ row {index} belongs to a different project")
        if str(row.get("review_status", "")).strip().upper() != "VERIFIED":
            raise ValueError(f"BOQ row {index} has not passed the required human review")
    existing = store.load_dataset(target_project, "boq")
    preserved = [
        row for row in existing
        if not (
            str(row.get("source_format", "")).strip().upper().endswith("_DRAWING_TAKEOFF_DRAFT")
            and str(row.get("drawing_sha256", "")).strip() == signature
            and str(row.get("drawing_page", "")).strip() == page
        )
    ]
    removed_count = len(existing) - len(preserved)
    candidate_rows = preserved + [dict(row) for row in rows]
    validation = store.validate_candidate_dataset(
        target_project, "boq", candidate_rows, mode="replace"
    )
    if validation["status"] == "INVALID":
        raise ValueError(
            "Revised drawing BOQ failed full-workspace validation: "
            + json.dumps(validation["issues"], ensure_ascii=False)
        )
    result = store.save_dataset(
        target_project, "boq", candidate_rows, mode="replace"
    )
    # Report the number of incoming reviewed rows, not the full preserved dataset.
    result["saved_count"] = len(rows)
    result["preserved_count"] = len(preserved)
    result["replaced_count"] = removed_count
    result["workspace_boq_count"] = len(preserved) + len(rows)
    return result

def parse_xer_tables(raw: bytes) -> dict[str, list[dict[str, str]]]:
    """Parse the tab-delimited %T/%F/%R tables from a Primavera P6 XER file."""
    if not isinstance(raw, (bytes, bytearray)):
        raise TypeError("XER upload must be bytes")
    if not raw:
        raise ValueError("XER file is empty")
    if len(raw) > MAX_XER_BYTES:
        raise ValueError("XER file exceeds the 30 MB import limit")
    text = bytes(raw).decode("latin-1", errors="replace")
    tables: dict[str, list[dict[str, str]]] = {}
    current: str | None = None
    fields: list[str] = []
    for line_number, line in enumerate(text.splitlines(), 1):
        if len(line) > MAX_XER_LINE_CHARS:
            raise ValueError(f"XER line {line_number} exceeds the supported line length.")
        parts = line.rstrip("\r\n").split("\t")
        if not parts:
            continue
        if parts[0] == "%T" and len(parts) > 1:
            current = parts[1].strip()
            if not current:
                raise ValueError("XER contains an empty table name")
            if current not in tables and len(tables) >= MAX_XER_TABLES:
                raise ValueError(f"XER exceeds the {MAX_XER_TABLES} table limit.")
            tables.setdefault(current, [])
            fields = []
        elif parts[0] == "%F" and current:
            fields = [value.strip() for value in parts[1:]]
            if len(fields) > MAX_XER_FIELDS:
                raise ValueError(f"XER table {current} exceeds the {MAX_XER_FIELDS} field limit.")
            folded = [field.casefold() for field in fields]
            if not fields or any(not field for field in fields) or len(folded) != len(set(folded)):
                raise ValueError(f"XER table {current} has blank or duplicate field names")
        elif parts[0] == "%R" and current and fields:
            values = parts[1:]
            if len(values) > len(fields) and any(value.strip() for value in values[len(fields):]):
                raise ValueError(f"XER table {current} contains a row wider than its field header")
            if len(values) < len(fields):
                values += [""] * (len(fields) - len(values))
            if len(tables[current]) >= MAX_XER_ROWS_PER_TABLE:
                raise ValueError(
                    f"XER table {current} exceeds the {MAX_XER_ROWS_PER_TABLE} row limit."
                )
            tables[current].append(dict(zip(fields, values[:len(fields)])))
    if not tables:
        raise ValueError("File does not contain recognizable Primavera XER tables")
    return tables


def list_xer_source_projects(raw: bytes) -> list[dict[str, str]]:
    """Return P6 source projects so multi-project XER files can be scoped safely."""
    tables = parse_xer_tables(raw)
    projects = tables.get("PROJECT", [])
    output = []
    seen = set()
    for row in projects:
        source_id = str(row.get("proj_id", "")).strip()
        if not source_id or source_id in seen:
            continue
        seen.add(source_id)
        output.append({
            "source_project_id": source_id,
            "project_name": str(row.get("proj_name") or row.get("proj_short_name") or source_id).strip(),
            "project_code": str(row.get("proj_short_name", "")).strip(),
        })
    if output:
        return output
    task_ids = sorted({
        str(row.get("proj_id", "")).strip()
        for row in tables.get("TASK", [])
        if str(row.get("proj_id", "")).strip()
    })
    return [
        {"source_project_id": value, "project_name": value, "project_code": value}
        for value in task_ids
    ]


def _first_date(*values: Any) -> str | None:
    for value in values:
        text = str(value or "").strip()
        if text and text.lower() not in {"nan", "nat", "none"}:
            candidate = text[:10]
            return candidate
    return None


def prepare_xer_workspace_import(
    raw: bytes,
    *,
    project_id: str,
    project_name: str,
    currency: str,
    source_project_id: str | None = None,
) -> dict[str, Any]:
    """Convert one selected P6 project into primary workspace dataset records."""
    target_id = str(project_id).strip()
    target_name = str(project_name).strip()
    project_currency = str(currency).strip().upper()
    if not target_id or not target_name or not project_currency:
        raise ValueError("Target Project ID, project name and currency are required")
    if len(project_currency) != 3 or not project_currency.isalpha():
        raise ValueError("Project currency must be a three-letter ISO currency code")

    tables = parse_xer_tables(raw)
    task_rows = tables.get("TASK", [])
    if not task_rows:
        raise ValueError("XER does not contain TASK activity records")
    available = list_xer_source_projects(raw)
    source_ids = sorted({
        str(row.get("proj_id", "")).strip()
        for row in task_rows
        if str(row.get("proj_id", "")).strip()
    })
    if source_project_id and source_ids:
        selected_source = str(source_project_id).strip()
        if selected_source not in source_ids:
            raise ValueError("Selected P6 source project does not match the TASK records")
    elif source_project_id and not source_ids:
        if len(available) > 1:
            raise ValueError(
                "XER has multiple PROJECT records but TASK rows omit proj_id; "
                "the source project cannot be safely isolated."
            )
        selected_source = ""
    elif len(source_ids) > 1 or (not source_ids and len(available) > 1):
        raise ValueError("XER contains multiple projects; select one P6 source project before importing")
    else:
        selected_source = source_ids[0] if source_ids else ""

    selected_tasks = [
        row for row in task_rows
        if not selected_source or str(row.get("proj_id", "")).strip() == selected_source
    ]
    if not selected_tasks:
        raise ValueError("Selected P6 source project contains no TASK records")
    task_id_values = [str(row.get("task_id", "")).strip() for row in selected_tasks]
    if any(not value for value in task_id_values) or len(task_id_values) != len(set(task_id_values)):
        raise ValueError("Selected P6 project contains blank or duplicate task IDs")
    activity_id_values = [
        str(row.get("task_code") or row.get("task_id") or "").strip()
        for row in selected_tasks
    ]
    if any(not value for value in activity_id_values) or len(activity_id_values) != len(set(activity_id_values)):
        raise ValueError("Selected P6 project contains blank or duplicate activity codes")
    task_ids = set(task_id_values)
    code_by_id = dict(zip(task_id_values, activity_id_values))
    predecessor_map: dict[str, list[str]] = {}
    relationship_map: dict[str, list[dict[str, Any]]] = {}
    seen_relationships: set[tuple[str, str, str, float]] = set()
    duplicate_relationship_count = 0
    relationship_type_count = {kind: 0 for kind in ("FS", "SS", "FF", "SF")}
    for relation in tables.get("TASKPRED", []):
        successor = str(relation.get("task_id", "")).strip()
        predecessor = str(relation.get("pred_task_id", "")).strip()
        if successor not in task_ids:
            continue
        if predecessor not in task_ids:
            raise ValueError(
                f"P6 activity {successor} references predecessor {predecessor} outside the selected project."
            )
        relation_type = str(relation.get("pred_type") or "PR_FS").strip().upper()
        if relation_type.startswith("PR_"):
            relation_type = relation_type[3:]
        if relation_type not in {"FS", "SS", "FF", "SF"}:
            raise ValueError(
                f"P6 relationship {predecessor} → {successor} has unknown type "
                f"{relation_type!r}; expected PR_FS, PR_SS, PR_FF or PR_SF."
            )
        raw_lag = relation.get("lag_hr_cnt", "0")
        try:
            lag_hours = float(raw_lag or 0)
        except (TypeError, ValueError):
            raise ValueError(
                f"P6 relationship {predecessor} → {successor} has an invalid lag."
            ) from None
        if not math.isfinite(lag_hours):
            raise ValueError(f"P6 relationship {predecessor} → {successor} has a non-finite lag.")
        signature = (successor, predecessor, relation_type, lag_hours)
        if signature in seen_relationships:
            duplicate_relationship_count += 1
            continue
        seen_relationships.add(signature)
        relationship_type_count[relation_type] += 1
        predecessor_code = code_by_id[predecessor]
        predecessor_map.setdefault(successor, [])
        if predecessor_code not in predecessor_map[successor]:
            predecessor_map[successor].append(predecessor_code)
        relationship_map.setdefault(successor, []).append({
            "predecessor_id": predecessor_code,
            "relationship_type": relation_type,
            "lag_days": lag_hours / 8.0,
            "lag_hours_source": lag_hours,
        })

    activities = []
    for index, row in enumerate(selected_tasks, 1):
        source_task_id = str(row.get("task_id", "")).strip()
        activity_id = str(row.get("task_code") or source_task_id).strip()
        if not activity_id:
            raise ValueError(f"XER task row {index} has no task_code or task_id")
        raw_hours = row.get("target_drtn_hr_cnt")
        if raw_hours in (None, ""):
            raw_hours = row.get("remain_drtn_hr_cnt")
        try:
            hours = float(raw_hours)
        except (TypeError, ValueError):
            raise ValueError(f"Activity {activity_id} has an invalid P6 duration in hours") from None
        if not math.isfinite(hours) or hours < 0:
            raise ValueError(f"Activity {activity_id} has an invalid P6 duration")
        activities.append({
            "project_id": target_id,
            "activity_id": activity_id,
            "activity_name": str(row.get("task_name") or activity_id).strip(),
            "wbs_id": str(row.get("wbs_id", "")).strip(),
            "duration_days": hours / 8.0,
            "planned_start": _first_date(row.get("target_start_date"), row.get("early_start_date")),
            "planned_finish": _first_date(row.get("target_end_date"), row.get("early_end_date")),
            "predecessor_ids": ",".join(predecessor_map.get(source_task_id, [])),
            "predecessor_relationships": relationship_map.get(source_task_id, []),
            "source_format": "PRIMAVERA_P6_XER",
            "source_task_id": source_task_id,
        })

    raw_wbs_rows = tables.get("PROJWBS", [])
    if len(available) > 1 and any(not str(row.get("proj_id", "")).strip() for row in raw_wbs_rows):
        raise ValueError(
            "XER has multiple projects but some WBS rows omit proj_id; "
            "WBS records cannot be safely isolated."
        )
    schedule_check = calculate_critical_path(activities)
    if schedule_check.get("status") != "ASSESSED":
        raise ValueError(
            "P6 activity dependency network is not a valid CPM network: "
            + "; ".join(schedule_check.get("issues", []))
        )

    wbs_rows = []
    for row in raw_wbs_rows:
        if selected_source and str(row.get("proj_id", "")).strip() not in {"", selected_source}:
            continue
        wbs_id = str(row.get("wbs_id", "")).strip()
        if not wbs_id:
            continue
        source_parent_id = str(row.get("parent_wbs_id", "")).strip()
        wbs_rows.append({
            "project_id": target_id,
            "wbs_id": wbs_id,
            "parent_wbs_id": source_parent_id,
            "wbs_name": str(row.get("wbs_name") or row.get("wbs_short_name") or wbs_id).strip(),
            "source_format": "PRIMAVERA_P6_XER",
        })

    wbs_id_values = [row["wbs_id"] for row in wbs_rows]
    if len(wbs_id_values) != len(set(wbs_id_values)):
        raise ValueError("Selected P6 project contains duplicate WBS IDs")
    wbs_ids = set(wbs_id_values)
    parent_by_wbs = {
        row["wbs_id"]: row["parent_wbs_id"]
        for row in wbs_rows
    }
    external_parent_count = 0
    for row in wbs_rows:
        parent_id = row["parent_wbs_id"]
        if parent_id in {"", "0"}:
            continue
        if parent_id not in wbs_ids:
            # XER exports may begin below a portfolio/project WBS that is not
            # included in the selected export. Preserve that source reference,
            # but make the first imported WBS a valid root in this workspace.
            row["external_parent_wbs_id"] = parent_id
            row["parent_wbs_id"] = ""
            external_parent_count += 1
    parent_by_wbs = {
        row["wbs_id"]: row["parent_wbs_id"]
        for row in wbs_rows
    }
    for wbs_id, parent_id in parent_by_wbs.items():
        if parent_id in {"", "0"}:
            continue
        visited = {wbs_id}
        current = parent_id
        while current:
            if current in visited:
                raise ValueError(f"P6 WBS hierarchy contains a cycle at {current}")
            visited.add(current)
            current = parent_by_wbs.get(current, "")
    if wbs_ids:
        missing_wbs = sorted({
            row["wbs_id"] for row in activities
            if row["wbs_id"] and row["wbs_id"] not in wbs_ids
        })
        if missing_wbs:
            raise ValueError("P6 activities reference WBS IDs not included in the selected project: " + ", ".join(missing_wbs[:10]))

    source_project = next(
        (row for row in available if row["source_project_id"] == selected_source),
        {},
    )
    master = {
        "project_id": target_id,
        "project_name": target_name or source_project.get("project_name") or target_id,
        "currency": project_currency,
        "source_format": "PRIMAVERA_P6_XER",
        "source_project_id": selected_source,
    }
    return {
        "project_master": [master],
        "wbs": wbs_rows,
        "activities": activities,
        "source_project_id": selected_source,
        "source_project_name": source_project.get("project_name", ""),
        "source_project_options": available,
        "counts": {
            "wbs": len(wbs_rows),
            "activities": len(activities),
            "external_parent_wbs": external_parent_count,
            "duplicate_relationships_removed": duplicate_relationship_count,
            "relationship_types": relationship_type_count,
        },
        "limitations": [
            *([f"Removed {duplicate_relationship_count} exact duplicate P6 predecessor link(s) from the import preview; source XER was not modified."] if duplicate_relationship_count else []),
            "P6 target duration hours and relationship lag hours are converted to nominal 8-hour days for workspace CPM.",
            "All four P6 relationship types (FS, SS, FF, SF) and signed lag/lead are retained in predecessor_relationships and used by workspace CPM.",
            "Calendars, holidays, constraints, resource leveling and native Primavera calendar semantics are not recalculated by this import.",
            "Imported P6 dates are source references; validate calendars and baseline meaning before using them for forecasts.",
            *([f"{external_parent_count} WBS record(s) reference parent IDs omitted from the selected XER export. They were imported as workspace roots; original IDs are preserved in external_parent_wbs_id."] if external_parent_count else []),
        ],
    }


def import_xer_to_workspace(
    store: ProjectStore,
    raw: bytes,
    *,
    project_id: str,
    project_name: str,
    currency: str,
    source_project_id: str | None = None,
    mode: str = "upsert",
) -> dict[str, Any]:
    """Atomically save Project Master, WBS and activities from one XER project."""
    prepared = prepare_xer_workspace_import(
        raw, project_id=project_id, project_name=project_name,
        currency=currency, source_project_id=source_project_id,
    )
    if mode not in {"upsert", "replace"}:
        raise ValueError("XER import mode must be upsert or replace")
    existing_wbs = store.load_dataset(project_id, "wbs")
    if mode == "replace" and existing_wbs and not prepared["wbs"]:
        raise ValueError(
            "Replace was blocked because the selected XER contains no WBS rows; "
            "the existing WBS dataset was left unchanged."
        )
    existing = store.load_dataset(project_id, "project_master")
    master = dict(existing[0]) if existing else {}
    existing_currency = str(master.get("currency", "")).strip().upper()
    incoming_currency = prepared["project_master"][0]["currency"]
    if existing_currency and existing_currency != incoming_currency:
        raise ValueError(
            f"Project currency is already {existing_currency}; XER import currency "
            f"{incoming_currency} does not match. Use a new Project ID or reconcile currency first."
        )
    master.update(prepared["project_master"][0])
    datasets = {
        "project_master": [master],
        "wbs": prepared["wbs"],
        "activities": prepared["activities"],
    }
    saved = store.save_datasets(project_id, datasets, mode=mode)
    return {**prepared, "saved": saved, "status": "COMMITTED"}


def _post_gemini_with_503_retry(endpoint: str, *, headers: dict[str, str], payload: dict[str, Any], timeout: float):
    """Retry transient Gemini capacity errors a small, bounded number of times."""
    for attempt in range(3):
        response = requests.post(
            endpoint, headers=headers, json=payload, timeout=timeout, stream=True
        )
        try:
            response.raise_for_status()
            return response
        except requests.HTTPError as exc:
            status_code = getattr(getattr(exc, "response", None), "status_code", None)
            close_response = getattr(response, "close", None)
            if callable(close_response):
                close_response()
            if status_code != 503 or attempt >= 2:
                raise
            time.sleep(2 ** attempt)
    raise RuntimeError("Gemini request retry loop ended unexpectedly")


def _normalize_drawing_takeoff_response(raw_text: str, provider: str) -> list[dict[str, Any]]:
    text = raw_text.strip()
    if text.startswith("```"):
        text = "\n".join(text.splitlines()[1:-1])
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        raise RuntimeError(f"{provider} returned unreadable drawing-analysis JSON.") from None
    if isinstance(data, dict) and isinstance(data.get("items"), list):
        data = data["items"]
    if not isinstance(data, list):
        raise RuntimeError(f"{provider} drawing response must contain a JSON array of items")
    if len(data) > MAX_DRAWING_TAKEOFF_ITEMS:
        raise RuntimeError(f"{provider} returned more than the {MAX_DRAWING_TAKEOFF_ITEMS} item review limit")

    def bounded_text(item: dict[str, Any], key: str, limit: int, index: int) -> str:
        value = item.get(key, "")
        if value is None:
            return ""
        if not isinstance(value, (str, int, float)) or isinstance(value, bool):
            raise RuntimeError(f"{provider} returned an invalid {key} value in item {index}")
        text_value = str(value).strip()
        if len(text_value) > limit:
            raise RuntimeError(f"{provider} {key} exceeds the {limit}-character review limit in item {index}")
        return text_value

    rows = []
    for index, item in enumerate(data, 1):
        if not isinstance(item, dict):
            raise RuntimeError(f"{provider} item {index} must be a JSON object")
        raw_quantity = item.get("quantity")
        quantity = None
        if raw_quantity not in (None, "") and not isinstance(raw_quantity, bool):
            try:
                parsed_quantity = float(raw_quantity)
                if math.isfinite(parsed_quantity) and parsed_quantity >= 0:
                    quantity = parsed_quantity
            except (OverflowError, TypeError, ValueError):
                pass
        confidence = bounded_text(item, "confidence", 20, index).title() or "Low"
        if confidence not in {"High", "Medium", "Low"}:
            confidence = "Low"
        dimensions = bounded_text(item, "dimensions", 1000, index)
        dimension_check = bounded_text(item, "dimension_check", 30, index).upper()
        if dimension_check not in {"PASS", "REVIEW", "NOT_AVAILABLE"}:
            dimension_check = "REVIEW"
        if quantity is None:
            dimension_check = "NOT_AVAILABLE" if not dimensions else "REVIEW"
        elif not dimensions:
            dimension_check = "REVIEW"
        rows.append({
            "item_code": bounded_text(item, "item_code", 120, index) or f"TAKEOFF-{index:03d}",
            "discipline": bounded_text(item, "discipline", 80, index),
            "description": bounded_text(item, "description", 1000, index),
            "unit": bounded_text(item, "unit", 40, index),
            "quantity": quantity,
            "dimensions": dimensions,
            "quantity_formula": bounded_text(item, "quantity_formula", 1000, index),
            "dimension_check": dimension_check,
            "drawing_reference": bounded_text(item, "drawing_reference", 160, index),
            "measurement_method": bounded_text(item, "measurement_method", 1000, index),
            "confidence": confidence,
            "assumptions": bounded_text(item, "assumptions", 2000, index),
            "review_status": "PENDING_REVIEW",
        })
    return rows


def analyze_drawing_page_with_gemini(
    image_bytes: bytes,
    api_key: str,
    *,
    model: str = "gemini-3.8-flash",
    timeout: float = 120,
) -> list[dict[str, Any]]:
    """Extract an explicitly labelled draft takeoff from one drawing page."""
    if not isinstance(image_bytes, (bytes, bytearray)) or not image_bytes:
        raise ValueError("Drawing page image is empty")
    if len(image_bytes) > MAX_DRAWING_IMAGE_BYTES:
        raise ValueError("Drawing page image exceeds the 12 MB limit")
    if not isinstance(api_key, str) or not api_key.strip():
        raise ValueError("GEMINI_API_KEY is required for drawing analysis")
    if not isinstance(model, str) or not model.strip():
        raise ValueError("Gemini model name is required")
    model_name = model.strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]+", model_name):
        raise ValueError("Gemini model name contains unsupported characters")
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        raise ValueError("timeout must be a finite positive number")
    try:
        numeric_timeout = float(timeout)
    except (OverflowError, TypeError, ValueError):
        raise ValueError("timeout must be a finite positive number") from None
    if not math.isfinite(numeric_timeout) or numeric_timeout <= 0:
        raise ValueError("timeout must be a finite positive number")

    if not bytes(image_bytes).startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Drawing page must be a PNG image.")

    prompt = (
        "You are a construction quantity surveyor. Inspect this engineering drawing page. "
        "Extract only items whose dimensions, counts, schedules or quantities are explicitly visible. "
        "Do not invent dimensions, scale, thickness, lengths or quantities. If a required dimension is "
        "missing, set quantity to null and explain what must be measured. Capture visible dimensions "
        "verbatim, state a transparent quantity_formula only when supported by those dimensions, and set "
        "dimension_check to PASS only when all required dimensions are explicitly visible; otherwise REVIEW "
        "or NOT_AVAILABLE. Include drawing_reference (grid/detail/section if visible). Return ONLY valid JSON: "
        "an array of objects with keys discipline,item_code,description,unit,quantity,dimensions,"
        "quantity_formula,dimension_check,drawing_reference,measurement_method,confidence,assumptions. "
        "Use SI units where supported. Confidence must be High, Medium or Low. "
        "Every quantity is a draft and must be checked by a human quantity surveyor."
    )
    endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
    try:
        request_payload = {
            "contents": [{
                "parts": [
                    {"text": prompt},
                    {"inline_data": {
                        "mime_type": "image/png",
                        "data": base64.b64encode(bytes(image_bytes)).decode("ascii"),
                    }},
                ],
            }],
            "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
        }
        response = _post_gemini_with_503_retry(
            endpoint,
            headers={"x-goog-api-key": api_key.strip()},
            payload=request_payload,
            timeout=numeric_timeout,
        )
        try:
            response.raise_for_status()
            headers = getattr(response, "headers", {}) or {}
            try:
                content_length = headers.get("Content-Length")
            except AttributeError:
                content_length = None
            declared_size = None
            if content_length is not None:
                try:
                    declared_size = int(content_length)
                except (TypeError, ValueError, OverflowError):
                    declared_size = None
            if declared_size is not None and declared_size > MAX_GEMINI_RESPONSE_CHARS:
                raise ValueError("Gemini drawing response exceeds the supported output limit")
            iter_content = getattr(response, "iter_content", None)
            if callable(iter_content):
                chunks = []
                response_size = 0
                for chunk in iter_content(chunk_size=64 * 1024):
                    if not chunk:
                        continue
                    response_size += len(chunk)
                    if response_size > MAX_GEMINI_RESPONSE_CHARS:
                        raise ValueError("Gemini drawing response exceeds the supported output limit")
                    chunks.append(chunk)
                payload = json.loads(b"".join(chunks).decode("utf-8"))
            else:
                # Lightweight compatibility for test doubles; real requests responses stream above.
                payload = response.json()
            raw_text = payload["candidates"][0]["content"]["parts"][0]["text"]
            if not isinstance(raw_text, str) or len(raw_text) > MAX_GEMINI_RESPONSE_CHARS:
                raise ValueError("Gemini drawing response exceeds the supported output limit")
            text = raw_text.strip()
        finally:
            close_response = getattr(response, "close", None)
            if callable(close_response):
                close_response()
    except requests.HTTPError as exc:
        status_code = getattr(getattr(exc, "response", None), "status_code", None)
        provider_message = ""
        error_response = getattr(exc, "response", None)
        if error_response is not None:
            try:
                error_payload = error_response.json()
                error_data = error_payload.get("error", {}) if isinstance(error_payload, dict) else {}
                if isinstance(error_data, dict):
                    provider_message = str(error_data.get("message") or error_data.get("status") or "")
            except (ValueError, TypeError, AttributeError):
                provider_message = ""
        provider_message = provider_message.replace(api_key.strip(), "[REDACTED]").strip()
        provider_message = " ".join(provider_message.split())[:500]
        status_label = f"HTTP {status_code}" if status_code else "HTTP request rejected"
        detail = f": {provider_message}" if provider_message else ""
        raise RuntimeError(f"Gemini drawing analysis failed ({status_label}){detail}") from None
    except requests.Timeout:
        raise RuntimeError(
            f"Gemini drawing analysis failed: request timed out after {numeric_timeout:g} seconds."
        ) from None
    except requests.ConnectionError:
        raise RuntimeError(
            "Gemini drawing analysis failed: cannot connect to Google Gemini API. Check internet/proxy access."
        ) from None
    except requests.RequestException as exc:
        detail = " ".join(str(exc).replace(api_key.strip(), "[REDACTED]").split())[:300]
        suffix = f": {detail}" if detail else ""
        raise RuntimeError(f"Gemini drawing analysis failed: network request error{suffix}") from None
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        raise RuntimeError(
            "Gemini drawing analysis failed: provider response was invalid, incomplete, or exceeded the response limit."
        ) from None
    return _normalize_drawing_takeoff_response(text, "Gemini")

def analyze_drawing_page_with_groq(
    image_bytes: bytes,
    api_key: str,
    *,
    model: str = "qwen/qwen3.8-27b",
    timeout: float = 120,
) -> list[dict[str, Any]]:
    """Create a conservative, human-reviewable BOQ takeoff draft using Groq Vision."""
    if not isinstance(image_bytes, (bytes, bytearray)) or not image_bytes:
        raise ValueError("Drawing page image is empty")
    if len(image_bytes) > MAX_DRAWING_IMAGE_BYTES:
        raise ValueError("Drawing page image exceeds the 12 MB limit")
    if not isinstance(api_key, str) or not api_key.strip():
        raise ValueError("GROQ_API_KEY is required for drawing analysis")
    if not isinstance(model, str) or not re.fullmatch(r"[A-Za-z0-9._/-]+", model.strip()):
        raise ValueError("Groq vision model name is invalid")
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(float(timeout)) or float(timeout) <= 0:
        raise ValueError("timeout must be a finite positive number")
    if not bytes(image_bytes).startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Drawing page must be a PNG image.")

    prompt = (
        "You are a construction quantity surveyor reviewing one engineering drawing page. "
        "Extract only items whose dimensions, counts, schedules or quantities are explicitly visible. "
        "Do not invent dimensions, scale, thickness, lengths or quantities. If a required dimension is "
        "missing, set quantity to null and explain what must be measured. Capture visible dimensions "
        "verbatim, state a transparent quantity_formula only when supported by those dimensions, and set "
        "dimension_check to PASS only when all required dimensions are explicitly visible; otherwise REVIEW "
        "or NOT_AVAILABLE. Include drawing_reference (grid/detail/section if visible). Return a JSON object "
        "with one key named items whose value is an array. Each item must have keys discipline,item_code,"
        "description,unit,quantity,dimensions,quantity_formula,dimension_check,drawing_reference,"
        "measurement_method,confidence,assumptions. Use SI units where supported. "
        "Confidence must be High, Medium or Low. Every quantity is a draft and must be checked by a human QS."
    )
    encoded = base64.b64encode(bytes(image_bytes)).decode("ascii")
    try:
        response = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key.strip()}"},
            json={
                "model": model.strip(),
                "messages": [{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {
                            "url": f"data:image/png;base64,{encoded}"
                        }},
                    ],
                }],
                "temperature": 0.1,
                "max_completion_tokens": 4096,
                "response_format": {"type": "json_object"},
            },
            timeout=float(timeout),
        )
        response.raise_for_status()
        payload = response.json()
        raw_text = payload["choices"][0]["message"]["content"]
        if not isinstance(raw_text, str) or len(raw_text) > MAX_GEMINI_RESPONSE_CHARS:
            raise ValueError("Groq drawing response exceeds the supported output limit")
    except requests.HTTPError as exc:
        error_response = getattr(exc, "response", None)
        status_code = getattr(error_response, "status_code", None)
        provider_message = ""
        if error_response is not None:
            try:
                error_payload = error_response.json()
                error_data = error_payload.get("error", {}) if isinstance(error_payload, dict) else {}
                if isinstance(error_data, dict):
                    provider_message = str(error_data.get("message") or error_data.get("code") or "")
            except (ValueError, TypeError, AttributeError):
                pass
        provider_message = " ".join(provider_message.replace(api_key.strip(), "[REDACTED]").split())[:500]
        detail = f": {provider_message}" if provider_message else ""
        status_label = f"HTTP {status_code}" if status_code else "HTTP request rejected"
        raise RuntimeError(f"Groq drawing analysis failed ({status_label}){detail}") from None
    except requests.Timeout:
        raise RuntimeError(f"Groq drawing analysis failed: request timed out after {float(timeout):g} seconds.") from None
    except requests.ConnectionError:
        raise RuntimeError("Groq drawing analysis failed: cannot connect to Groq API. Check internet/proxy access.") from None
    except requests.RequestException:
        raise RuntimeError("Groq drawing analysis failed: network request error.") from None
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        raise RuntimeError("Groq drawing analysis failed: provider response was invalid, incomplete, or exceeded the response limit.") from None
    return _normalize_drawing_takeoff_response(raw_text, "Groq")

def analyze_drawing_page_with_qwen(
    image_bytes: bytes,
    api_key: str,
    *,
    model: str = "qwen3-vl-plus",
    timeout: float = 120,
) -> list[dict[str, Any]]:
    """Create a conservative BOQ takeoff draft using Alibaba Cloud Qwen Vision."""
    if not isinstance(image_bytes, (bytes, bytearray)) or not image_bytes:
        raise ValueError("Drawing page image is empty")
    if len(image_bytes) > MAX_DRAWING_IMAGE_BYTES:
        raise ValueError("Drawing page image exceeds the 12 MB limit")
    if not isinstance(api_key, str) or not api_key.strip():
        raise ValueError("DASHSCOPE_API_KEY is required for Qwen drawing analysis")
    if not isinstance(model, str) or not re.fullmatch(r"[A-Za-z0-9._-]+", model.strip()):
        raise ValueError("Qwen vision model name is invalid")
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(float(timeout)) or float(timeout) <= 0:
        raise ValueError("timeout must be a finite positive number")
    if not bytes(image_bytes).startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Drawing page must be a PNG image.")

    prompt = (
        "You are a senior construction quantity surveyor reviewing one engineering drawing page. "
        "Extract only BOQ items whose dimensions, counts, schedules or quantities are explicitly visible. "
        "Read drawing notes, dimensions, section markers and schedules carefully. Do not infer a scale "
        "or invent dimensions, thicknesses, lengths or quantities. If a required dimension is missing, "
        "set quantity to null and explain what must be measured. Return ONLY a JSON object with one key "
        "named items whose value is an array. Each item must have keys discipline,item_code,description,"
        "unit,quantity,measurement_method,confidence,assumptions. Use SI units where supported. "
        "Confidence must be High, Medium or Low. Every quantity is a draft requiring human QS verification."
    )
    encoded = base64.b64encode(bytes(image_bytes)).decode("ascii")
    endpoint = "https://dashscope-intl.aliyuncs.com/compatible-mode/v1/chat/completions"
    try:
        response = requests.post(
            endpoint,
            headers={"Authorization": f"Bearer {api_key.strip()}", "Content-Type": "application/json"},
            json={
                "model": model.strip(),
                "messages": [{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {
                            "url": f"data:image/png;base64,{encoded}"
                        }},
                    ],
                }],
                "temperature": 0.1,
                "max_tokens": 4096,
                "response_format": {"type": "json_object"},
            },
            timeout=float(timeout),
        )
        response.raise_for_status()
        payload = response.json()
        raw_text = payload["choices"][0]["message"]["content"]
        if not isinstance(raw_text, str) or len(raw_text) > MAX_GEMINI_RESPONSE_CHARS:
            raise ValueError("Qwen drawing response exceeds the supported output limit")
    except requests.HTTPError as exc:
        error_response = getattr(exc, "response", None)
        status_code = getattr(error_response, "status_code", None)
        provider_message = ""
        if error_response is not None:
            try:
                error_payload = error_response.json()
                error_data = error_payload.get("error", {}) if isinstance(error_payload, dict) else {}
                if isinstance(error_data, dict):
                    provider_message = str(error_data.get("message") or error_data.get("code") or "")
            except (ValueError, TypeError, AttributeError):
                pass
        provider_message = " ".join(provider_message.replace(api_key.strip(), "[REDACTED]").split())[:500]
        detail = f": {provider_message}" if provider_message else ""
        status_label = f"HTTP {status_code}" if status_code else "HTTP request rejected"
        raise RuntimeError(f"Alibaba Qwen drawing analysis failed ({status_label}){detail}") from None
    except requests.Timeout:
        raise RuntimeError(f"Alibaba Qwen drawing analysis failed: request timed out after {float(timeout):g} seconds.") from None
    except requests.ConnectionError:
        raise RuntimeError("Alibaba Qwen drawing analysis failed: cannot connect to Alibaba Cloud Model Studio. Check internet access and API region.") from None
    except requests.RequestException:
        raise RuntimeError("Alibaba Qwen drawing analysis failed: network request error.") from None
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        raise RuntimeError("Alibaba Qwen drawing analysis failed: provider response was invalid or exceeded the response limit.") from None
    return _normalize_drawing_takeoff_response(raw_text, "Alibaba Qwen")

