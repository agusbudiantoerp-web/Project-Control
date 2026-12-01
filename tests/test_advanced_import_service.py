import pytest

import ai_project_control.advanced_import_service as import_service

from ai_project_control.advanced_import_service import (
    analyze_drawing_page_with_gemini,
    analyze_drawing_page_with_groq,
    analyze_drawing_page_with_qwen,
    import_xer_to_workspace,
    list_xer_source_projects,
    list_project_wbs_ids,
    prepare_xer_workspace_import,
)
from ai_project_control.project_store import ProjectStore


SINGLE_PROJECT_XER = b"""%T\tPROJECT
%F\tproj_id\tproj_short_name\tproj_name
%R\tP6-1\tP6-CODE\tPlant Upgrade
%T\tPROJWBS
%F\tproj_id\twbs_id\tparent_wbs_id\twbs_name
%R\tP6-1\tW1\t\tCivil Works
%T\tTASK
%F\tproj_id\ttask_id\ttask_code\ttask_name\twbs_id\ttarget_drtn_hr_cnt\ttarget_start_date\ttarget_end_date
%R\tP6-1\tT1\tA1\tExcavate\tW1\t80\t2026-01-01 08:00\t2026-01-10 17:00
%R\tP6-1\tT2\tA2\tPour Concrete\tW1\t40\t2026-01-11 08:00\t2026-01-15 17:00
%T\tTASKPRED
%F\tproj_id\ttask_id\tpred_task_id
%R\tP6-1\tT2\tT1
"""


def test_lists_p6_source_projects_and_prepares_workspace_records():
    projects = list_xer_source_projects(SINGLE_PROJECT_XER)
    assert projects == [{
        "source_project_id": "P6-1",
        "project_name": "Plant Upgrade",
        "project_code": "P6-CODE",
    }]
    prepared = prepare_xer_workspace_import(
        SINGLE_PROJECT_XER,
        project_id="P1",
        project_name="Plant Upgrade",
        currency="IDR",
        source_project_id="P6-1",
    )
    assert prepared["counts"]["wbs"] == 1
    assert prepared["counts"]["activities"] == 2
    assert prepared["counts"]["relationship_types"]["FS"] == 1
    assert prepared["activities"][0]["duration_days"] == 10
    assert prepared["activities"][1]["duration_days"] == 5
    assert prepared["activities"][1]["predecessor_ids"] == "A1"


def test_xer_import_commits_all_datasets_and_preserves_existing_bac(tmp_path):
    store = ProjectStore(tmp_path / "workspace.sqlite3")
    store.save_dataset("P1", "project_master", [{
        "project_id": "P1", "project_name": "Existing Name",
        "currency": "IDR", "BAC": 500000,
    }])
    result = import_xer_to_workspace(
        store, SINGLE_PROJECT_XER,
        project_id="P1", project_name="Plant Upgrade",
        currency="IDR", source_project_id="P6-1",
    )
    assert result["status"] == "COMMITTED"
    master = store.load_dataset("P1", "project_master")[0]
    assert master["BAC"] == 500000
    assert master["project_name"] == "Plant Upgrade"
    assert len(store.load_dataset("P1", "wbs")) == 1
    activities = store.load_dataset("P1", "activities")
    assert len(activities) == 2
    assert store.validate_workspace("P1")["status"] == "VALID"


def test_xer_with_multiple_projects_requires_explicit_source_selection():
    multi = SINGLE_PROJECT_XER.replace(
        b"%R\tP6-1\tT2\tA2\tPour Concrete\tW1\t40\t2026-01-11 08:00\t2026-01-15 17:00",
        b"%R\tP6-1\tT2\tA2\tPour Concrete\tW1\t40\t2026-01-11 08:00\t2026-01-15 17:00\n"
        b"%R\tP6-2\tT3\tB1\tOther Project Task\tW2\t16\t2026-02-01 08:00\t2026-02-02 17:00",
    )
    with pytest.raises(ValueError, match="multiple projects"):
        prepare_xer_workspace_import(
            multi, project_id="P1", project_name="Plant Upgrade", currency="IDR"
        )


def test_xer_rejects_missing_or_invalid_task_duration():
    invalid = SINGLE_PROJECT_XER.replace(b"\t80\t2026-01-01", b"\tbad\t2026-01-01")
    with pytest.raises(ValueError, match="invalid P6 duration"):
        prepare_xer_workspace_import(
            invalid, project_id="P1", project_name="Plant Upgrade",
            currency="IDR", source_project_id="P6-1",
        )


