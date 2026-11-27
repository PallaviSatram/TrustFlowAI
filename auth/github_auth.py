import json
import os
import time

from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

from dotenv import load_dotenv

load_dotenv()

DEVICE_CODE_URL = "https://github.com/login/device/code"
ACCESS_TOKEN_URL = "https://github.com/login/oauth/access_token"

def _post_request(url, data):
  """Send a form-encoded POST request to GitHub."""
  
  request = Request(
    url,
    data=urlencode(data).encode("utf-8"),
    headers={
      "Accept" : "application/json",
      "Content-Type" : "application/x-www-form-urlencoded",
    },
    method="POST",
  )
  
  try:
    with urlopen(request, timeout=15) as response:
      return json.loads(response.read().decode("utf-8"))
  except HTTPError as error:
    raise RuntimeError(
      f"GitHub API returned HTTP {error.code}."
    ) from error
  except URLError as error:
    raise RuntimeError(
      "Could not connect to GitHub."
    ) from error
  
def request_device_code():
    """Request a device verification code from GitHub."""
    client_id = os.getenv("GITHUB_CLIENT_ID")
    
    if not client_id:
      raise RuntimeError("GITHUB_CLIENT_ID is not configured.")
    
    response = _post_request(
      DEVICE_CODE_URL,
      {"client_id" : client_id},
    )
    
    if "error" in response:
      raise RuntimeError(
        response.get("error_description", response["error"])
      )
    
    required_fields = {
      "device_code",
      "user_code",
      "verification_uri",
      "expires_in",
      "interval"
    }
    
    if not required_fields.issubset(response):
      raise RuntimeError("Invalid device authorization response.")
    
    return response
  
def poll_for_access_token(device_data):
    """Poll Github until the user authorizes the device."""
    client_id = os.getenv("GITHUB_CLIENT_ID")
    
    if not client_id:
      raise RuntimeError("GITHUB_CLIENT_ID is not configured.")
    
    interval = int(device_data["interval"])
    expires_at = time.monotonic() + int(device_data["expires_in"])
    
    while True:
      remeaining_time = expires_at - time.monotonic()
      
      if remeaining_time <= 0:
        raise RuntimeError("Authorization timed out. Please try again.")
      
      time.sleep(min(interval, remeaining_time))
      
      if time.monotonic() >= expires_at:
        raise RuntimeError(
                "Authorization timed out. Please try again."
          )
        
      response = _post_request(
          ACCESS_TOKEN_URL,
          {
            "client_id" : client_id,
            "device_code" : device_data["device_code"],
            "grant_type": (
                    "urn:ietf:params:oauth:grant-type:device_code"
            ),
          },
        )
        
      if "access_token" in response:
          return response
        
      error = response.get("error")
        
      if error == "authorization_pending":
          continue
        
      if error == "slow_down":
          interval += 5
          continue
        
      if error in ("expired_token", "token_expired"):
          raise RuntimeError(
            "Device code expired. Please try logging in again."
          )
          
      if error == "access_denied":
          raise RuntimeError(
            "You denied the GitHub authorization request."
          )
        
      raise RuntimeError(
          response.get("error_description", error or "Unknown error")
        )
        
      
def authenticate_github():
  """Run the complete GitHub Device Flow."""
  device_data = request_device_code()
  
  print("\n=== GitHub Authentication ===")
  print(f"Open: {device_data['verification_uri']}")
  print(f"Enter code: {device_data['user_code']}")
  print("\nWaiting for GitHub authorization...")

  token_data = poll_for_access_token(device_data)

  print("\nGitHub authentication successful!")

  return token_data

def get_authenticated_user(access_token):
  """Retrieve the GitHub user associated with an access token."""
  
  if not access_token:
    raise ValueError("GitHub access token is required.")
  
  url = "https://api.github.com/user"
  
  request = Request(
    url,
    headers={
      "Authorization" : f"Bearer {access_token}",
      "Accept": "application/vnd.github+json",
      "X-GitHub-Api-Version": "2026-03-10",
    },
    method="GET",
  )
  
  try:
    with urlopen(request, timeout=15) as response:
      user_data = json.loads(
        response.read().decode("utf-8")
      )
    
    if "login" not in user_data or "id" not in user_data:
      raise RuntimeError("GitHub returned an invalid response")
    
    return {
      "login": user_data["login"],
      "id": user_data["id"],
      "name": user_data.get("name"),
      "html_url": user_data.get("html_url"),
      "avatar_url": user_data.get("avatar_url"),
    }
  
  except HTTPError as error:
    if error.code == 401:
      raise RuntimeError(
                "GitHub authentication failed. "
                "The access token may be invalid or expired."
            ) from error
      
    if error.code == 403:
      raise RuntimeError(
                "GitHub denied access to the user endpoint."
            ) from error
    
    raise RuntimeError(
      f"GitHub API returned HTTP {error.code}"
    ) from error
  except URLError as error:
    raise RuntimeError(
            "Could not connect to GitHub."
        ) from error


def get_accessible_repositories(access_token):
    """Retrieve repositories accessible to the authenticated user."""

    if not access_token:
        raise ValueError("GitHub access token is required.")

    repositories = []
    page = 1

    while True:
        params = {
            "affiliation": "owner,collaborator,organization_member",
            "per_page": 100,
            "page": page,
            "sort": "updated",
            "direction": "desc",
        }

        url = (
            "https://api.github.com/user/repos?"
            + urlencode(params)
        )

        request = Request(
            url,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2026-03-10",
            },
            method="GET",
        )

        try:
            with urlopen(request, timeout=15) as response:
                repo_data = json.loads(
                    response.read().decode("utf-8")
                )

            if not isinstance(repo_data, list):
                raise RuntimeError(
                    "GitHub returned an invalid repository response."
                )

            for repo in repo_data:
                repositories.append({
                    "name": repo["name"],
                    "full_name": repo["full_name"],
                    "private": repo["private"],
                    "html_url": repo["html_url"],
                    "description": repo.get("description"),
                    "default_branch": repo.get("default_branch"),
                })

            if len(repo_data) < 100:
                break

            page += 1

        except HTTPError as error:
            if error.code == 401:
                raise RuntimeError(
                    "GitHub authentication failed. "
                    "The access token may be invalid or expired."
                ) from error

            if error.code == 403:
                raise RuntimeError(
                    "GitHub denied access to the repositories endpoint."
                ) from error

            raise RuntimeError(
                f"GitHub API returned HTTP {error.code}."
            ) from error

        except URLError as error:
            raise RuntimeError(
                "Could not connect to GitHub."
            ) from error

    return repositories


  