import app
import understand_request
import json


# unsupported requests are rejected before the build tool runs.
def test_unknown_action_does_not_execute_tool(monkeypatch, capsys):
  # simulate Gemini returning an unsupported request
  # monkeypatch - Think of it as temporarily changing a function for a test.
  # Pytest restores the patched attributes when the test finishes
  monkeypatch.setattr(
    app,
    "understand_request",
    lambda user_request: {
      "action" : "unknown",
      "service" : None,
    },
  )
  
  # If the tool is called, the test must fail
  def unexpected_tool_call(service=None):
    raise AssertionError("The tool should not have been executed!")

  monkeypatch.setitem(
    app.TOOL_REGISTRY,
    "list_failed_builds",
    unexpected_tool_call,
  )
  # Process the request.
  app.handle_request("Tell me a joke")
  # Check the message displayed by the application.
  output = capsys.readouterr().out
  assert "does not support that request yet" in output

# when Gemini returns malformed JSON, the JSON parsing error occurs before the build tool can execute.
def test_invalid_json_does_not_execute_tool(monkeypatch, capsys):
    class FakeResponse:
        text = "this is not valid JSON"

    class FakeModels:
        def generate_content(self, **kwargs):
            return FakeResponse()

    class FakeClient:
        models = FakeModels()

    monkeypatch.setattr(
        understand_request,
        "client",
        FakeClient())

    monkeypatch.setattr(
        app,
        "select_tool_manually",
        lambda: None,
    )

    def unexpected_tool_call(service=None):
        raise AssertionError("The tool should not have been executed!")

    monkeypatch.setitem(
        app.TOOL_REGISTRY,
        "list_failed_builds",
        unexpected_tool_call,
    )

    app.handle_request("Show me failed builds")
    
    output = capsys.readouterr().out
    
    assert "Gemini request identification failed" in output
    # assert "Invalid JSON response" in output

def test_gemini_api_failure_is_handled(monkeypatch, capsys):
    def simulate_api_failure(**kwargs):
        raise Exception("Simulated network failure")

    class FakeModels:
        def generate_content(self, **kwargs):
            return simulate_api_failure(**kwargs)

    class FakeClient:
        models = FakeModels()

    monkeypatch.setattr(understand_request, "client", FakeClient())
    
    monkeypatch.setattr(
        app,
        "select_tool_manually",
        lambda: None,
    )

    def unexpected_tool_call(service=None):
        raise AssertionError("The tool should not have been executed!")

    monkeypatch.setitem(
        app.TOOL_REGISTRY,
        "list_failed_builds",
        unexpected_tool_call,
    )

    app.handle_request("Show me failed builds")

    output = capsys.readouterr().out
    
    assert "Gemini request identification failed" in output
    assert "Gemini API request failed" in output
    
def test_tool_execution_is_logged(monkeypatch, caplog):
    monkeypatch.setattr(
        app,
        "understand_request",
        lambda user_request: {
            "action": "list_failed_builds",
            "service": "payment-service",
        },
    )

    monkeypatch.setitem(
        app.TOOL_REGISTRY,
        "list_failed_builds",
        lambda service=None: [
            {
                "build_id": 101,
                "service": "payment-service",
                "status": "failed",
                "error": "Database connection timeout",
            }
        ],
    )
    # caplog: captures log messages so the test can inspect them.
    # caplog.at_level("INFO"): captures informational logs and higher-severity messages.
    with caplog.at_level("INFO"):
        app.handle_request("Show failed payment builds")

    assert "Processing a developer request." in caplog.text
    assert "Executing tool: list_failed_builds" in caplog.text
    assert "Tool completed: found 1 failed build(s)." in caplog.text
    
def test_tool_error_is_handled_gracefully(monkeypatch, capsys):
    monkeypatch.setattr(
        app,
        "understand_request",
        lambda user_request: {
            "action": "list_failed_builds",
            "service": "payment-service",
        },
    )

    def simulate_tool_error(service=None):
        raise ValueError("Simulated tool failure")

    monkeypatch.setitem(
        app.TOOL_REGISTRY,
        "list_failed_builds",
        simulate_tool_error,
    )

    app.handle_request("Show failed payment builds")

    output = capsys.readouterr().out
    assert "Could not complete the request" in output

def test_unknown_action_does_not_select_a_tool():
    tool_function = app.TOOL_REGISTRY.get("unknown")

    assert tool_function is None
    
def test_deployment_status_is_displayed(monkeypatch, capsys):
    monkeypatch.setattr(
        app,
        "understand_request",
        lambda user_request : {
            "action": "get_deploy_status",
            "service": "payment-service",
        }
    )
    
    app.handle_request("show payment deployment status")
    
    output = capsys.readouterr().out
    
    assert "Deployment Status:" in output
    assert "payment-service" in output
    assert "deployed" in output
    assert "v1.4.2" in output


def test_deployment_status_requires_service(monkeypatch, capsys):
    # Simulate Gemini returning no service.
    monkeypatch.setattr(
        app,
        "understand_request",
        lambda user_request: {
            "action": "get_deploy_status",
            "service": None,
        },
    )

    app.handle_request("Show deployment status")

    output = capsys.readouterr().out

    assert "Please specify a service" in output

def test_deployment_request_calls_correct_tool(monkeypatch, capsys):
    monkeypatch.setattr(
        app,
        "understand_request",
        lambda user_request : {
            "action": "get_deploy_status",
            "service": "payment-service",
        },
    )
    
    # Record the arguments passed to the deployment tool
    
    called_with = []
    
    def fake_deploy_tool(service):
        called_with.append(service)
        return {
            "service": service,
            "status": "deployed",
            "version": "v1.4.2",
        }
    
    monkeypatch.setitem(
        app.TOOL_REGISTRY,
        "get_deploy_status",
        fake_deploy_tool
    )
    
    app.handle_request("Show payment deployment status")
    
    # Verify that the correct tool received the correct service.
    assert called_with == ["payment-service"]
    
    output = capsys.readouterr().out
    assert "Deployment Status:" in output
    

def test_unsupported_service_does_not_execute_tool(monkeypatch, capsys):
    # Simulate a response containing an unsupported service.
    monkeypatch.setattr(
        app,
        "understand_request",
        lambda user_request: {
            "action": "list_failed_builds",
            "service": "admin-service",
        },
    )

    # Fail the test if the tool is executed.
    def unexpected_tool_call(service=None):
        raise AssertionError("The tool should not have been executed!")

    monkeypatch.setitem(
        app.TOOL_REGISTRY,
        "list_failed_builds",
        unexpected_tool_call,
    )

    app.handle_request("Show failed builds for admin")

    output = capsys.readouterr().out

    assert "Gemini returned an invalid response" in output
    

def test_no_failed_builds_displays_helpful_message(monkeypatch, capsys):
    # Simulate Gemini identifying a request to list failed builds.
    monkeypatch.setattr(
        app,
        "understand_request",
        lambda user_request: {
            "action": "list_failed_builds",
            "service": "user-service",
        },
    )

    # Simulate a service with no failed builds.
    monkeypatch.setitem(
        app.TOOL_REGISTRY,
        "list_failed_builds",
        lambda service=None: [],
    )

    app.handle_request("Show failed builds for user-service")

    output = capsys.readouterr().out

    assert "No failed builds found" in output

