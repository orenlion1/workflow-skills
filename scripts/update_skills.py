"""Protected receiver for the pinned Workflow Skills release workflow."""
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile
import time

from dispatch_skills import SOURCE, STABLE, require

LOCK = 'policy/skill-sync/workflow-skills.json'
SYNC = '../sync/skills/skill-sync/scripts/skill_sync.py'
TITLES = {'agent-tasks': 'Agent Tasks', 'skill-sync': 'Skill Sync',
          'investigation-skills': 'Investigation Skills', 'skill-ownership': 'Skill Ownership'}
AGENT = 'agent-tasks'
SHA = re.compile('[a-f0-9]{40}')
GIT_HELPER_ARGS = ('-c', 'credential.helper=', '-c', 'credential.helper=!gh auth git-credential')


def execute(*args, data=None, env=None):
    result = subprocess.run(args, text=True, input=data, stdout=subprocess.PIPE,
                            env={**os.environ, **(env or {})}, check=True)
    return result.stdout.strip()


def git(*args):
    return execute('git', *args)


def patch(version):
    require(STABLE.fullmatch(version), 'Expected stable VERSION')
    prefix, number = version.rsplit('.', 1)
    return f'{prefix}.{int(number) + 1}'


def check_preview(plan, version, commit):
    require(STABLE.fullmatch(version) and SHA.fullmatch(commit), 'Invalid input')
    require(plan['catalog'] == 'workflow-skills' and plan['latest'] == plan['target'] == version
            and plan['commit'] == commit, 'Release is stale or has moved')
    require(not any(plan[key] for key in ('drift', 'renamed', 'host_references'))
            and plan['status'] in ('current', 'update-available'), 'Manual resolution needed')
    return plan['status'] == 'update-available'


def checks_ready(results, required):
    require(required, 'Missing required checks')
    failed = [name for name, state in results.items()
              if state not in ('queued', 'in_progress', 'waiting', 'pending', 'requested',
                               'success', 'skipped', 'neutral')]
    require(not failed, f'Failed checks: {failed}')
    return all(results.get(key) == 'success' for key in required) and all(
        state in ('success', 'skipped', 'neutral') for state in results.values())


def wait_for(label, test):
    print('Waiting for', label, flush=True)
    for _ in range(60):
        if test():
            return
        time.sleep(15)
    raise TimeoutError(label)