def test_gemini_drawing_service_validates_inputs_before_network():
    with pytest.raises(ValueError, match="image is empty"):
        analyze_drawing_page_with_gemini(b"", "secret")
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        analyze_drawing_page_with_gemini(b"png", "")
    with pytest.raises(ValueError, match="finite positive"):
        analyze_drawing_page_with_gemini(b"png", "secret", timeout=float("inf"))


def test_multi_project_xer_without_task_project_ids_is_rejected():
    multi = SINGLE_PROJECT_XER.replace(
        b"%R\tP6-1\tP6-CODE\tPlant Upgrade",
        b"%R\tP6-1\tP6-CODE\tPlant Upgrade\n%R\tP6-2\tP6-OTHER\tOther Project",
    ).replace(
        b"%F\tproj_id\ttask_id",
        b"%F\ttask_id",
    ).replace(
        b"%R\tP6-1\tT1\tA1",
        b"%R\tT1\tA1",
    ).replace(
        b"%R\tP6-1\tT2\tA2",
        b"%R\tT2\tA2",
    ).replace(
        b"%R\tP6-1\tT2\tT1",
        b"%R\tT2\tT1",
    )
    with pytest.raises(ValueError, match="cannot be safely isolated"):
        prepare_xer_workspace_import(
            multi, project_id="P1", project_name="Plant Upgrade",
            currency="IDR", source_project_id="P6-1",
        )


def test_xer_import_cannot_change_existing_project_currency(tmp_path):
    store = ProjectStore(tmp_path / "workspace.sqlite3")
    store.save_dataset("P1", "project_master", [{
        "project_id": "P1", "project_name": "Plant Upgrade", "currency": "IDR",
    }])
    with pytest.raises(ValueError, match="does not match"):
        import_xer_to_workspace(
            store, SINGLE_PROJECT_XER,
            project_id="P1", project_name="Plant Upgrade",
            currency="USD", source_project_id="P6-1",
        )
    assert store.load_dataset("P1", "wbs") == []
    assert store.load_dataset("P1", "activities") == []


def test_xer_import_supports_non_finish_to_start_relationships():
    supported = SINGLE_PROJECT_XER.replace(
        b"%F\tproj_id\ttask_id\tpred_task_id\n%R\tP6-1\tT2\tT1",
        b"%F\tproj_id\ttask_id\tpred_task_id\tpred_type\tlag_hr_cnt\n"
        b"%R\tP6-1\tT2\tT1\tPR_SS\t0",
    )
    prepared = prepare_xer_workspace_import(
        supported, project_id="P1", project_name="Plant Upgrade",
        currency="IDR", source_project_id="P6-1",
    )
    successor = next(row for row in prepared["activities"] if row["activity_id"] == "A2")
    assert successor["predecessor_relationships"][0]["relationship_type"] == "SS"
    assert successor["predecessor_relationships"][0]["lag_days"] == 0
    assert prepared["counts"]["relationship_types"]["SS"] == 1


def test_xer_import_supports_nonzero_relationship_lags():
    lagged = SINGLE_PROJECT_XER.replace(
        b"%F\tproj_id\ttask_id\tpred_task_id\n%R\tP6-1\tT2\tT1",
        b"%F\tproj_id\ttask_id\tpred_task_id\tpred_type\tlag_hr_cnt\n"
        b"%R\tP6-1\tT2\tT1\tPR_FS\t8",
    )
    prepared = prepare_xer_workspace_import(
        lagged, project_id="P1", project_name="Plant Upgrade",
        currency="IDR", source_project_id="P6-1",
    )
    successor = next(row for row in prepared["activities"] if row["activity_id"] == "A2")
    assert successor["predecessor_relationships"][0]["lag_days"] == 1
    assert successor["predecessor_relationships"][0]["lag_hours_source"] == 8


def test_xer_import_preserves_parent_reference_when_export_omits_external_root():
    source = SINGLE_PROJECT_XER.replace(
        b"%R\tP6-1\tW1\t\tCivil Works",
        b"%R\tP6-1\tW1\tEXTERNAL-ROOT\tCivil Works",
    )
    prepared = prepare_xer_workspace_import(
        source, project_id="P1", project_name="Plant Upgrade",
        currency="IDR", source_project_id="P6-1",
    )
    assert prepared["wbs"] == [{
        "project_id": "P1",
        "wbs_id": "W1",
        "parent_wbs_id": "",
        "external_parent_wbs_id": "EXTERNAL-ROOT",
        "wbs_name": "Civil Works",
        "source_format": "PRIMAVERA_P6_XER",
    }]
    assert prepared["counts"]["external_parent_wbs"] == 1
    assert any("EXTERNAL-ROOT" in item or "external_parent_wbs_id" in item
               for item in prepared["limitations"])


