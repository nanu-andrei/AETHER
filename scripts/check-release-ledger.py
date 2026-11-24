"""Conservative starter ledger audit. Does not execute or certify product tests."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--ledger', type=Path, default=root/'docs/requirements.json')
a = p.parse_args()
rows = json.loads(a.ledger.read_text(encoding='utf-8'))['requirements']
required = {f'REL-{i:03}' for i in range(1,33)} | {f'STG-{i:02}' for i in range(1,21)} | {f'UI-{i:02}' for i in range(1,10)}
errors=[]
seen=set()
for r in rows:
    id_=r['id']
    if id_ in seen:
        errors.append(f'{id_}: duplicate')
    seen.add(id_)
    if id_ not in required and not r.get('mandatory'):
        continue
    if r.get('mandatory') is not True:
        errors.append(f'{id_}: mandatory flag missing')
    if r.get('status') != 'PASS':
        errors.append(f'{id_}: {r.get("status", "MISSING")}')
        continue
    if not r.get('implementation') or not r.get('tests') or not r.get('evidence'):
        errors.append(f'{id_}: missing traceability')
        continue
    for entry in r['implementation']:
        target=(root/entry).resolve()
        if not target.is_relative_to(root) or not target.is_file():
            errors.append(f'{id_}: implementation path not a local file')
    for e in r['evidence']:
        if not isinstance(e,dict) or not {'path','sha256'} <= e.keys():
            errors.append(f'{id_}: evidence must have path and sha256')
            continue
        target=(root/e['path']).resolve()
        if not target.is_relative_to(root) or not target.is_file():
            errors.append(f'{id_}: missing local evidence')
        elif hashlib.sha256(target.read_bytes()).hexdigest()!=e['sha256']:
            errors.append(f'{id_}: evidence hash mismatch')
for id_ in sorted(required-seen):
    errors.append(f'{id_}: missing requirement')
for error in errors:
    print(error)
if errors:
    print(f'NOT RELEASE READY: {len(errors)} ledger findings.')
    sys.exit(1)
print('Ledger structural audit passed. This is NOT release certification. Run full release evaluator and human reviews on final revision.')
