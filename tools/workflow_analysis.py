from .github_actions import get_recent_workflow_runs, get_workflow_jobs
from .log_analysis import analyze_job_logs
import logging

logger = logging.getLogger(__name__)

def analyze_latest_failed_workflow(repo, access_token=None):
  """Analyze the most recent failed GitHub Actions workflow."""
  
  runs = get_recent_workflow_runs(repo, access_token=access_token)
  
  failed_runs = [
    run for run in runs
    if run["status"] == "completed" and 
    run["conclusion"] == "failure"
  ]
  
  if not failed_runs:
    return {
      "workflow": None,
      "jobs": [],
      "message": "No completed failed workflow runs found."
    }
  
  # Runs are returned newest first by GitHub's API
  workflow = failed_runs[0]
  jobs = get_workflow_jobs(
    workflow["run_id"], 
    repo, access_token=access_token)
  
  analyzed_jobs = []

  for job in jobs:
      if (
          job["conclusion"] == "failure"
          or job["status"] == "completed"
      ):
          try:
              analyzed_job = analyze_job_logs(
                  job,
                  repo,
                  access_token=access_token,
              )

              analyzed_jobs.append(analyzed_job)

          except Exception:
              logger.exception(
                  "Failed to analyze job %s in repository %s.",
                  job.get("job_id"),
                  repo,
              )

              # Continue processing the remaining jobs.
              continue
  
  return {
    "workflow" : workflow,
    "jobs" : analyzed_jobs,
    "message": None,
  }