def test_qwen_alibaba_vision_returns_normalized_pending_review_rows(monkeypatch):
    class Response:
        def raise_for_status(self):
            pass
        def json(self):
            return {"choices": [{"message": {"content":
                '{"items":[{"description":"Concrete footing","unit":"m3","quantity":3,"confidence":"High"}]}'
            }}]}

    captured = {}
    def fake_post(url, **kwargs):
        captured["url"] = url
        captured["kwargs"] = kwargs
        return Response()

    monkeypatch.setattr(import_service.requests, "post", fake_post)
    rows = analyze_drawing_page_with_qwen(b"\x89PNG\r\n\x1a\nimage", "dashscope-secret")
    assert captured["url"] == "https://dashscope-intl.aliyuncs.com/compatible-mode/v1/chat/completions"
    assert captured["kwargs"]["json"]["model"] == "qwen3-vl-plus"
    assert captured["kwargs"]["headers"]["Authorization"] == "Bearer dashscope-secret"
    assert rows[0]["description"] == "Concrete footing"
    assert rows[0]["review_status"] == "PENDING_REVIEW"
    assert rows[0]["quantity"] == 3


def test_groq_vision_returns_normalized_pending_review_rows(monkeypatch):
    class Response:
        def raise_for_status(self):
            pass
        def json(self):
            return {"choices": [{"message": {"content":
                '{"items":[{"description":"Concrete footing","unit":"m3","quantity":3,"confidence":"High"}]}'
            }}]}

    captured = {}
    def fake_post(url, **kwargs):
        captured["url"] = url
        captured["kwargs"] = kwargs
        return Response()

    monkeypatch.setattr(import_service.requests, "post", fake_post)
    rows = analyze_drawing_page_with_groq(b"\x89PNG\r\n\x1a\nimage", "groq-secret")
    assert captured["url"].endswith("/chat/completions")
    assert captured["kwargs"]["json"]["model"] == "qwen/qwen3.8-27b"
    assert captured["kwargs"]["headers"]["Authorization"] == "Bearer groq-secret"
    assert rows[0]["description"] == "Concrete footing"
    assert rows[0]["review_status"] == "PENDING_REVIEW"
    assert rows[0]["quantity"] == 3

def test_gemini_retries_transient_503_then_succeeds(monkeypatch):
    import requests

    class Response:
        def __init__(self, status_code=200, payload=None):
            self.status_code = status_code
            self.payload = payload or {
                "candidates": [{"content": {"parts": [{
                    "text": '[{"description":"Concrete footing","unit":"m3","quantity":3}]'
                }]}}]
            }
            self.closed = False

        def raise_for_status(self):
            if self.status_code >= 400:
                raise requests.HTTPError("service unavailable", response=self)

        def json(self):
            return self.payload

        def close(self):
            self.closed = True

    responses = [Response(503), Response(200)]
    calls = []
    def fake_post(*args, **kwargs):
        calls.append(1)
        return responses.pop(0)

    monkeypatch.setattr(import_service.requests, "post", fake_post)
    monkeypatch.setattr(import_service.time, "sleep", lambda seconds: None)
    rows = analyze_drawing_page_with_gemini(
        b"\x89PNG\r\n\x1a\nimage", "test-key"
    )
    assert len(calls) == 2
    assert rows[0]["quantity"] == 3


def test_gemini_stops_after_three_503_responses(monkeypatch):
    import requests

    class Response:
        status_code = 503
        def raise_for_status(self):
            raise requests.HTTPError("service unavailable", response=self)
        def close(self):
            pass
        def json(self):
            return {"error": {"message": "backend overloaded"}}

    calls = []
    monkeypatch.setattr(import_service.requests, "post", lambda *args, **kwargs: (calls.append(1) or Response()))
    monkeypatch.setattr(import_service.time, "sleep", lambda seconds: None)
    with pytest.raises(RuntimeError, match=r"HTTP 503"):
        analyze_drawing_page_with_gemini(b"\x89PNG\r\n\x1a\nimage", "test-key")
    assert len(calls) == 3


def test_gemini_http_error_exposes_safe_provider_diagnostic(monkeypatch):
    import requests

    class Response:
        status_code = 403

        def json(self):
            return {"error": {"status": "PERMISSION_DENIED", "message": "API key lacks access"}}

        def close(self):
            pass

        def raise_for_status(self):
            raise requests.HTTPError("403 Client Error", response=self)

    monkeypatch.setattr(import_service.requests, "post", lambda *args, **kwargs: Response())
    with pytest.raises(RuntimeError, match=r"HTTP 403\): API key lacks access") as error:
        analyze_drawing_page_with_gemini(b"\x89PNG\r\n\x1a\nimage", "secret-key")
    assert "secret-key" not in str(error.value)


