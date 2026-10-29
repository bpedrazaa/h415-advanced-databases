"""Tests of the helpers of common.py that build commands (no Docker needed)."""

import pytest

import common


@pytest.fixture
def credentials(monkeypatch):
    monkeypatch.setenv(common.MONGO_USER_VAR, "user-value")
    monkeypatch.setenv(common.MONGO_PASSWORD_VAR, "secret-value")


def test_mongo_tool_in_a_throwaway_container(credentials, monkeypatch):
    monkeypatch.delenv("MONGO_TOOLS", raising=False)
    command = common.mongo_tool_command("mongoimport", ["--db", "x"], mounts=[("/host/dir", "/dblp")])
    assert command[:3] == ["docker", "run", "--rm"]
    assert ["-v", "/host/dir:/dblp:ro"] == command[command.index("-v"):command.index("-v") + 2]
    # The credentials are passed by name, their values never appear.
    assert "user-value" not in " ".join(command) and "secret-value" not in " ".join(command)
    assert command[-2:] == ["--db", "x"]
    assert common.tool_dir("/host/dir", "/dblp") == "/dblp"


def test_mongo_tool_run_locally_in_the_client(credentials, monkeypatch):
    monkeypatch.setenv("MONGO_TOOLS", "local")
    command = common.mongo_tool_command("mongoimport", ["--db", "x"], mounts=[("/host/dir", "/dblp")])
    assert command[:2] == ["sh", "-c"] and "docker" not in command
    assert "secret-value" not in " ".join(command)
    assert command[-3:] == ["mongoimport", "--db", "x"]
    assert common.tool_dir("/host/dir", "/dblp") == "/host/dir"
    common.check_docker_network()  # nothing to check with local tools


def test_mongo_tool_needs_credentials(monkeypatch):
    monkeypatch.delenv(common.MONGO_USER_VAR, raising=False)
    with pytest.raises(SystemExit):
        common.mongo_tool_command("mongosh", [])


def test_host_info_describes_the_resources_of_the_process():
    info = common.host_info()
    assert 1 <= info["cpus_available"] <= info["cpu_count"]
    assert info["memory_limit"] == "max" or info["memory_limit"] == "unknown" \
        or int(info["memory_limit"]) > 0
