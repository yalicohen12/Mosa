# Mosa dev environment: `tilt up` (UI at http://localhost:10350). Stop with `tilt down` or Ctrl-C.
# SEC EDGAR needs an identifying User-Agent: set SEC_USER_AGENT in the environment or in a gitignored .env file
# (see .env.example).
ua = os.getenv('SEC_USER_AGENT', '')
for line in str(read_file('.env', default='')).splitlines():
    if line.startswith('SEC_USER_AGENT=') and not ua:
        ua = line.split('=', 1)[1].strip().strip('"\'')
if not ua:
    fail('Set SEC_USER_AGENT (name + email), e.g. in .env: SEC_USER_AGENT="my-tool you@example.com"')

# Loopback by default. LAN access (no authentication!): HOST=0.0.0.0 tilt up
host = os.getenv('HOST', '127.0.0.1')
allowed = os.getenv('MOSA_ALLOWED_HOSTS', 'localhost,127.0.0.1')
if host not in ('127.0.0.1', 'localhost', '::1'):
    warn('Binding to %s: Mosa has no authentication, so anyone on your network can use it.' % host)
    allowed = os.getenv('MOSA_ALLOWED_HOSTS', '*')  # LAN clients use the machine's IP or name as Host

local_resource(
    'api',
    serve_cmd='.venv/bin/uvicorn app.main:app --reload --host %s --port 8000' % host,
    serve_env={'SEC_USER_AGENT': ua, 'MOSA_ALLOWED_HOSTS': allowed},
    readiness_probe=probe(http_get=http_get_action(port=8000, path='/api/health'), period_secs=2, failure_threshold=30),
    links=[link('http://localhost:8000/docs', 'API docs')],
    labels=['app'],
)

local_resource(
    'web',
    serve_cmd='npm --prefix web run dev -- --host %s --port 5173' % host,
    resource_deps=['api'],
    links=[link('http://localhost:5173', 'Mosa')],
    labels=['app'],
)

# manual (click to run in the Tilt UI)
local_resource('tests-backend', cmd='.venv/bin/python -m pytest -q', env={'SEC_USER_AGENT': ua}, auto_init=False, trigger_mode=TRIGGER_MODE_MANUAL, labels=['checks'])
local_resource('tests-web', cmd='npm --prefix web run build && npx --prefix web vitest run', auto_init=False, trigger_mode=TRIGGER_MODE_MANUAL, labels=['checks'])
