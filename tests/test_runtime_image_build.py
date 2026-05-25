from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DOCKERFILE = ROOT / "infra" / "Dockerfile"
DOCKERIGNORE = ROOT / ".dockerignore"
CI_WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"


def _runtime_stage_lines():
    lines = DOCKERFILE.read_text(encoding="utf-8").splitlines()
    runtime_start = next(
        index for index, line in enumerate(lines)
        if line.strip().lower() == "from python:3.12-slim as runtime"
    )
    return lines[runtime_start:]


def test_runtime_stage_uses_explicit_builder_artifacts():
    runtime_lines = _runtime_stage_lines()
    builder_copies = [
        line.strip()
        for line in runtime_lines
        if line.strip().startswith("COPY --from=builder")
    ]

    assert builder_copies == ["COPY --from=builder /wheels /tmp/wheels"]
    assert all("/build" not in line for line in builder_copies)
    assert all("/app" not in line for line in builder_copies)


def test_runtime_stage_installs_without_pip_cache():
    runtime_text = "\n".join(_runtime_stage_lines())

    assert "PIP_NO_CACHE_DIR=1" in runtime_text
    assert "pip install --no-cache-dir /tmp/wheels/*.whl" in runtime_text
    assert "rm -rf /tmp/wheels /root/.cache /tmp/pip-*" in runtime_text


def test_docker_build_context_excludes_dependency_caches():
    ignored = {
        line.strip()
        for line in DOCKERIGNORE.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }

    assert ".venv" in ignored
    assert ".cache" in ignored
    assert ".pip" in ignored
    assert "pip-cache" in ignored
    assert "uv-cache" in ignored
    assert "__pycache__" in ignored
    assert "pip-wheel-metadata" in ignored


def test_ci_checks_runtime_image_cache_paths():
    workflow = CI_WORKFLOW.read_text(encoding="utf-8")

    assert "docker build -f infra/Dockerfile" in workflow
    assert "Check runtime image cache paths" in workflow
    assert "test ! -e /root/.cache" in workflow
    assert "test ! -e /tmp/wheels" in workflow
    assert (
        "for path in /app /root /tmp /usr/local /usr/lib /var/tmp"
        in workflow
    )
    assert "forbidden_names=" in workflow
    assert 'find "$path" -type d -name "$name"' in workflow
    assert 'find /tmp -maxdepth 1 -name "pip-*"' in workflow


def test_runtime_command_uses_application_factory():
    runtime_text = "\n".join(_runtime_stage_lines())

    assert '"src.api.server:create_app", "--factory"' in runtime_text