def test_gemini_timeout_has_actionable_diagnostic(monkeypatch):
    import requests

    def fail_post(*args, **kwargs):
        raise requests.Timeout("timed out")

    monkeypatch.setattr(import_service.requests, "post", fail_post)
    with pytest.raises(RuntimeError, match="timed out after 120 seconds"):
        analyze_drawing_page_with_gemini(b"\x89PNG\r\n\x1a\nimage", "test-key")


def test_gemini_drawing_response_becomes_pending_review_rows(monkeypatch):
    import ai_project_control.advanced_import_service as service

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "candidates": [{
                    "content": {"parts": [{
                        "text": '[{"item_code":"C-01","description":"Concrete slab",'
                                '"unit":"m3","quantity":"12.5","confidence":"High"}]'
                    }]}
                }]
            }

    def fake_post(*args, **kwargs):
        assert kwargs["headers"]["x-goog-api-key"] == "test-key"
        assert kwargs["timeout"] == 120.0
        return Response()

    monkeypatch.setattr(service.requests, "post", fake_post)
    rows = service.analyze_drawing_page_with_gemini(b"\x89PNG\r\n\x1a\nfake-png", "test-key")
    assert rows[0]["quantity"] == 12.5
    assert rows[0]["confidence"] == "High"
    assert rows[0]["review_status"] == "PENDING_REVIEW"


def test_gemini_invalid_quantity_remains_blank_for_human_review(monkeypatch):
    import ai_project_control.advanced_import_service as service

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "candidates": [{
                    "content": {"parts": [{
                        "text": '[{"description":"Unknown quantity","unit":"m","quantity":"unknown"}]'
                    }]}
                }]
            }

    monkeypatch.setattr(service.requests, "post", lambda *args, **kwargs: Response())
    rows = service.analyze_drawing_page_with_gemini(b"\x89PNG\r\n\x1a\nfake-png", "test-key")
    assert rows[0]["quantity"] is None
    assert rows[0]["review_status"] == "PENDING_REVIEW"


def test_xer_import_rejects_cyclic_activity_dependencies():
    cyclic = SINGLE_PROJECT_XER + "%R\tP6-1\tT1\tT2\n".encode("ascii")
    with pytest.raises(ValueError, match="valid CPM network"):
        prepare_xer_workspace_import(
            cyclic, project_id="P1", project_name="Plant Upgrade",
            currency="IDR", source_project_id="P6-1",
        )


def test_gemini_rejects_model_name_with_path_or_url_characters():
    with pytest.raises(ValueError, match="unsupported characters"):
        analyze_drawing_page_with_gemini(b"png", "test-key", model="../other/model")


def test_gemini_rejects_non_string_or_oversized_response_text(monkeypatch):
    import ai_project_control.advanced_import_service as service

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": "x" * 1_000_001}]}}]}

    monkeypatch.setattr(service.requests, "post", lambda *args, **kwargs: Response())
    with pytest.raises(RuntimeError, match="drawing analysis failed"):
        analyze_drawing_page_with_gemini(b"\x89PNG\r\n\x1a\nfake-png", "test-key")


def test_gemini_rejects_takeoff_response_over_review_limit(monkeypatch):
    import json
    import ai_project_control.advanced_import_service as service

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"candidates": [{"content": {"parts": [{
                "text": json.dumps([{"description": "Item"}] * 501)
            }]}}]}

    monkeypatch.setattr(service.requests, "post", lambda *args, **kwargs: Response())
    with pytest.raises(RuntimeError, match="review limit"):
        analyze_drawing_page_with_gemini(b"\x89PNG\r\n\x1a\nfake-png", "test-key")


def test_xer_parser_enforces_table_limit(monkeypatch):
    monkeypatch.setattr(import_service, "MAX_XER_TABLES", 1)
    raw = b"%T\tONE\n%F\tid\n%R\t1\n%T\tTWO\n%F\tid\n%R\t2\n"
    with pytest.raises(ValueError, match="table limit"):
        import_service.parse_xer_tables(raw)


def test_xer_parser_enforces_field_limit(monkeypatch):
    monkeypatch.setattr(import_service, "MAX_XER_FIELDS", 1)
    raw = b"%T\tTASK\n%F\tid\tname\n%R\t1\tA\n"
    with pytest.raises(ValueError, match="field limit"):
        import_service.parse_xer_tables(raw)


