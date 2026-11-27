import json
import pytest

from unittest.mock import patch, MagicMock
from urllib.error import HTTPError, URLError

from auth.github_auth import (
    request_device_code,
    poll_for_access_token,
    authenticate_github,
    get_authenticated_user,
)


# Test 1: Client ID must be configured.
def test_request_device_code_without_client_id(monkeypatch):
    monkeypatch.delenv("GITHUB_CLIENT_ID", raising=False)

    with pytest.raises(RuntimeError, match="GITHUB_CLIENT_ID"):
        request_device_code()


# Test 2: Successfully request a device code.
def test_request_device_code_success(monkeypatch):
    monkeypatch.setenv("GITHUB_CLIENT_ID", "test-client-id")

    expected_response = {
        "device_code": "test-device-code",
        "user_code": "ABCD-1234",
        "verification_uri": "https://github.com/login/device",
        "expires_in": 900,
        "interval": 5,
    }

    with patch(
        "auth.github_auth._post_request",
        return_value=expected_response
    ) as mock_request:

        result = request_device_code()

        assert result == expected_response
        mock_request.assert_called_once()


# Test 3: Handle an error while requesting the device code.
def test_request_device_code_api_error(monkeypatch):
    monkeypatch.setenv("GITHUB_CLIENT_ID", "test-client-id")

    with patch(
        "auth.github_auth._post_request",
        return_value={"error": "invalid_client"}
    ):
        with pytest.raises(RuntimeError, match="invalid_client"):
            request_device_code()


# Test 4: Successfully receive an access token.
def test_poll_for_access_token_success(monkeypatch):
    monkeypatch.setenv("GITHUB_CLIENT_ID", "test-client-id")

    device_data = {
        "device_code": "test-device-code",
        "interval": 5,
        "expires_in": 900,
    }

    expected_token = {
        "access_token": "test-access-token",
        "token_type": "bearer",
        "scope": "",
    }

    responses = [
        {"error": "authorization_pending"},
        expected_token,
    ]

    with patch(
        "auth.github_auth._post_request",
        side_effect=responses
    ), patch("auth.github_auth.time.sleep"):

        result = poll_for_access_token(device_data)

        assert result == expected_token


# Test 5: Increase polling interval after slow_down.
def test_poll_for_access_token_slow_down(monkeypatch):
    monkeypatch.setenv("GITHUB_CLIENT_ID", "test-client-id")

    device_data = {
        "device_code": "test-device-code",
        "interval": 5,
        "expires_in": 900,
    }

    responses = [
        {"error": "slow_down"},
        {"access_token": "test-access-token"},
    ]

    sleep_calls = []

    with patch(
        "auth.github_auth._post_request",
        side_effect=responses
    ), patch(
        "auth.github_auth.time.sleep",
        side_effect=lambda seconds: sleep_calls.append(seconds)
    ):

        result = poll_for_access_token(device_data)

        assert result["access_token"] == "test-access-token"
        assert sleep_calls == [5, 10]


# Test 6: Handle user denying authorization.
def test_poll_for_access_token_access_denied(monkeypatch):
    monkeypatch.setenv("GITHUB_CLIENT_ID", "test-client-id")

    device_data = {
        "device_code": "test-device-code",
        "interval": 5,
        "expires_in": 900,
    }

    with patch(
        "auth.github_auth._post_request",
        return_value={"error": "access_denied"}
    ), patch("auth.github_auth.time.sleep"):

        with pytest.raises(RuntimeError, match="denied"):
            poll_for_access_token(device_data)


# Test 7: Complete authentication flow.
def test_authenticate_github(monkeypatch):
    device_data = {
        "device_code": "test-device-code",
        "user_code": "ABCD-1234",
        "verification_uri": "https://github.com/login/device",
        "expires_in": 900,
        "interval": 5,
    }

    expected_token = {
        "access_token": "test-access-token",
        "token_type": "bearer",
        "scope": "",
    }

    with patch(
        "auth.github_auth.request_device_code",
        return_value=device_data
    ), patch(
        "auth.github_auth.poll_for_access_token",
        return_value=expected_token
    ):

        result = authenticate_github()

        assert result == expected_token

# Test 8: Successfully retrieve authenticated GitHub user.
def test_get_authenticated_user_success():
    user_response = {
        "login": "test-user",
        "id": 12345,
        "name": "Test User",
        "html_url": "https://github.com/test-user",
        "avatar_url": "https://example.com/avatar.png",
    }

    mock_response = MagicMock()
    mock_response.__enter__.return_value.read.return_value = (
        json.dumps(user_response).encode("utf-8")
    )

    with patch(
        "auth.github_auth.urlopen",
        return_value=mock_response
    ) as mock_urlopen:

        result = get_authenticated_user("test-access-token")

        assert result["login"] == "test-user"
        assert result["id"] == 12345
        assert result["name"] == "Test User"
        assert result["html_url"] == "https://github.com/test-user"

        request = mock_urlopen.call_args[0][0]
        assert request.get_header("Authorization") == (
            "Bearer test-access-token"
        )


# Test 9: Reject a missing access token.
def test_get_authenticated_user_without_token():
    with pytest.raises(ValueError, match="access token"):
        get_authenticated_user(None)


# Test 10: Handle an invalid or expired access token.
def test_get_authenticated_user_unauthorized():
    error = HTTPError(
        "https://api.github.com/user",
        401,
        "Unauthorized",
        hdrs=None,
        fp=None,
    )

    with patch(
        "auth.github_auth.urlopen",
        side_effect=error
    ):
        with pytest.raises(RuntimeError, match="authentication failed"):
            get_authenticated_user("invalid-token")


# Test 11: Handle network connection failure.
def test_get_authenticated_user_network_error():
    with patch(
        "auth.github_auth.urlopen",
        side_effect=URLError("Connection failed")
    ):
        with pytest.raises(RuntimeError, match="Could not connect"):
            get_authenticated_user("test-access-token")


# Test 12: Handle an invalid GitHub user response.
def test_get_authenticated_user_invalid_response():
    invalid_response = {
        "name": "Test User"
    }

    mock_response = MagicMock()
    mock_response.__enter__.return_value.read.return_value = (
        json.dumps(invalid_response).encode("utf-8")
    )

    with patch(
        "auth.github_auth.urlopen",
        return_value=mock_response
    ):
        with pytest.raises(
            RuntimeError,
            match="invalid response"
        ):
            get_authenticated_user("test-access-token")

