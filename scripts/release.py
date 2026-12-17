"""Read the active release contract. Never run commands or append evidence."""
import json
from pathlib import Path
import re
import sys


FIELDS = {'target': 'deploy-target', 'deploy': 'deploy-command',
          'observe': 'health-check', 'rollback': 'rollback-command'}


def contract(ledger):
    text = re.sub(r'<!--.*?-->', '', ledger.read_text(), flags=re.S)
    sections = re.findall(r'(?ms)^## intent\n(.*?)(?=^## |\Z)', text)
    if len(sections) != 1:
        raise ValueError('expected one release intent')
    intent = sections[0]
    markers = re.findall(r'(?m)^> (?:frozen: agreed|revision) @.*$', intent)
    if not markers or not re.match(r'^> frozen: agreed @.*user said: ".+"$', markers[-1]):
        raise ValueError('confirm the revised intent before releasing')

    def field(name):
        values = re.findall(r'(?mi)^[ \t]*' + name + r'[ \t]*:(.*)$', intent)
        if len(values) != 1 or not values[0].strip():
            raise ValueError(f'expected one nonempty {name} in the release intent')
        return values[0].strip()

    if field('deploys').lower() != 'yes' or not re.search(r'(?mi)^[ \t]*deploys:[ \t]*yes[ \t]*$', intent):
        raise ValueError('release needs deploys: yes')
    commands = {kind: field(name) for kind, name in FIELDS.items()}
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._-]*', commands['target']):
        raise ValueError('invalid deploy-target')
    return commands


def attempts(evidence):
    """A new attempt always ends the previous health window, even on failure."""
    action = observation = None
    last_id = 0
    with evidence.open() as stream:
        for line in stream:
            row = json.loads(line)
            if not isinstance(row, dict) or type(row.get('id')) is not int or row['id'] <= last_id:
                raise ValueError('invalid release evidence order')
            last_id = row['id']
            if row.get('kind') in ('deploy', 'rollback'):
                if action:
                    yield action, observation
                action, observation = row, None
            elif row.get('kind') == 'observe':
                observation = row
    if action:
        yield action, observation


def main(directory, intent_sha, tree_sha, operation, kind=None, command=None):
    feature = Path(directory)
    # record.sh holds this lock while checking and executing release commands.
    if operation != 'check' and (feature / 'release.lock').exists():
        raise ValueError('release in progress or interrupted, reconcile the target')
    plan = contract(feature / 'ledger.md')
    if operation == 'command' and kind in plan:
        print(plan[kind])
        return
    if not all(re.fullmatch('[a-f0-9]{64}', sha) for sha in (intent_sha, tree_sha)):
        raise ValueError('missing intent or source digest')
    if operation == 'check':
        if kind not in ('deploy', 'observe', 'rollback') or command != plan[kind]:
            raise ValueError('command does not match the frozen release intent')

    def passed(row, event, tree):
        return (row and row.get('kind') == event and row.get('cmd') == plan[event]
                and row.get('intent_sha') == intent_sha and row.get('tree_sha') == tree
                and row.get('exit') == 0)

    deployment = observation = healthy = None
    for deployment, observation in attempts(feature / 'evidence.jsonl'):
        tree = deployment.get('tree_sha')
        if tree and passed(deployment, 'deploy', tree) and passed(observation, 'observe', tree):
            healthy = deployment
    if operation == 'rollback':
        if not healthy:
            raise ValueError('no known-healthy deployment for this intent')
        print(healthy['id'], healthy['head'], healthy['tree_sha'][:8], healthy['at'], sep='\t')
        return

    # Recovery has its own receipt. Its health check cannot ship a feature.
    if operation == 'status':
        if passed(deployment, 'deploy', tree_sha):
            print('healthy' if passed(observation, 'observe', tree_sha) else 'observe')
        elif deployment and deployment.get('kind') == 'rollback' and deployment.get('tree_sha') == tree_sha:
            print('recovery')
        else:
            print('deploy')
        return
    if operation == 'check' and (kind != 'observe' or passed(deployment, 'rollback', tree_sha)):
        return
    if not passed(deployment, 'deploy', tree_sha):
        raise ValueError('need the latest successful deploy for this tree and intent')
    if operation == 'observed' and not passed(observation, 'observe', tree_sha):
        raise ValueError('need a passing health check after the latest deployment')
    if operation not in ('check', 'shipped', 'observed'):
        raise ValueError('unknown release operation')


if __name__ == '__main__':
    try:
        main(*sys.argv[1:])
    except (ValueError, OSError, KeyError, TypeError) as error:
        sys.exit(f'release: {error}')