def test_xer_parser_enforces_row_limit(monkeypatch):
    monkeypatch.setattr(import_service, "MAX_XER_ROWS_PER_TABLE", 1)
    raw = b"%T\tTASK\n%F\tid\n%R\t1\n%R\t2\n"
    with pytest.raises(ValueError, match="row limit"):
        import_service.parse_xer_tables(raw)


def test_xer_parser_enforces_line_length_limit(monkeypatch):
    monkeypatch.setattr(import_service, "MAX_XER_LINE_CHARS", 6)
    raw = b"%T\tTASK\n"
    with pytest.raises(ValueError, match="line length"):
        import_service.parse_xer_tables(raw)


@pytest.mark.parametrize("timeout", [0, -1, float("inf"), float("nan"), True, 10**1000])
def test_gemini_rejects_invalid_timeout_values(timeout):
    with pytest.raises(ValueError, match="finite positive"):
        import_service.analyze_drawing_page_with_gemini(
            b"\x89PNG\r\n\x1a\nfake-png", "test-key", timeout=timeout
        )


def test_gemini_rejects_non_object_takeoff_rows(monkeypatch):
    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": '[{"description":"ok"}, "bad-row"]' }]}}]}

    monkeypatch.setattr(import_service.requests, "post", lambda *args, **kwargs: Response())
    with pytest.raises(RuntimeError, match="item 2 must be a JSON object"):
        import_service.analyze_drawing_page_with_gemini(
            b"\x89PNG\r\n\x1a\nfake-png", "test-key"
        )


def test_gemini_rejects_nested_or_oversized_takeoff_text(monkeypatch):
    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"candidates": [{"content": {"parts": [{
                "text": '[{"description":{"unexpected":"object"}}]'
            }]}}]}

    monkeypatch.setattr(import_service.requests, "post", lambda *args, **kwargs: Response())
    with pytest.raises(RuntimeError, match="invalid description"):
        import_service.analyze_drawing_page_with_gemini(
            b"\x89PNG\r\n\x1a\nfake-png", "test-key"
        )


def test_xer_import_rejects_duplicate_wbs_ids():
    duplicate = SINGLE_PROJECT_XER.replace(
        b"%T\tTASK\n",
        b"%R\tP6-1\tW1\t\tDuplicate WBS\n%T\tTASK\n",
    )
    with pytest.raises(ValueError, match="duplicate WBS IDs"):
        import_service.prepare_xer_workspace_import(
            duplicate, project_id="P1", project_name="Plant Upgrade",
            currency="IDR", source_project_id="P6-1",
        )


def test_xer_replace_does_not_clear_existing_wbs_when_source_has_none():
    class Store:
        def __init__(self):
            self.saved = None

        def load_dataset(self, project_id, dataset):
            if dataset == "wbs":
                return [{"wbs_id": "KEEP"}]
            return []

        def save_datasets(self, project_id, datasets, mode):
            self.saved = (project_id, datasets, mode)
            return {"project_id": project_id}

    store = Store()
    source_without_wbs = SINGLE_PROJECT_XER.replace(
        b"%T\tPROJWBS\n%F\tproj_id\twbs_id\tparent_wbs_id\twbs_name\n"
        b"%R\tP6-1\tW1\t\tCivil Works\n",
        b"",
    )
    with pytest.raises(ValueError, match="existing WBS dataset was left unchanged"):
        import_service.import_xer_to_workspace(
            store, source_without_wbs, project_id="P1",
            project_name="Plant Upgrade", currency="IDR",
            source_project_id="P6-1", mode="replace",
        )
    assert store.saved is None


def test_gemini_rejects_oversized_description_and_invalid_confidence(monkeypatch):
    import json

    class Response:
        def __init__(self, payload):
            self.payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": json.dumps(self.payload)}]}}]}

    payloads = [
        [{"description": "D" * 1001}],
        [{"description": "valid", "confidence": {"unexpected": "object"}}],
    ]
    for payload in payloads:
        monkeypatch.setattr(
            import_service.requests, "post",
            lambda *args, _payload=payload, **kwargs: Response(_payload),
        )
        with pytest.raises(RuntimeError):
            import_service.analyze_drawing_page_with_gemini(
                b"\x89PNG\r\n\x1a\nfake-png", "test-key"
            )


