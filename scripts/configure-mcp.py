"""Opt-in workspace MCP configuration. No external requests or tool invocation."""
from pathlib import Path
import argparse
import getpass
import json
import os
import tempfile
import shutil

root = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--21st', dest='twentyfirst', action='store_true')
p.add_argument('--react-bits', action='store_true')
p.add_argument('--disable-all', action='store_true')
a = p.parse_args()
if not (a.twentyfirst or a.react_bits or a.disable_all):
    p.error('select an explicit action')
if a.disable_all and (a.twentyfirst or a.react_bits):
    p.error('disable-all must be used alone')
path = root/'.agents/mcp_config.json'
config = json.loads((path if path.exists() else root/'.agents/mcp_config.example.json').read_text(encoding='utf-8'))
servers = config.setdefault('mcpServers', {})
if a.react_bits:
    web = root/'web'
    if not (web/'components.json').is_file():
        p.error('initialize web/components.json first; see docs/AGY_ADAPTER.md')
    registry = json.loads((web/'components.json').read_text(encoding='utf-8')).get('registries', {})
    if '@react-bits' not in registry:
        p.error('merge the React Bits registry before enabling MCP')
    npx = shutil.which('npx.cmd' if os.name=='nt' else 'npx')
    if not npx:
        p.error('Node/npm npx not found; install supported Node LTS')
    servers['shadcn-react-bits'] = {'command':npx, 'args':['shadcn@latest','mcp'], 'cwd':str(web), 'disabled':False,'timeoutSeconds':90}
if a.twentyfirst:
    print('This stores your 21st.dev key in a local ignored plaintext MCP config. Do not share that file.')
    key = getpass.getpass('21st.dev key (blank to cancel): ').strip()
    if not key:
        p.error('cancelled, no changes written')
    servers['21st'] = {'serverUrl':'https://21st.dev/api/mcp','headers':{'x-api-key':key},'disabled':False,'timeoutSeconds':90}
if a.disable_all:
    for name in ('21st','shadcn-react-bits'):
        if name in servers:
            servers[name]['disabled']=True
            if name=='21st':
                servers[name]['headers']={'x-api-key':'REPLACE_LOCALLY'}
# Atomic replacement, keep unrelated MCP entries. mkstemp is private on POSIX; on Windows use local ACLs.
fd, tmp = tempfile.mkstemp(prefix='.mcp-config-', dir=path.parent)
try:
    with os.fdopen(fd,'w',encoding='utf-8') as f:
        json.dump(config,f,indent=2)
        f.write('\n')
    os.replace(tmp,path)
finally:
    if os.path.exists(tmp):
        os.unlink(tmp)
print('Local MCP configuration updated. Inspect /mcp in agy; authentication has not been tested.')
