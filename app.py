import logging
from tools.github_actions import(
    validate_repository, 
    check_repository_access, 
)

from understand_request import understand_request
from tools.workflow_analysis import analyze_latest_failed_workflow

from tools import (
ALLOWED_SERVICES, 
list_failed_builds,
get_deploy_status,
get_recent_workflow_runs,
)

from pydantic import ValidationError
from validation import RequestResult

logging.basicConfig(
    level=logging.INFO, # records informational events and more serious warnings or errors
    format="%(asctime)s - %(levelname)s - %(message)s",
    # includes the timestamp, severity level, and message.
)

TOOL_REGISTRY = {
    "list_failed_builds": list_failed_builds,
    "get_deploy_status": get_deploy_status,
    "get_recent_workflow_runs": get_recent_workflow_runs,
    "analyze_latest_failed_workflow": analyze_latest_failed_workflow,
}

logger = logging.getLogger(__name__)
# creates a logger associated with this python module
def normalize_service(service):
    """Convert short service names into the names used by our data."""
    if not service:
        return None

    service = service.strip().lower().replace(" ", "-")

    aliases = {
        "payment": "payment-service",
        "payment-service": "payment-service",
        "user": "user-service",
        "user-service": "user-service",
    }

    return aliases.get(service, service)


def select_tool_manually():
    """Allow the user to select a tool when Gemini cannot identify the request."""

    print("\nGemini request identification is unavailable.")
    print("Please select an operation manually:\n")

    options = {
        "1": (
            "list_failed_builds",
            "List Failed Builds",
            "Display failed builds from the available build data.",
        ),
        "2": (
            "get_deploy_status",
            "Check Deployment Status",
            "Check the deployment status of a service.",
        ),
        "3": (
            "get_recent_workflow_runs",
            "View Recent Workflow Runs",
            "Display recent GitHub Actions workflow runs.",
        ),
        "4": (
            "analyze_latest_failed_workflow",
            "Analyze Latest Failed Workflow",
            "Analyze the latest failed GitHub Actions workflow.",
        ),
    }

    for number, (_, title, description) in options.items():
        print(f"{number}. {title}")
        print(f"   {description}\n")

    print("0. Cancel")

    while True:
        choice = input("Enter your choice (0-4): ").strip()

        if choice == "0":
            print("\nManual tool selection cancelled.")
            return None

        if choice not in options:
            print("Invalid choice. Please enter a number from 0 to 4.")
            continue

        action = options[choice][0]
        service = None

        if action == "get_deploy_status":
            while True:
                service_input = input(
                    "\nEnter service (payment-service/user-service): "
                ).strip()

                service = normalize_service(service_input)

                if service in ALLOWED_SERVICES:
                    break

                print(
                    "Invalid service. Please enter payment-service "
                    "or user-service."
                )

        return {
            "action": action,
            "service": service,
        }