class Receiver:
    def __init__(self, repo, token, actor, fingerprints=''):
        self.repo = repo
        self.name = repo.split('/')[1]
        self.auth = {'GH_TOKEN': token}
        self.actor = actor
        self.scan_env = {'DISCLOSURE_PRIVATE_FINGERPRINTS': fingerprints} if fingerprints else {}

    def api(self, path, method='GET', **body):
        args = ['gh', 'api', '--method', method, f'repos/{self.repo}/{path}']
        if body:
            args.extend(['--input', '-'])
        return json.loads(execute(*args, env=self.auth, data=json.dumps(body) if body else None))

    def remote(self, *args):
        return execute('git', *GIT_HELPER_ARGS, *args, env=self.auth)

    def require_main(self, expected):
        require(self.api('git/ref/heads/main')['object']['sha'] == expected, 'main moved')

    def sync(self, *args):
        return json.loads(execute(sys.executable, '-B', SYNC, *args, '--repository', '.', env=self.auth))

    def update(self, version, commit):
        args = ('update', '--upstream', 'https://github.com/' + SOURCE,
                '--to', version, '--expect-commit', commit)
        self.sync('verify')
        plan = self.sync(*args)
        if not check_preview(plan, version, commit):
            return []
        applied = self.sync(*args, '--apply')
        require(applied == dict(plan, apply=True), 'Preview changed')
        self.sync('verify')
        allowed = set(plan['changed']) | {LOCK}
        if self.name == AGENT:
            execute('node', 'scripts/sync-plugin-dist.js')
            allowed.update('plugin/' + item for item in plan['changed'])
            for item in plan['changed']:
                snapshot = 'skills/agent-task/references/' + Path(item).name
                if item.startswith(('skills/open-edit-close-execute/references/',
                                    'skills/workflow-artifact-naming/references/')):
                    allowed.update([snapshot, 'plugin/' + snapshot])
        git('add', '-A')
        staged = set(git('diff', '--cached', '--name-only', '--no-renames').splitlines())
        require(LOCK in staged and staged <= allowed, 'Unexpected host changes')
        packages = sorted({item.split('/')[1] for item in plan['changed']})
        require(packages and all(re.fullmatch('[a-z0-9-]+', p) for p in packages), 'Invalid packages')
        return packages

    def bump(self, previous, version):
        script = ('.agents/skills/release-plugin/scripts/bump_version.py'
                  if self.name == AGENT else 'scripts/release.py')
        execute(sys.executable, script, '--version', version, '--check')
        execute(sys.executable, script, '--version', version)
        if self.name == AGENT:
            for name in ('VERSIONING.md', 'skills/README.md', 'scripts/validate-versions-test.js',
                         'tests/test_opencode_plugin.mjs', 'tests/test_skill_installers.py'):
                file = Path(name)
                file.write_text(file.read_text().replace(previous, version))
            execute('node', 'scripts/sync-plugin-dist.js')
        git('add', '-u')
        require(Path('VERSION').read_text().strip() == version, 'Version mismatch')

    def validate(self):
        require(git('diff', '--cached', '--name-only'), 'Nothing staged for the protected PR')
        tree = git('write-tree')
        git('diff', '--cached', '--check')
        if self.name == AGENT:
            execute('node', 'scripts/sync-plugin-dist.js', '--check')
            execute('node', 'scripts/validate-versions.js')
            execute('node', '--test', 'scripts/validate-versions-test.js', 'tests/test_opencode_plugin.mjs')
            for folder in ('tests', 'skills/agent-task/tests'):
                execute(sys.executable, '-m', 'unittest', 'discover', '-s', folder, '-p', 'test_*.py')
        elif self.name in TITLES:
            execute('bash', 'scripts/check.sh')
        gate = (['skills/skill-ownership/scripts/run-skill-quality-gate.sh', '--repository', '.']
                if self.name == 'skill-ownership' else ['scripts/run-skill-quality-gate.sh'])
        execute('bash', *gate)
        if self.name not in TITLES:
            execute('bash', 'scripts/run-client-skill-quality-gate.sh')
        require(git('write-tree') == tree and not git('diff', '--name-only'), 'Validation changed files')

    def scan(self, message):
        if self.name not in TITLES:
            return
        flags = ['--require-private-fingerprints'] if self.name == AGENT else []
        execute('bash', 'scripts/check-disclosure.sh', *flags, env=self.scan_env)
        with tempfile.NamedTemporaryFile(mode='w') as file:
            file.write(message)
            file.flush()
            execute('gitleaks', 'stdin', '--redact', data=message)
            if self.name in (AGENT, 'investigation-skills'):
                execute(sys.executable, '-I', 'scripts/scan-institutional-data.py',
                        '--text-file', file.name, *flags, env=self.scan_env)

    def protection(self):
        if self.name not in TITLES:
            rules = self.api('branches/main/protection')
            require(rules['required_status_checks']['strict'], 'Expected strict protection')
            names = set(rules['required_status_checks']['contexts'])
            require({'suite', 'Skill Quality Gate'} <= names, 'Missing host checks')
            return names
        rules = self.api('rules/branches/main')
        require({'pull_request', 'code_scanning'} <= {item['type'] for item in rules}, 'Missing rules')
        names = {check['context'] for rule in rules if rule['type'] == 'required_status_checks'
                 for check in rule['parameters']['required_status_checks']}
        require({'Tests', 'Secret scan', 'Skill Quality Gate'} <= names, 'Missing required CI')
        return names

    def checks(self, sha, required, main=False):
        checks = self.api(f'commits/{sha}/check-runs?per_page=100')
        require(checks['total_count'] <= 100, 'Too many checks to verify')
        results = {}
        for item in checks['check_runs']:
            require(item['head_sha'] == sha, 'Wrong check revision')
            name = item['name']
            if name in required and item['app']['id'] != 15368:
                continue
            state = item['conclusion'] or item['status']
            if name not in results or results[name] == 'success':
                results[name] = state
        status = self.api(f'commits/{sha}/status?per_page=100')
        for item in status['statuses']:
            results[item['context']] = item['state']
        if main:
            required = required - {'scan'}  # pull_request_target only
            results = {k: v for k, v in results.items() if k in required or k.startswith(('Analyze (', 'CodeQL'))}
        return checks_ready(results, required)

    def review(self, number, head, base):
        query = '''query($repo:String!, $number:Int!) {
          repository(owner:"orenlion1", name:$repo) { pullRequest(number:$number) {
            headRefOid baseRefOid state isDraft mergeStateStatus reviewDecision
            reviewThreads(first:100) { nodes { isResolved } pageInfo { hasNextPage } }
          } }
        }'''
        result = json.loads(execute('gh', 'api', 'graphql', '-f', 'query=' + query,
                                    '-f', 'repo=' + self.name, '-F', f'number={number}', env=self.auth))
        pr = result['data']['repository']['pullRequest']
        threads = pr['reviewThreads']
        require(pr['state'] == 'OPEN' and not pr['isDraft'] and pr['headRefOid'] == head
                and pr['baseRefOid'] == base, 'Unexpected PR change')
        require(not threads['pageInfo']['hasNextPage'] and all(t['isResolved'] for t in threads['nodes'])
                and pr['reviewDecision'] in (None, '', 'APPROVED'), 'Human review needed')
        return pr['mergeStateStatus'] == 'CLEAN'

    def deliver(self, branch, title, body):
        base = git('rev-parse', 'HEAD')
        self.require_main(base)
        required = self.protection()
        self.validate()
        git('switch', '-c', branch)
        git('commit', '-m', title)
        head = git('rev-parse', 'HEAD')
        tree = git('rev-parse', 'HEAD^{tree}')
        self.scan(title + '\n' + body)
        require(not self.remote('ls-remote', 'origin', 'refs/heads/' + branch),
                'Existing update branch needs review')
        self.remote('push', 'origin', 'HEAD:refs/heads/' + branch)
        pr = self.api('pulls', 'POST', title=title, body=body, base='main', head=branch)
        number = pr['number']
        print(pr['html_url'], head, flush=True)
        wait_for('protected PR', lambda: self.checks(head, required) and self.review(number, head, base))
        self.require_main(base)
        merged = self.api(f'pulls/{number}/merge', 'PUT', sha=head, merge_method='squash')
        require(merged['merged'], 'Merge rejected')
        sha = merged['sha']
        self.remote('fetch', 'origin', 'main')
        require(git('rev-parse', 'FETCH_HEAD') == sha and git('rev-parse', sha + '^{tree}') == tree
                and git('rev-parse', sha + '^') == base, 'Unexpected merge')
        git('switch', '--detach', sha)
        print('Merged', sha, flush=True)
        wait_for('main CI', lambda: self.checks(sha, required, main=True))
        self.require_main(sha)
        return sha

    def tag_checks(self, version, sha):
        for workflow in ('release.yml', 'security.yml'):
            path = f'actions/workflows/{workflow}/runs?event=push&branch={version}&head_sha={sha}'
            runs = self.api(path)['workflow_runs']
            if not runs or runs[0]['status'] != 'completed':
                return False
            run = runs[0]
            require(run['head_sha'] == sha and run['head_branch'] == version
                    and run['event'] == 'push' and run['conclusion'] == 'success',
                    'Tag checks failed')
            print(run['html_url'], flush=True)
        if self.name != 'skill-ownership':
            statuses = self.api(f'commits/{sha}/status')['statuses']
            contexts = {'Trusted institutional data'}
            if self.name == 'skill-sync':
                contexts.add('Private institutional data')
            for context in contexts:
                if not any(s['context'] == context and s['state'] == 'success'
                           and s['created_at'] >= run['created_at'] for s in statuses):
                    return False
        return True

    def publish(self, previous, version, sha, summary):
        title = TITLES[self.name] + ' ' + version
        notes = summary + f'\n\nFull Changelog: https://github.com/{self.repo}/compare/{previous}...{version}'
        self.require_main(sha)
        require(self.api('releases/latest')['tag_name'] == previous, 'Release history changed')
        git('tag', '-a', version, sha, '-m', title)
        tag = git('rev-parse', 'refs/tags/' + version)
        self.scan(title + '\n' + notes)
        self.require_main(sha)
        self.remote('push', 'origin', 'refs/tags/' + version)
        require(self.api('git/ref/tags/' + version)['object']['sha'] == tag
                and self.api('git/tags/' + tag)['object']['sha'] == sha, 'Tag mismatch')
        print('Verified tag object', tag, 'at', sha, flush=True)
        if self.name in ('investigation-skills', 'skill-ownership'):
            verify = runpy.run_path('scripts/release.py')['verify_tag_push']
            verify(version, tag, self.actor, fetch=lambda path: self.api(path.removeprefix(f'repos/{self.repo}/')))
        wait_for('tag CI', lambda: self.tag_checks(version, sha))
        self.require_main(sha)
        generated = self.api('releases/generate-notes', 'POST', tag_name=version,
                             previous_tag_name=previous, target_commitish=sha)
        require(generated['body'], 'Missing release comparison')
        draft = self.api('releases', 'POST', tag_name=version, name=title, draft=True,
                         body=generated['body'], target_commitish=sha)
        require(draft['draft'] and draft['tag_name'] == version, 'Unexpected draft')
        path = 'releases/' + str(draft['id'])
        self.api(path, 'PATCH', body=notes, draft=False)
        published = self.api('releases/latest')
        require(published['id'] == draft['id'] and published['name'] == title
                and published['tag_name'] == version and published['published_at']
                and not published['prerelease'] and not published['draft']
                and published['body'].replace('\r\n', '\n') == notes, 'Release read-back failed')
        print(published['html_url'])

    def pending_packages(self, version, commit):
        """Resume only a merged bot sync with no later edits except receiver wiring."""
        lock = json.loads(Path(LOCK).read_text())
        if lock['version'] != version or lock['commit'] != commit:
            return []
        previous = self.api('releases/latest')['tag_name']
        require(STABLE.fullmatch(previous), 'Invalid previous release')
        revision = git('log', '-1', '--format=%H', previous + '..HEAD', '--', LOCK)
        if not revision:
            return []
        pulls = self.api(f'commits/{revision}/pulls')
        matches = [pr for pr in pulls if pr['merged_at'] and pr['merge_commit_sha'] == revision
                   and pr['base']['ref'] == 'main' and pr['user']['login'] == self.actor
                   and pr['head']['ref'] == 'automation/workflow-skills-' + version]
        if len(matches) != 1:
            return []
        later = set(git('diff', '--name-only', revision, 'HEAD').splitlines())
        require(later <= {'.github/workflows/update-workflow-skills.yml'},
                'Main changed after sync. Review the pending release manually.')
        before = json.loads(git('show', revision + '^:' + LOCK))['files']
        after = lock['files']
        packages = sorted({item.split('/')[1] for item in before.keys() | after.keys()
                           if before.get(item) != after.get(item)})
        require(packages and all(re.fullmatch('[a-z0-9-]+', p) for p in packages),
                'Cannot determine pending packages')
        print('Resuming after verified sync', revision, flush=True)
        return packages

    def run(self, version, commit, mode):
        require(self.repo.startswith('orenlion1/') and self.repo != SOURCE, 'Wrong repository')
        require(STABLE.fullmatch(version) and SHA.fullmatch(commit), 'Invalid release inputs')
        require(mode in ('merge-only', 'release') and (mode == 'release') == (self.name in TITLES),
                'Unexpected release mode')
        require(not git('status', '--porcelain'), 'Expected a clean host')
        self.require_main(git('rev-parse', 'HEAD'))
        print('Checking Workflow Skills', version, commit, flush=True)
        packages = self.update(version, commit)
        resume = not packages and mode == 'release'
        if resume:
            packages = self.pending_packages(version, commit)
        if not packages:
            print('Already current. No PR, tag or release.')
            return
        print('Changed packages:', ', '.join(packages), flush=True)
        if mode == 'release':
            previous = Path('VERSION').read_text().strip()
            require(self.api('releases/latest')['tag_name'] == previous, 'Unfinished release')
            target = patch(previous)
            require(not self.remote('ls-remote', 'origin', 'refs/tags/' + target), 'Existing tag')
        summary = f'Update {", ".join(packages)} from [Workflow Skills {version}]' \
                  f'(https://github.com/{SOURCE}/releases/tag/{version}).'
        branch = 'automation/workflow-skills-' + version
        if not resume:
            self.deliver(branch, 'Update Workflow Skills to ' + version, summary + '\n\nSource commit ' + commit)
        if mode == 'release':
            subjects = git('log', '--format=%s', previous + '..HEAD')
            numbers = re.findall(r'\(#([1-9][0-9]*)\)$', subjects, re.MULTILINE)
            if numbers:
                summary += '\n\nIncludes pull requests ' + ', '.join('#' + number for number in reversed(numbers))
            self.bump(previous, target)
            sha = self.deliver(branch + '-release', 'Prepare ' + TITLES[self.name] + ' ' + target, summary)
            self.publish(previous, target, sha, summary)


if __name__ == '__main__':
    require(os.environ['GITHUB_REF'] == 'refs/heads/main', 'Only protected main may run')
    actor = os.environ['APP_SLUG'] + '[bot]'
    receiver = Receiver(os.environ['GITHUB_REPOSITORY'], os.environ.pop('GH_TOKEN'), actor,
                        os.environ.pop('DISCLOSURE_PRIVATE_FINGERPRINTS', ''))
    git('config', '--local', 'user.name', actor)
    git('config', '--local', 'user.email', actor + '@users.noreply.github.com')
    receiver.run(os.environ['VERSION'], os.environ['COMMIT'], sys.argv[1])