def test_gemini_handles_huge_numeric_quantity_as_unavailable(monkeypatch):
    import json

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            huge_quantity = 10 ** 1000
            return {"candidates": [{"content": {"parts": [{
                "text": json.dumps([{"description": "Unknown scale", "quantity": huge_quantity}])
            }]}}]}

    monkeypatch.setattr(import_service.requests, "post", lambda *args, **kwargs: Response())
    rows = import_service.analyze_drawing_page_with_gemini(
        b"\x89PNG\r\n\x1a\nfake-png", "test-key"
    )
    assert rows[0]["quantity"] is None
    assert rows[0]["review_status"] == "PENDING_REVIEW"


def test_list_project_wbs_ids_reads_project_store_records(tmp_path):
    store = ProjectStore(tmp_path / "workspace.sqlite3")
    store.save_dataset("P1", "project_master", [{"project_id": "P1", "project_name": "Project"}])
    store.save_dataset("P1", "wbs", [
        {"project_id": "P1", "wbs_id": "W-02"},
        {"project_id": "P1", "wbs_id": "W-01"},
    ])
    assert list_project_wbs_ids(store, "P1") == ["W-01", "W-02"]


def test_gemini_streamed_response_is_bounded_and_closed(monkeypatch):
    import json
    import ai_project_control.advanced_import_service as service

    payload = json.dumps({
        "candidates": [{
            "content": {"parts": [{
                "text": '[{"description":"Concrete beam","quantity":2,"unit":"m3"}]'
            }]}
        }]
    }).encode("utf-8")

    class StreamResponse:
        headers = {"Content-Length": str(len(payload))}

        def __init__(self):
            self.closed = False

        def raise_for_status(self):
            return None

        def iter_content(self, chunk_size):
            assert chunk_size == 64 * 1024
            yield payload

        def close(self):
            self.closed = True

    response = StreamResponse()
    monkeypatch.setattr(service.requests, "post", lambda *args, **kwargs: response)
    rows = service.analyze_drawing_page_with_gemini(
        bytes.fromhex("89504e470d0a1a0a") + b"fake-png", "test-key"
    )
    assert rows[0]["quantity"] == 2
    assert response.closed


def test_gemini_rejects_oversized_stream_before_json_parse_and_closes(monkeypatch):
    import ai_project_control.advanced_import_service as service

    class StreamResponse:
        headers = {"Content-Length": str(service.MAX_GEMINI_RESPONSE_CHARS + 1)}

        def __init__(self):
            self.iterated = False
            self.closed = False

        def raise_for_status(self):
            return None

        def iter_content(self, chunk_size):
            self.iterated = True
            yield b"{}"

        def close(self):
            self.closed = True

    response = StreamResponse()
    monkeypatch.setattr(service.requests, "post", lambda *args, **kwargs: response)
    with pytest.raises(RuntimeError, match="Gemini drawing analysis failed"):
        service.analyze_drawing_page_with_gemini(
            bytes.fromhex("89504e470d0a1a0a") + b"fake-png", "test-key"
        )
    assert not response.iterated
    assert response.closed


def test_gemini_stops_reading_when_stream_exceeds_response_limit(monkeypatch):
    import ai_project_control.advanced_import_service as service

    class StreamResponse:
        headers = {}

        def __init__(self):
            self.closed = False
            self.chunks_read = 0

        def raise_for_status(self):
            return None

        def iter_content(self, chunk_size):
            self.chunks_read += 1
            yield b"x" * (service.MAX_GEMINI_RESPONSE_CHARS + 1)
            self.chunks_read += 1
            yield b"should-not-be-read"

        def close(self):
            self.closed = True

    response = StreamResponse()
    monkeypatch.setattr(service.requests, "post", lambda *args, **kwargs: response)
    with pytest.raises(RuntimeError, match="Gemini drawing analysis failed"):
        service.analyze_drawing_page_with_gemini(
            bytes.fromhex("89504e470d0a1a0a") + b"fake-png", "test-key"
        )
    assert response.chunks_read == 1
    assert response.closed


def test_xer_import_rejects_activity_linked_to_missing_wbs():
    invalid = SINGLE_PROJECT_XER.replace(
        b"\tPour Concrete\tW1\t40",
        b"\tPour Concrete\tW-MISSING\t40",
    )
    with pytest.raises(ValueError, match="WBS IDs not included"):
        prepare_xer_workspace_import(
            invalid,
            project_id="P1",
            project_name="Plant Upgrade",
            currency="IDR",
            source_project_id="P6-1",
        )