def handle_request(
    user_request,
    repo = "PallaviSatram/TrustFlowAI", access_token=None
    ):
    """Validate the AI result and run the appropriate Python tool."""
    
    logger.info("Processing a developer request.")
    try:
        result = understand_request(user_request)
    # represents a failed API Request
    except (RuntimeError, ValueError) as error:
        print("\nGemini request identification failed.")
        print(f"Reason: {error}")

        result = select_tool_manually()

        if result is None:
            return

    try:
        validated_result = RequestResult.model_validate(result)
    except ValidationError as error:
        print("\nGemini returned an invalid response.")
        print(error)
        return

    action = validated_result.action
    service = validated_result.service
    
    tool_function = TOOL_REGISTRY.get(action)
    
    # Only allow actions our application supports
    if tool_function is None:
        print("\nSorry, TrustFlow AI does not support that request yet.")
        return

    if service is not None and service not in ALLOWED_SERVICES:
        print("\nUnknown service. Please specify payment-service or user-service.")
        return
    
    # A deployment-status request requires a specific service.
    if action == "get_deploy_status" and service is None:
        print("\nPlease specify a service: payment-service or user-service.")
        return

    # Execute the selected tool.
    try:
        logger.info("Executing tool: %s", action)
        if action in {"analyze_latest_failed_workflow",
        "get_recent_workflow_runs"}:
            repo = validate_repository(repo)
            repository_access = check_repository_access(repo, access_token=access_token)
            
            if not repository_access.get("accessible"):
                print("\nRepository access could not be verified")
                return
            logger.info(
                "Repository access verified: %s",
                repository_access["full_name"]
            )
            
            tool_result = tool_function(repo, access_token=access_token)
            
        else:
            tool_result = tool_function(service)
            
    except (ValueError, RuntimeError):
        logger.exception("Tool execution failed for action: %s", action)
        print("\nCould not complete the request. Please check the service or try again later.")
        return
    
    # Format the result according to the selected action.
    if action == "list_failed_builds":
        if not tool_result:
            logger.info("Tool completed: no failed builds found.")
            print("\nNo failed builds found for that request.")
            return
    
        logger.info("Tool completed: found %d failed build(s).", len(tool_result))
        print("\nFailed builds found:")

        for build in tool_result:
            print(f"\nBuild ID: {build['build_id']}")
            print(f"Service: {build['service']}")
            print(f"Error: {build['error']}")
            
    elif action == "get_deploy_status":
        if tool_result is None:
            logger.info("Tool completed: no deployment record found.")
            print("\nNo deployment information found for that service.")
            return

        logger.info(
            "Tool completed: deployment status retrieved for %s.",
            service,
        )

        print("\nDeployment Status:")
        print(f"Service: {tool_result['service']}")
        print(f"Status: {tool_result['status']}")
        print(f"Version: {tool_result['version']}")
    elif action == "get_recent_workflow_runs":
        if not tool_result:
            logger.info("No GitHub Actions workflow runs found.")
            print("\nNo GitHub Actions workflow runs found.")
            return

        logger.info(
            "Retrieved %d GitHub Actions workflow run(s).",
            len(tool_result),
        )

        print("\nRecent GitHub Actions Workflow Runs:")

        for run in tool_result:
            print(f"\nWorkflow: {run['name']}")
            print(f"Run ID: {run['run_id']}")
            print(f"Status: {run['status']}")
            print(f"Conclusion: {run['conclusion'] or 'Not completed'}")
            print(f"Branch: {run['branch']}")
            print(f"URL: {run['url']}")
            
    
    elif action == "analyze_latest_failed_workflow":
        if not tool_result["workflow"]:
            logger.info(tool_result["message"])
            print(f"\n{tool_result['message']}")
            return

        workflow = tool_result["workflow"]
        jobs = tool_result["jobs"]

        logger.info("Analyzed failed workflow run %s.", workflow["run_id"])

        print("\n" + "=" * 60)
        print("          TRUSTFLOW AI - WORKFLOW ANALYSIS")
        print("=" * 60)

        print(f"\nWorkflow       : {workflow['name']}")
        print(f"Run ID         : {workflow['run_id']}")
        print(f"Status         : {workflow['status']}")
        print(f"Conclusion     : {workflow['conclusion']}")
        print(f"Branch         : {workflow['branch']}")
        print(f"URL            : {workflow['url']}")

        if not jobs:
            print("\nNo jobs were available to analyze.")
            return

        for job in jobs:
            print("\n" + "-" * 60)
            print(f"JOB: {job['job_name']}")
            print("-" * 60)

            print(f"Job ID         : {job['job_id']}")
            print(f"Status         : {job['status']}")
            print(f"Conclusion     : {job['conclusion'] or 'Not completed'}")

            if not job["needs_analysis"]:
                print("\nNo failure analysis needed for this job.")
                continue

            print("\nFailure Context:")
            print(job["context"] or "No failure context available.")

            print("\nFailure Classification:")
            print(
                f"Earliest Detected Category : "
                f"{job['earliest_detected_category']}"
            )
            print(
                f"Root Cause Category        : "
                f"{job['root_cause_category']}"
            )

            if job["matched_indicators"]:
                print("\nMatched Indicators:")
                for indicator in job["matched_indicators"]:
                    print(f"- {indicator}")

            explanation = job.get("explanation")

            if not explanation:
                print("\nNo AI explanation available.")
                continue

            if explanation.get("analysis_status") == "unavailable":
                print("\nAI Analysis Unavailable")
                print("Showing rule-based fallback results instead.")
            else:
                print("\nAI Root-Cause Analysis:")

            print(f"Likely Cause : {explanation['likely_cause']}")

            print("\nEvidence:")
            print(explanation["evidence"])

            print("\nSecondary Errors:")
            if explanation["secondary_errors"]:
                for error in explanation["secondary_errors"]:
                    print(f"- {error}")
            else:
                print("No additional errors identified.")

            print("\nSuggested Fix:")
            print(explanation["suggested_fix"])

            print(
                f"\nConfidence   : "
                f"{explanation['confidence'].upper()}"
            )

        print("\n" + "=" * 60)
        print("             ANALYSIS COMPLETED")
        print("=" * 60)


        


if __name__ == "__main__":
    repo = input(
        "TrustFlow AI — Enter GitHub repository (owner/repo): "
    )
    request = input("TrustFlow AI — Enter a developer request: ")
    try:
        handle_request(request, repo)
    except Exception as error:
        print("\nSomething went wrong:", error)
