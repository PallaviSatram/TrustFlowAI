from dotenv import load_dotenv

load_dotenv()

from auth.github_auth import (
    authenticate_github,
    get_authenticated_user,
    get_accessible_repositories
)


def main():
    print("Starting GitHub authentication...\n")

    token_data = authenticate_github()
    access_token = token_data["access_token"]

    user = get_authenticated_user(access_token)

    print("\nAuthenticated GitHub User")
    print("Username:", user["login"])
    print("User ID:", user["id"])
    print("Name:", user["name"])
    print("Profile:", user["html_url"])

    print("\nFetching accessible repositories..\n")
    
    repositories = get_accessible_repositories(access_token)
    
    print("Total repositories:", len(repositories))
    
    for index, repo in enumerate(repositories, start=1):
      visibility = "Private" if repo["private"] else "Public"
      
      print(f"\n{index}. {repo['full_name']}")
      print("   Visibility:", visibility)
      print("   Default branch:", repo["default_branch"])
      print("   Description:", repo["description"])

if __name__ == "__main__":
    main()