
from dotenv import load_dotenv

# Load environment variables before importing application modules.
load_dotenv()

from auth.github_auth import (
    authenticate_github,
    get_authenticated_user,
    get_accessible_repositories,
)

from app import handle_request


def main():
    print("\n" + "=" * 55)
    print("              WELCOME TO TRUSTFLOW AI")
    print("=" * 55)

    try:
        # Step 1: Authenticate the GitHub user.
        print("\nStep 1: GitHub Authentication")

        token_data = authenticate_github()
        access_token = token_data.get("access_token")

        if not access_token:
            raise RuntimeError(
                "GitHub authentication did not return an access token."
            )

        # Step 2: Retrieve authenticated user details.
        user = get_authenticated_user(access_token)

        print("\nGitHub authentication successful!")
        print(f"Welcome, {user['login']}!")

        # Step 3: Retrieve accessible repositories.
        print("\nFetching your accessible repositories...")

        repositories = get_accessible_repositories(access_token)

        if not repositories:
            print("\nNo accessible repositories found.")
            return

        # Step 4: Display repository selection.
        print("\nYour GitHub Repositories:")
        print("-" * 55)

        for index, repository in enumerate(repositories, start=1):
            visibility = (
                "Private" if repository["private"] else "Public"
            )

            print(
                f"{index}. {repository['full_name']} "
                f"({visibility})"
            )

        print("-" * 55)

        while True:
            choice = input(
                "\nSelect a repository by entering its number: "
            ).strip()

            if choice.isdigit():
                selected_index = int(choice) - 1

                if 0 <= selected_index < len(repositories):
                    break

            print("Invalid selection. Please enter a valid number.")

        selected_repo = repositories[selected_index]["full_name"]

        print(f"\nSelected repository: {selected_repo}")

        # Step 5: Accept the developer request.
        request = input(
            "\nTrustFlow AI - Enter your developer request: "
        ).strip()

        if not request:
            print("\nPlease enter a valid developer request.")
            return

        # Step 6: Execute the request with the user's token.
        handle_request(
            request,
            repo=selected_repo,
            access_token=access_token,
        )

    except (RuntimeError, ValueError) as error:
        print(f"\nTrustFlow AI Error: {error}")

    except KeyboardInterrupt:
        print("\n\nTrustFlow AI session cancelled.")


if __name__ == "__main__":
    main()
