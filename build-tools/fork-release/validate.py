"""Release input validation: no network and no mutations."""
import re
import subprocess

BRANCH = 'refs/heads/release/german-library-sanitized'
REPOSITORY = 'P4cster/chaptarr'

def validate(repository, ref, actual_sha, expected_sha, version, publish, tag_sha=None):
    if repository != REPOSITORY or ref != BRANCH:
        raise ValueError('Only the reviewed fork release branch may run')
    if not re.fullmatch(r'[0-9a-f]{40}', expected_sha) or actual_sha != expected_sha:
        raise ValueError('Expected full source SHA must match the workflow SHA')
    if not re.fullmatch(r'fork-v[0-9]+\.[0-9]+\.[0-9]+-german\.[1-9][0-9]*', version):
        raise ValueError('Expected an immutable fork version, not a rolling tag')
    if publish and tag_sha != actual_sha:
        raise ValueError('Publication requires the exact version tag at the tested SHA')
    return [version, 'sha-' + actual_sha]

if __name__ == '__main__':
    import os
    e = os.environ
    sha = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    version = e['RELEASE_VERSION']
    publish = e.get('PUBLISH') == 'true'
    tag = None
    if publish:
        # Validate before putting version into a ref expression.
        validate(e['GITHUB_REPOSITORY'], e['GITHUB_REF'], sha, e['EXPECTED_SHA'], version, False)
        tag = subprocess.check_output(['git', 'rev-parse', '--verify', f'refs/tags/{version}^{{commit}}'], text=True).strip()
    validate(e['GITHUB_REPOSITORY'], e['GITHUB_REF'], sha, e['EXPECTED_SHA'], version, publish, tag)
    print('Release source/ref/version validated')
