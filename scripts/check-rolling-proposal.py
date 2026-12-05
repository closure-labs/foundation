#!/usr/bin/env python3
"""Check whether refreshing Foundation's rolling Tack proposal would disrupt review."""
import json
import os
from pathlib import Path
import subprocess


QUERY = """
query ($owner: String!, $repo: String!) {
  repository(owner: $owner, name: $repo) {
    pullRequests(first: 100, states: OPEN, baseRefName: "main", headRefName: "automation/flake-lock") {
      pageInfo { hasNextPage }
      nodes { number isCrossRepository reviewDecision isInMergeQueue }
    }
  }
}
"""


def protected_proposal(connection):
    if connection["pageInfo"]["hasNextPage"]:
        raise ValueError("Cannot verify the rolling proposal with incomplete results")
    proposals = [pr for pr in connection["nodes"] if not pr["isCrossRepository"]]
    if len(proposals) > 1:
        raise ValueError("Expected at most one open rolling proposal from this repository")
    if proposals:
        proposal = proposals[0]
        if proposal["isInMergeQueue"] or proposal["reviewDecision"] == "APPROVED":
            return proposal["number"]
    return None


def main():
    owner, repo = os.environ["GITHUB_REPOSITORY"].split("/")
    response = json.loads(subprocess.check_output(
        ["gh", "api", "graphql", "-f", f"query={QUERY}", "-f", f"owner={owner}", "-f", f"repo={repo}"],
        text=True, timeout=30,
    ))
    connection = response["data"]["repository"]["pullRequests"]
    number = protected_proposal(connection)
    if number is not None:
        print(f"Preserving rolling Tack proposal #{number} because it is approved or in the merge queue.")
    with Path(os.environ["GITHUB_OUTPUT"]).open("a") as output:
        output.write(f"refresh={'false' if number is not None else 'true'}\n")


if __name__ == "__main__":
    main()
