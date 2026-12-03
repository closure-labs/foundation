#!/usr/bin/env python3
"""Open an App-authored review PR at the maintainer's exact source commit."""

import json
import os
import re
import subprocess


def api(path, method='GET', payload=None):
    command = ['gh', 'api', '--method', method, path]
    if payload is not None:
        command.extend(['--input', '-'])
    result = subprocess.run(command, input=json.dumps(payload) if payload is not None else None,
                            text=True, stdout=subprocess.PIPE, check=True)
    return json.loads(result.stdout)


def open_review(repository, number, head, actor, bot):
    if not re.fullmatch(r'[1-9][0-9]*', number) or not re.fullmatch(r'[a-f0-9]{40}', head):
        raise ValueError('Provide a PR number and a full lowercase commit SHA')

    repo_api = f'repos/{repository}'
    source = api(f'{repo_api}/pulls/{number}')
    if (source['state'] != 'open' or source['draft'] or source['user']['login'] != actor
            or source['base']['ref'] != 'main' or source['head']['sha'] != head
            or (source['head']['repo'] or {}).get('full_name') != repository):
        raise ValueError('Expected your open, ready, same-repository PR to main at the supplied SHA')

    branch = f'decider/pr-{number}'
    owner = repository.split('/')[0]
    existing = api(f'{repo_api}/pulls?state=open&base=main&head={owner}:{branch}')
    if existing:
        review = existing[0]
    else:
        try:
            api(f'{repo_api}/git/refs', 'POST', {'ref': f'refs/heads/{branch}', 'sha': head})
        except subprocess.CalledProcessError:
            # A previous attempt may have created the branch before opening the PR.
            ref = api(f'{repo_api}/git/ref/heads/{branch}')
            if ref['object']['sha'] != head:
                raise ValueError('The handoff branch already points to a different commit')

        description = f'Review handoff for #{number} at `{head}`.\n\n{source["body"] or ""}'
        review = api(f'{repo_api}/pulls', 'POST', {
            'title': source['title'], 'body': description, 'base': 'main', 'head': branch,
        })

    if review['user']['login'] != bot or review['head']['sha'] != head:
        raise ValueError('The handoff PR has a different revision or author')
    return review['html_url']


if __name__ == '__main__':
    try:
        print(open_review(os.environ['GITHUB_REPOSITORY'], os.environ['SOURCE_PR'],
                          os.environ['EXPECTED_HEAD'], os.environ['GITHUB_ACTOR'],
                          os.environ['EXPECTED_BOT']))
    except (ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error)) from error
