"""Check static package structure; no network, credentials or product execution."""
from pathlib import Path
import hashlib
import json
import re
import sys

root = Path(__file__).resolve().parents[1]
errors = []

def check(ok, message):
    if not ok:
        errors.append(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def skill(path, name):
    check(path.is_file(), f'missing {path.relative_to(root)}')
    if not path.is_file():
        return
    text = path.read_text(encoding='utf-8')
    fm = re.match(r'\A---\n(.*?)\n---\n', text, re.S)
    check(bool(fm and re.search(rf'^name: {re.escape(name)}$', fm[1], re.M) and
               re.search(r'^description: .+', fm[1], re.M)), f'invalid frontmatter: {path}')
    for ref in re.findall(r'`(docs/references/[^`]+\.md)`', text):
        check((root/ref).is_file(), f'missing skill reference {ref}')


def main():
    m = json.loads((root/'docs/kit-manifest.json').read_text(encoding='utf-8'))
    check(digest(root/'docs/ENGINEERING_SPECIFICATION.md') == m['source_sha256'], 'baseline hash mismatch')
    for name, expected in m['reference_sha256'].items():
        path = root/name
        check(path.is_file() and digest(path) == expected, f'reference missing/modified: {name}')
    for name in m['development_skills']:
        skill(root/'.agents/skills'/name/'SKILL.md', name)
    for name in m['specialist_agents']:
        skill(root/'.agents/agents'/f'{name}.md', name)
    for name in m['runtime_skills']:
        skill(root/'skills'/name/'SKILL.md', name)
    for path in ['AGENTS.md','README.md','START_PROMPT.md','TASKS.md','DEVELOPMENT_STATE.md','DECISIONS.md','BUGS.md','VERIFICATION.md','HANDOFF.md','docs/AGY_ADAPTER.md','docs/REFERENCE_INDEX.md']:
        check((root/path).is_file(), f'missing {path}')
    rows = json.loads((root/'docs/requirements.json').read_text(encoding='utf-8'))['requirements']
    ids = [r['id'] for r in rows]
    check(len(ids)==len(set(ids)), 'duplicate requirement IDs')
    for id_ in [f'REL-{i:03}' for i in range(1,33)] + [f'STG-{i:02}' for i in range(1,21)] + [f'UI-{i:02}' for i in range(1,10)]:
        check(any(r['id']==id_ and r.get('mandatory') is True for r in rows), f'missing mandatory {id_}')
    mcp = json.loads((root/'.agents/mcp_config.example.json').read_text(encoding='utf-8'))['mcpServers']
    check(set(mcp)=={'21st','shadcn-react-bits'}, 'incorrect MCP template')
    check(all(x['disabled'] is True for x in mcp.values()), 'unsafe template defaults')
    check(mcp['21st']['headers']['x-api-key']=='REPLACE_LOCALLY', 'unexpected credential in template')
    for error in errors:
        print('FAIL:', error)
    if errors:
        return 1
    print(f'KIT PASS: {len(m["reference_sha256"])} references; {len(m["development_skills"])} development skills; {len(m["specialist_agents"])} specialist agents; {len(m["runtime_skills"])} runtime skill seeds; {len(ids)} initial requirements.')
    print('Product release NOT verified by this check.')
    return 0

if __name__ == '__main__':
    sys.exit(main())
