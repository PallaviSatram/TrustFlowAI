import tools.log_analysis as log_analysis

def test_extract_failure_context_finds_error():
  logs = (
    "Step 1: Setup\n"
    "Starting tests\n"
    "ERROR: Connection refused\n"
    "Step 3: Cleanup"
  )
  
  context = log_analysis.extract_failure_context(logs, context_lines=1)
  
  assert "ERROR: Connection refused" in context
  assert "Starting tests" in context
  
def test_extract_failure_context_when_no_error_exists():
  logs = "Build started\nBuild completed successfully"

  context = log_analysis.extract_failure_context(logs)

  assert context == "No obvious failure messages found in the logs."

def test_failed_job_need_analysis():
  job = {"status": "completed", "conclusion": "failure"}

  assert log_analysis.should_analyze_job(job, "Test failed") is True
def test_successful_job_with_warning_skips_analysis():
    job = {"status": "completed", "conclusion": "success"}
    logs = "WARNING: Deprecated configuration"

    assert log_analysis.should_analyze_job(job, logs) is False
    
def test_running_job_skips_analysis():
    job = {"status": "in_progress", "conclusion": None}

    assert log_analysis.should_analyze_job(job, "") is False
    
def test_successful_job_with_error_needs_analysis():
    job = {"status": "completed", "conclusion": "success"}
    logs = "ERROR: Something went wrong"

    assert log_analysis.should_analyze_job(job, logs) is True
    

def test_analyze_failed_job_returns_explanation(monkeypatch):
    monkeypatch.setattr(
        log_analysis,
        "get_workflow_job_logs",
        lambda job_id, repo, access_token=None: "ERROR: Connection refused",
    )
    monkeypatch.setattr(
        log_analysis,
        "explain_job_issue",
        lambda job, context, classification: {
            "likely_cause": "Database unavailable",
            "root_cause_category": "Infrastructure / Network",
            "secondary_errors": [],
            "evidence": "ERROR: Connection refused",
            "suggested_fix": "Check the database service.",
            "confidence": "high",
        },
    )

    job = {
        "job_id": 123,
        "name": "integration-tests",
        "status": "completed",
        "conclusion": "failure",
    }
    repo = "PallaviSatram/TrustFlowAI"

    result = log_analysis.analyze_job_logs(job, repo, access_token=None)

    assert result["needs_analysis"] is True
    assert "ERROR: Connection refused" in result["context"]
    assert result["explanation"]["likely_cause"] == "Database unavailable"
    assert result["earliest_detected_category"] == "Infrastructure / Network"
    assert result["root_cause_category"] == "Infrastructure / Network"



def test_analyze_successful_warning_does_not_call_gemini(monkeypatch):
    monkeypatch.setattr(
        log_analysis,
        "get_workflow_job_logs",
        lambda job_id, repo, access_token=None: "WARNING: Deprecated configuration",
    )

    def unexpected_gemini_call(job, context):
        raise AssertionError("Gemini should not be called for warnings")

    monkeypatch.setattr(
        log_analysis, "explain_job_issue", unexpected_gemini_call
    )

    job = {
        "job_id": 124,
        "name": "build",
        "status": "completed",
        "conclusion": "success",
    }
    repo = "PallaviSatram/TrustFlowAI"

    result = log_analysis.analyze_job_logs(job, repo, access_token=None)

    assert result["needs_analysis"] is False
    assert result["context"] is None
    assert result["explanation"] is None
    assert result["earliest_detected_category"] == "Unknown"
    assert result["matched_indicators"] == []


def test_analyze_job_preserves_job_metadata(monkeypatch):
    monkeypatch.setattr(
        log_analysis,
        "get_workflow_job_logs",
        lambda job_id, repo, access_token=None: "All checks passed",
    )

    job = {
        "job_id": 125,
        "name": "unit-tests",
        "status": "completed",
        "conclusion": "success",
    }
    repo = "PallaviSatram/TrustFlowAI"

    result = log_analysis.analyze_job_logs(job, repo, access_token=None)

    assert result["job_id"] == 125
    assert result["job_name"] == "unit-tests"
    assert result["status"] == "completed"
    assert result["conclusion"] == "success"
    
def test_analyze_failed_job_includes_failure_category(monkeypatch):
    monkeypatch.setattr(
        log_analysis,
        "get_workflow_job_logs",
        lambda job_id, repo, access_token=None : "ERROR: Connection timed out"
    )

    monkeypatch.setattr(
        log_analysis,
        "explain_job_issue",
        lambda job, context, classification: {
            "likely_cause": "Network unavailable",
             "root_cause_category": "Infrastructure / Network",
            "secondary_errors": [],
            "evidence": "Connection timed out",
            "suggested_fix": "Check network connectivity.",
            "confidence": "high",
        },
    )

    job = {
        "job_id": 126,
        "name": "integration-tests",
        "status": "completed",
        "conclusion": "failure",
    }
    repo = "PallaviSatram/TrustFlowAI"

    result = log_analysis.analyze_job_logs(job, repo, access_token=None)

    assert result["earliest_detected_category"] == "Infrastructure / Network"
    assert result["root_cause_category"] == "Infrastructure / Network"
    assert "Connection timed out" in result["matched_indicators"]
    assert result["needs_analysis"] is True
    