def test_xer_import_filters_wbs_rows_to_selected_source_project():
    multi = SINGLE_PROJECT_XER.replace(
        b"%R\tP6-1\tW1\t\tCivil Works",
        b"%R\tP6-1\tW1\t\tCivil Works\n"
        b"%R\tP6-2\tW2\t\tOther Project WBS",
    ).replace(
        b"%R\tP6-1\tT2\tA2\tPour Concrete\tW1\t40\t2026-01-11 08:00\t2026-01-15 17:00",
        b"%R\tP6-1\tT2\tA2\tPour Concrete\tW1\t40\t2026-01-11 08:00\t2026-01-15 17:00\n"
        b"%R\tP6-2\tT3\tB1\tOther Project Task\tW2\t16\t2026-02-01 08:00\t2026-02-02 17:00",
    )
    prepared = prepare_xer_workspace_import(
        multi,
        project_id="P1",
        project_name="Plant Upgrade",
        currency="IDR",
        source_project_id="P6-1",
    )
    assert [row["wbs_id"] for row in prepared["wbs"]] == ["W1"]
    assert [row["source_task_id"] for row in prepared["activities"]] == ["T1", "T2"]


def test_drawing_takeoff_normalizes_dimension_evidence_conservatively():
    rows = import_service._normalize_drawing_takeoff_response(
        '[{"item_code":"C-01","description":"Concrete footing","unit":"m3",'
        '"quantity":12.5,"dimensions":"2.5 m x 2.0 m x 2.5 m",'
        '"quantity_formula":"2.5 x 2.0 x 2.5","dimension_check":"PASS",'
        '"drawing_reference":"Grid A1 / Detail S-02","confidence":"High"}]',
        "TestProvider",
    )
    assert rows[0]["dimensions"] == "2.5 m x 2.0 m x 2.5 m"
    assert rows[0]["quantity_formula"] == "2.5 x 2.0 x 2.5"
    assert rows[0]["dimension_check"] == "PASS"
    assert rows[0]["drawing_reference"] == "Grid A1 / Detail S-02"

    missing_dimensions = import_service._normalize_drawing_takeoff_response(
        '[{"description":"Unverified item","unit":"m","quantity":10,'
        '"dimension_check":"PASS"}]',
        "TestProvider",
    )
    assert missing_dimensions[0]["dimension_check"] == "REVIEW"


def test_xer_replace_is_blocked_when_it_would_orphan_actual_cost_activity(tmp_path):
    store = ProjectStore(tmp_path / "workspace.sqlite3")
    store.save_dataset("P1", "project_master", [{
        "project_id": "P1", "project_name": "Plant Upgrade", "currency": "IDR",
    }])
    import_xer_to_workspace(
        store, SINGLE_PROJECT_XER,
        project_id="P1", project_name="Plant Upgrade",
        currency="IDR", source_project_id="P6-1", mode="replace",
    )
    store.save_dataset("P1", "actual_cost", [{
        "project_id": "P1", "period": "2026-01", "cost_code": "C-EXC",
        "activity_id": "A1", "actual_cost": 125000,
    }])
    old_wbs = store.load_dataset("P1", "wbs")
    old_activities = store.load_dataset("P1", "activities")

    without_cost_activity = SINGLE_PROJECT_XER.replace(
        b"%R\tP6-1\tT1\tA1\tExcavate\tW1\t80\t2026-01-01 08:00\t2026-01-10 17:00\n",
        b"",
    ).replace(b"%R\tP6-1\tT2\tT1\n", b"")

    with pytest.raises(ValueError, match="UNKNOWN_COST_ACTIVITY"):
        import_xer_to_workspace(
            store, without_cost_activity,
            project_id="P1", project_name="Plant Upgrade",
            currency="IDR", source_project_id="P6-1", mode="replace",
        )

    assert store.load_dataset("P1", "wbs") == old_wbs
    assert store.load_dataset("P1", "activities") == old_activities
    assert store.load_dataset("P1", "actual_cost")[0]["activity_id"] == "A1"
    assert store.validate_workspace("P1")["status"] == "VALID"


def test_xer_upsert_reports_legacy_activities_not_present_in_latest_export(tmp_path):
    store = ProjectStore(tmp_path / "workspace.sqlite3")
    store.save_dataset("P1", "project_master", [{
        "project_id": "P1", "project_name": "Plant Upgrade", "currency": "IDR",
    }])
    import_xer_to_workspace(
        store, SINGLE_PROJECT_XER,
        project_id="P1", project_name="Plant Upgrade",
        currency="IDR", source_project_id="P6-1", mode="replace",
    )
    revised_export = SINGLE_PROJECT_XER.replace(
        b"%R\tP6-1\tT2\tA2\tPour Concrete\tW1\t40\t2026-01-11 08:00\t2026-01-15 17:00",
        b"",
    ).replace(b"%R\tP6-1\tT2\tT1\n", b"")

    result = import_xer_to_workspace(
        store, revised_export,
        project_id="P1", project_name="Plant Upgrade",
        currency="IDR", source_project_id="P6-1", mode="upsert",
    )

    assert result["reconciliation"]["mode"] == "upsert"
    assert result["reconciliation"]["retained_wbs_count"] == 0
    assert result["reconciliation"]["retained_activity_count"] == 1
    assert result["reconciliation"]["retained_activity_ids"] == ["A2"]
    assert {row["activity_id"] for row in store.load_dataset("P1", "activities")} == {"A1", "A2"}
    assert store.validate_workspace("P1")["status"] == "VALID"


