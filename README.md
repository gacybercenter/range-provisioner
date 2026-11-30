# Range Provisioner (v2.0)

**Range Provisioner** is an automated orchestration CLI and Python library for provisioning, updating, rolling back, inspecting, and deprovisioning **Cyber Range** environments. It integrates with **OpenStack** (Heat Orchestration & Swift Object Storage) and **Apache Guacamole** (Connection Groups, Connections, Sharing Profiles, and User Permissions).

> [!NOTE]
> The **Web Dashboard, REST API, SQLite persistence, and Scheduler** live in the companion **`range-provisioner-web`** package (`../range-provisioner-web`), which depends on this core package.

---

## Key Features

- **Subcommand CLI (`range-provisioner` / `provisioner`)**:
  - Built with Click and Rich: `provision`, `plan`, `validate`, `inspect`, `export-users`, `init`, `test-connection`.
  - Container-ready flags: `--workdir` (`RANGE_WORKDIR`), `--json`, `--quiet`, `--retries`, `--timeout`, `--ignore-missing`, `--rollback / --no-rollback`, and `SIGTERM` handling.
- **Environment-Variable Authentication (No `clouds.yaml` Required)**:
  - **OpenStack**: Authenticate via `OS_TOKEN` (+ `OS_AUTH_URL`, `OS_PROJECT_NAME`, etc.) or `clouds.yaml`.
  - **Guacamole**: Authenticate via `GUAC_HOST`, `GUAC_DATA_SOURCE`, `GUAC_USERNAME`, and `GUAC_PASSWORD` or `clouds.yaml`.
- **Heat Environment File (`templates/env.yaml`)**:
  - Standard OpenStack Heat `parameters`, `parameter_defaults`, and `resource_registry` support with precedence: `main.yaml` defaults < `env.yaml` < `globals.yaml` (`heat.parameters`).
- **Heat Stack Rollback**:
  - Enable automatic rollback on failure (`--rollback` or `heat.rollback: true`) or explicitly roll back existing stacks (`--action rollback`).
- **Flexible `guac.yaml` Provisioning**:
  - Hardset IP addresses for `parameters.hostname` and `attributes.guacd-hostname` (with or without OpenStack servers).
  - Top-level `guacd` block (`hostname`, `port`) and `GUACD_HOST` / `GUACD_PORT` env vars.
  - Multi-NIC `network` and `ip_type` (`fixed` / `floating`) selection.
  - Optional `groups` and `stacks`, `globals.yaml` Jinja context injection, and `connectionGroupPermissions`.
- **Dry-Run Simulation & Validation**:
  - Simulate deployments (`--dry-run`) and validate YAML/Jinja schemas and cross-references (`validate --json`).

---

## Installation

### Prerequisites

- Python 3.10+
- OpenStack credentials (`OS_TOKEN` + `OS_AUTH_URL` or `clouds.yaml`) — optional for dry-runs
- Apache Guacamole credentials (`GUAC_HOST`/`GUAC_USERNAME`/`GUAC_PASSWORD` or `clouds.yaml`) — optional for dry-runs

### Install Package

```bash
git clone https://gitlab.com/your-org/range-provisioner.git
cd range-provisioner

python -m venv .venv
source .venv/bin/activate  # On Windows: .\.venv\Scripts\activate

pip install -e .
```

To also run the Web UI and REST API, install the companion web package from `../range-provisioner-web`:

```bash
cd ../range-provisioner-web
pip install -e .
range-provisioner-web --host 0.0.0.0 --port 8000
```

---

## Container Usage (Docker / Podman)

The repository includes a multi-stage [Dockerfile](Dockerfile) (`python:3.12-slim`) that installs `range-provisioner` as a non-root user (`provisioner`, UID `10001`) with `WORKDIR /workspace` and `ENTRYPOINT ["range-provisioner"]`.

### 1. Build the Image

From the repository root:

```bash
# Build with Docker
docker build -t range-provisioner:latest .

# Or build with Podman
podman build -t range-provisioner:latest .

# Clean rebuild without layer cache
docker build --no-cache -t range-provisioner:2.0.0 .
```

### 2. Verify the Build

```bash
docker run --rm range-provisioner:latest --version
docker run --rm range-provisioner:latest --help
```

### 3. Tag and Push to a Registry (Optional)

```bash
docker tag range-provisioner:latest registry.example.com/cyberrange/range-provisioner:2.0.0
docker push registry.example.com/cyberrange/range-provisioner:2.0.0
```

### 4. Run the Container

Mount your range project directory (`globals.yaml`, `templates/`, `assets/`) to `/workspace`:

```bash
# Provision using environment-variable credentials (no clouds.yaml needed)
docker run --rm \
  -v "$(pwd)":/workspace \
  -e OS_TOKEN="$OS_TOKEN" \
  -e OS_AUTH_URL="$OS_AUTH_URL" \
  -e OS_PROJECT_NAME="$OS_PROJECT_NAME" \
  -e GUAC_HOST="$GUAC_HOST" \
  -e GUAC_USERNAME="$GUAC_USERNAME" \
  -e GUAC_PASSWORD="$GUAC_PASSWORD" \
  range-provisioner:latest provision --target full --action create --json --retries 2

# Or mount clouds.yaml read-only instead of passing credential env vars
docker run --rm \
  -v "$(pwd)":/workspace \
  -v "$(pwd)/clouds.yaml":/workspace/clouds.yaml:ro \
  range-provisioner:latest provision --target full --action create

# Idempotent deprovision
docker run --rm \
  -v "$(pwd)":/workspace \
  -e OS_TOKEN="$OS_TOKEN" \
  -e OS_AUTH_URL="$OS_AUTH_URL" \
  -e OS_PROJECT_NAME="$OS_PROJECT_NAME" \
  -e GUAC_HOST="$GUAC_HOST" \
  -e GUAC_USERNAME="$GUAC_USERNAME" \
  -e GUAC_PASSWORD="$GUAC_PASSWORD" \
  range-provisioner:latest provision --target full --action delete --ignore-missing --json
```

