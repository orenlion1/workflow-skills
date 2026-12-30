"""Fan out an immutable Workflow Skills release without logging receiver names."""
import json
import os
import re
import subprocess
import sys
import time

SOURCE = 'orenlion1/workflow-skills'
STABLE = re.compile(r'(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def api(repo, path, body=None):
    args = ['gh', 'api', '-H', 'X-GitHub-Api-Version: 2026-03-10', f'repos/{repo}/{path}']
    if body:
        args.extend(['--method', 'POST', '--input', '-'])
    result = subprocess.run(args, text=True, input=json.dumps(body) if body else None,
                            capture_output=True, timeout=30, check=True)
    return json.loads(result.stdout)


def verify(version):
    require(STABLE.fullmatch(version), 'Expected a stable version')
    release = api(SOURCE, 'releases/latest')
    require(release['tag_name'] == version and release['published_at']
            and not release['draft'] and not release['prerelease'], 'Expected latest stable release')
    tag = api(SOURCE, 'git/ref/tags/' + version)['object']
    require(tag['type'] == 'tag', 'Expected annotated tag')
    obj = api(SOURCE, 'git/tags/' + tag['sha'])['object']
    commit = obj['sha']
    require(obj['type'] == 'commit' and re.fullmatch('[0-9a-f]{40}', commit), 'Invalid commit')
    for workflow in ('release.yml', 'security.yml'):
        runs = api(SOURCE, f'actions/workflows/{workflow}/runs?event=push&branch={version}&head_sha={commit}')
        require(any(run['head_sha'] == commit and run['head_branch'] == version
                    and run['event'] == 'push' and run['conclusion'] == 'success'
                    for run in runs['workflow_runs']), 'Missing exact tag verification')
    return commit


def targets(value):
    names = value.split(',')
    require(len(set(names)) == len(names) and all(
        re.fullmatch('[a-z0-9][a-z0-9_.-]*', name) and name != 'workflow-skills'
        for name in names), 'Invalid receiver configuration')
    return ['orenlion1/' + name for name in names]


def dispatch(names, version, commit):
    pending = {}
    failed = []
    payload = {'ref': 'main', 'inputs': {'version': version, 'commit': commit}}
    for index, repo in enumerate(targets(names), 1):
        try:
            result = api(repo, 'actions/workflows/update-workflow-skills.yml/dispatches', payload)
            pending[index] = (repo, int(result['workflow_run_id']))
            print(f'Receiver {index} started', flush=True)
        except (subprocess.SubprocessError, KeyError, ValueError, TypeError):
            failed.append(index)
    while pending:
        time.sleep(20)
        for index, (repo, run_id) in list(pending.items()):
            try:
                run = api(repo, f'actions/runs/{run_id}')
                if run['status'] != 'completed':
                    continue
                require(run['id'] == run_id and run['head_branch'] == 'main'
                        and run['event'] == 'workflow_dispatch' and run['conclusion'] == 'success',
                        'Receiver failed')
                print(f'Receiver {index} passed', flush=True)
            except (subprocess.SubprocessError, KeyError, ValueError, TypeError):
                failed.append(index)
            del pending[index]
    require(not failed, f'Failed receiver numbers: {failed}')


if __name__ == '__main__':
    require(os.environ['GITHUB_REPOSITORY'] == SOURCE, 'Unexpected publisher')
    if sys.argv[1] == 'verify':
        print('commit=' + verify(os.environ['VERSION']))
    else:
        dispatch(os.environ['RECEIVERS'], os.environ['VERSION'], os.environ['COMMIT'])
