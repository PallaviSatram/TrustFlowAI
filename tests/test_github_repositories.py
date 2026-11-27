
import json
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError, URLError

import pytest

from auth.github_auth import get_accessible_repositories


def mock_response(data):
    """Create a mocked GitHub API response."""
    response = MagicMock()
    response.__enter__.return_value = response
    response.read.return_value = json.dumps(data).encode("utf-8")
    return response


def test_get_accessible_repositories_success():
    github_data = [
        {
            "name": "TrustFlowAI",
            "full_name": "PallaviSatram/TrustFlowAI",
            "private": False,
            "html_url": "https://github.com/PallaviSatram/TrustFlowAI",
            "description": "AI developer tool",
            "default_branch": "main",
        }
    ]

    with patch(
        "auth.github_auth.urlopen",
        return_value=mock_response(github_data),
    ) as mock_urlopen:

        repositories = get_accessible_repositories("fake_token")

    assert len(repositories) == 1
    assert repositories[0]["name"] == "TrustFlowAI"
    assert repositories[0]["full_name"] == "PallaviSatram/TrustFlowAI"
    assert repositories[0]["private"] is False

    request = mock_urlopen.call_args[0][0]
    assert request.get_header("Authorization") == "Bearer fake_token"


def test_get_accessible_repositories_missing_token():
    with pytest.raises(ValueError, match="access token is required"):
        get_accessible_repositories(None)


def test_get_accessible_repositories_pagination():
    first_page = [
        {
            "name": f"repo{i}",
            "full_name": f"PallaviSatram/repo{i}",
            "private": False,
            "html_url": f"https://github.com/PallaviSatram/repo{i}",
            "description": None,
            "default_branch": "main",
        }
        for i in range(100)
    ]

    second_page = [
        {
            "name": "last-repo",
            "full_name": "PallaviSatram/last-repo",
            "private": True,
            "html_url": "https://github.com/PallaviSatram/last-repo",
            "description": "Last repository",
            "default_branch": "main",
        }
    ]

    with patch(
        "auth.github_auth.urlopen",
        side_effect=[
            mock_response(first_page),
            mock_response(second_page),
        ],
    ) as mock_urlopen:

        repositories = get_accessible_repositories("fake_token")

    assert len(repositories) == 101
    assert repositories[-1]["name"] == "last-repo"
    assert mock_urlopen.call_count == 2


def test_get_accessible_repositories_unauthorized():
    error = HTTPError(
        "https://api.github.com/user/repos",
        401,
        "Unauthorized",
        {},
        None,
    )

    with patch(
        "auth.github_auth.urlopen",
        side_effect=error,
    ):
        with pytest.raises(RuntimeError, match="authentication failed"):
            get_accessible_repositories("invalid_token")


def test_get_accessible_repositories_network_error():
    with patch(
        "auth.github_auth.urlopen",
        side_effect=URLError("Network unavailable"),
    ):
        with pytest.raises(RuntimeError, match="Could not connect"):
            get_accessible_repositories("fake_token")


def test_get_accessible_repositories_invalid_response():
    with patch(
        "auth.github_auth.urlopen",
        return_value=mock_response({"message": "Not a list"}),
    ):
        with pytest.raises(RuntimeError, match="invalid repository response"):
            get_accessible_repositories("fake_token")