def test_analyze_failed_job_passes_classification_to_gemini(monkeypatch):
    captured = {}

    monkeypatch.setattr(
        log_analysis,
        "get_workflow_job_logs",
        lambda job_id, repo, access_token=None: (
            "ModuleNotFoundError: No module named 'requests'"
        ),
    )

    def mock_explanation(job, context, classification):
        captured["classification"] = classification

        return {
            "likely_cause": "Missing Python dependency",
            "root_cause_category": "Dependency",
            "secondary_errors": [],
            "evidence": "ModuleNotFoundError",
            "suggested_fix": "Install the missing dependency.",
            "confidence": "high",
        }

    monkeypatch.setattr(
        log_analysis,
        "explain_job_issue",
        mock_explanation,
    )

    job = {
        "job_id": 127,
        "name": "unit-tests",
        "status": "completed",
        "conclusion": "failure",
    }
    repo = "PallaviSatram/TrustFlowAI"

    result = log_analysis.analyze_job_logs(job, repo, access_token=None)

    assert captured["classification"]["earliest_detected_category"] == "Dependency"

    assert (
        result["explanation"]["root_cause_category"]
        == "Dependency"
    )

    assert (
        result["explanation"]["likely_cause"]
        == "Missing Python dependency"
    )

def test_analyze_failed_job_falls_back_when_gemini_fails(monkeypatch):
    monkeypatch.setattr(
        log_analysis,
        "get_workflow_job_logs",
        lambda job_id, repo, access_token=None: "ERROR: Connection refused",
    )

    def mock_gemini_failure(job, context, classification):
        raise RuntimeError("Gemini API is temporarily unavailable.")

    monkeypatch.setattr(
        log_analysis,
        "explain_job_issue",
        mock_gemini_failure,
    )

    job = {
        "job_id": 128,
        "name": "integration-tests",
        "status": "completed",
        "conclusion": "failure",
    }
    repo = "PallaviSatram/TrustFlowAI"

    result = log_analysis.analyze_job_logs(
        job,
        repo,
        access_token=None,
    )

    # The job should still be analyzed.
    assert result["needs_analysis"] is True

    # Rule-based classification should be preserved.
    assert result["earliest_detected_category"] == "Infrastructure / Network"

    # Gemini failure should not stop the workflow.
    assert result["explanation"]["analysis_status"] == "unavailable"

    # Do not claim an AI-confirmed root cause.
    assert result["root_cause_category"] == "Unknown"

    # Fallback explanation should contain useful information.
    assert "Gemini analysis is unavailable" in result["explanation"]["likely_cause"]
    assert "Connection refused" in result["context"]
    assert result["explanation"]["confidence"] == "low"

def test_analyze_failed_job_falls_back_when_gemini_returns_invalid_response(monkeypatch):
    monkeypatch.setattr(
        log_analysis,
        "get_workflow_job_logs",
        lambda job_id, repo, access_token=None: "ERROR: Connection refused",
    )

    def mock_invalid_response(job, context, classification):
        raise ValueError("Gemini returned an invalid log analysis response.")

    monkeypatch.setattr(
        log_analysis,
        "explain_job_issue",
        mock_invalid_response,
    )

    job = {
        "job_id": 129,
        "name": "integration-tests",
        "status": "completed",
        "conclusion": "failure",
    }

    result = log_analysis.analyze_job_logs(
        job,
        "PallaviSatram/TrustFlowAI",
        access_token=None,
    )

    assert result["needs_analysis"] is True
    assert result["explanation"]["analysis_status"] == "unavailable"
    assert result["root_cause_category"] == "Unknown"
    assert result["earliest_detected_category"] == "Infrastructure / Network"
    assert result["explanation"]["confidence"] == "low"

def test_analyze_failed_job_falls_back_when_gemini_client_is_missing(monkeypatch):
    monkeypatch.setattr(
        log_analysis,
        "get_workflow_job_logs",
        lambda job_id, repo, access_token=None: "ERROR: Connection refused",
    )

    monkeypatch.setattr(log_analysis, "client", None)

    job = {
        "job_id": 130,
        "name": "integration-tests",
        "status": "completed",
        "conclusion": "failure",
    }

    result = log_analysis.analyze_job_logs(
        job,
        "PallaviSatram/TrustFlowAI",
        access_token=None,
    )

    assert result["needs_analysis"] is True
    assert result["explanation"]["analysis_status"] == "unavailable"
    assert result["root_cause_category"] == "Unknown"
    assert result["explanation"]["confidence"] == "low"