def test_xer_replace_is_blocked_when_export_has_wbs_but_no_activity_rows(tmp_path):
    store = ProjectStore(tmp_path / "workspace.sqlite3")
    store.save_dataset("P1", "project_master", [{
        "project_id": "P1", "project_name": "Plant Upgrade", "currency": "IDR",
    }])
    import_xer_to_workspace(
        store, SINGLE_PROJECT_XER,
        project_id="P1", project_name="Plant Upgrade",
        currency="IDR", source_project_id="P6-1", mode="replace",
    )
    old_activities = store.load_dataset("P1", "activities")
    no_tasks = SINGLE_PROJECT_XER.replace(
        b"%T\tTASK\n%F\tproj_id\ttask_id\ttask_code\ttask_name\twbs_id\ttarget_drtn_hr_cnt\ttarget_start_date\ttarget_end_date\n"
        b"%R\tP6-1\tT1\tA1\tExcavate\tW1\t80\t2026-01-01 08:00\t2026-01-10 17:00\n"
        b"%R\tP6-1\tT2\tA2\tPour Concrete\tW1\t40\t2026-01-11 08:00\t2026-01-15 17:00\n",
        b"",
    ).replace(b"%T\tTASKPRED\n%F\tproj_id\ttask_id\tpred_task_id\n%R\tP6-1\tT2\tT1\n", b"")

    with pytest.raises(ValueError, match="does not contain TASK activity records"):
        import_xer_to_workspace(
            store, no_tasks,
            project_id="P1", project_name="Plant Upgrade",
            currency="IDR", source_project_id="P6-1", mode="replace",
        )
    assert store.load_dataset("P1", "activities") == old_activities
    assert store.validate_workspace("P1")["status"] == "VALID"


@pytest.mark.parametrize(
    ("dataset", "record"),
    [
        ("progress", {
            "project_id": "P1", "activity_id": "A1", "period": "2026-01",
            "planned_value": 100, "earned_value": 50, "physical_progress_pct": 50,
        }),
        ("boq", {
            "project_id": "P1", "boq_id": "B-KEEP", "wbs_id": "W1",
            "activity_id": "A1", "description": "Excavation", "unit": "m3",
            "quantity": 10, "unit_rate": 100, "amount": 1000,
        }),
        ("resources", {
            "project_id": "P1", "resource_id": "R-KEEP", "activity_id": "A1",
            "period": "2026-01", "resource_type": "equipment", "unit": "hour",
            "quantity": 8,
        }),
    ],
)
def test_xer_replace_is_blocked_when_it_would_orphan_other_activity_links(
    tmp_path, dataset, record
):
    store = ProjectStore(tmp_path / f"{dataset}.sqlite3")
    store.save_dataset("P1", "project_master", [{
        "project_id": "P1", "project_name": "Plant Upgrade", "currency": "IDR",
    }])
    import_xer_to_workspace(
        store, SINGLE_PROJECT_XER,
        project_id="P1", project_name="Plant Upgrade",
        currency="IDR", source_project_id="P6-1", mode="replace",
    )
    store.save_dataset("P1", dataset, [record])
    before = store.load_dataset("P1", dataset)
    without_a1 = SINGLE_PROJECT_XER.replace(
        b"%R\\tP6-1\\tT1\\tA1\\tExcavate\\tW1\\t80\\t2026-01-01 08:00\\t2026-01-10 17:00\\n",
        b"",
    ).replace(b"%R\\tP6-1\\tT2\\tT1\\n", b"")

    with pytest.raises(ValueError, match="Multi-dataset validation failed"):
        import_xer_to_workspace(
            store, without_a1,
            project_id="P1", project_name="Plant Upgrade",
            currency="IDR", source_project_id="P6-1", mode="replace",
        )

    assert store.load_dataset(dataset="project_master", project_id="P1")
    assert store.load_dataset("P1", dataset) == before
    assert {row["activity_id"] for row in store.load_dataset("P1", "activities")} == {"A1", "A2"}
    assert store.validate_workspace("P1")["status"] == "VALID"