---

## Command Line Interface (CLI)

Range Provisioner provides both `range-provisioner` and `provisioner` aliases.

### 1. Preview Plan

Preview stacks, Swift containers, and Guacamole objects before running:

```bash
range-provisioner plan --config globals.yaml --action create
range-provisioner plan --config globals.yaml --action delete --json
```

### 2. Validate Configurations

Validate syntax, Jinja expressions, port ranges, protocols, and permission cross-references:

```bash
range-provisioner validate --config globals.yaml
range-provisioner validate --config globals.yaml --json
```

### 3. Inspect Range Hierarchy

Visually inspect declared Heat stacks, Guacamole connection groups, and users:

```bash
range-provisioner inspect --config globals.yaml
```

### 4. Provision, Update, Rollback, and Delete

```bash
# Dry-run simulation
range-provisioner provision --dry-run --json

# Full live deployment with retries and automatic Heat rollback on failure
range-provisioner provision --target full --action create --retries 2 --rollback

# Provision only Heat stacks or only Guacamole
range-provisioner provision --target heat --action create
range-provisioner provision --target guacamole --action create

# Roll back existing Heat stacks
range-provisioner provision --target heat --action rollback

# Idempotent teardown
range-provisioner provision --target full --action delete --ignore-missing
```

#### CLI Exit Codes

| Exit Code | Meaning |
| --- | --- |
| `0` | Success |
| `1` | Provisioning / cloud execution failure |
| `2` | Configuration or validation error |
| `3` | Authentication or missing credentials error |
| `143` | Terminated via `SIGTERM` |

### 5. Export User Credentials

```bash
range-provisioner export-users -o students.csv
range-provisioner export-users -o students.json
```

### 6. Scaffold a New Project

```bash
range-provisioner init --directory ./my-range --org blue-team
```

### 7. Test Cloud Connections

```bash
# Using clouds.yaml
range-provisioner test-connection --cloud openstack --type openstack
range-provisioner test-connection --cloud guacamole --type guacamole

# Using OS_TOKEN or GUAC_* environment variables (no clouds.yaml required)
OS_TOKEN=... OS_AUTH_URL=... range-provisioner test-connection --type openstack
GUAC_HOST=... GUAC_USERNAME=... GUAC_PASSWORD=... range-provisioner test-connection --type guacamole
```

### 8. Legacy Script Invocation

```bash
python src/provisioner.py --action full --debug
python src/provisioner.py --action heat
python src/provisioner.py --action guacamole
```

---

## Configuration Reference

### `globals.yaml`

```yaml
globals:
  debug: false
  artifacts: true
  organization: cyberrange
  amount: 2
  provision: true

guacamole:
  provision: true
  update: false
  cloud: guacamole
  guac_file: templates/guac.yaml
  org_name: cyberrange
  pause: 0.1

heat:
  provision: true
  update: false
  cloud: openstack
  amount: 2
  heat_file: templates/main.yaml
  env_file: templates/env.yaml
  stack_name: cyberrange
  stack_delay: 5
  pause: 0.1
  rollback: false
  jinja: true

swift:
  provision: false
  update: false
  cloud: openstack
  assets_dir: assets
  container_name: cyberrange
```

### `templates/env.yaml`

OpenStack Heat environment file for build parameters (`main.yaml` defaults < `env.yaml` < `globals.yaml`):

```yaml
parameters:
  instance_id: ncu_scratch
  username: kali
  root_password: P@ssw0rd
  password: password
  tenant_id: db413974768f4743a1689072f27da5d2
  apt_cache_proxy: 10.100.1.84
  container_name: alphanox
  dashboard: dashboard.training
  dashboard_record: 10.100.1.85
  nameserver: 10.100.10.3
  count: 2
  kali.image: kali24

parameter_defaults: {}
resource_registry: {}
```

### `templates/guac.yaml`

`globals.yaml` values (`organization`, `amount`, `globals`, `guacamole`) are injected into Jinja rendering automatically. `groups` and `stacks` are optional, and `hostname` / `guacd-hostname` can be hardset to IP addresses:

```yaml
guacd:
  hostname: 10.0.0.5
  port: 4822

groups:
  {{ organization }}:
    parent: ROOT
    attributes:
      max-connections: 10

connectionTemplates:
  {{ organization }}.screen.server:
    parent: {{ organization }}
    pattern: {{ organization }}.screen.server.(\d+)
    protocol: rdp
    network: mgmt        # optional Neutron network name
    ip_type: fixed       # optional: fixed | floating
    parameters:
      port: 3389
      security: any
      ignore-cert: 'true'
      username: student
      password: studentpassword

  static.jumpbox:
    parent: ROOT
    protocol: ssh
    parameters:
      hostname: 192.168.50.10
      port: 22

users:
  {% for system in range(1, (amount or 2) + 1) %}
  {{ organization }}.user.{{ system }}:
    username: {{ organization }}.screen.{{ system }}
    password: P@ssw0rd{{ system }}!
    permissions:
      connectionPermissions:
        - {{ organization }}.screen.server.{{ system }}
  {% endfor %}
```

---

## Running Tests

```bash
pip install -r requirements-dev.txt
pytest --cov=src tests/
```
