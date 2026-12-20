"""Lab guard and orchestrator tests. Nothing here opens a socket, runs a lab script for real, or needs root."""
import json
import socket
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lab"))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "capture-agent"))
import guard  # noqa: E402

LAB_SCRIPTS = sorted((ROOT / "lab").glob("attack_*.py")) + sorted((ROOT / "lab").glob("benign_*.py"))


@pytest.mark.parametrize("bad", ["8.8.8.8", "192.168.1.1", "1.1.1.1", "10.77.1.1", "10.0.0.1", "0.0.0.0",
                                 "example.com", "localhost", "", "10.77.0.1.evil.com", "10.77.0.256",
                                 "010.077.000.001", "10.77.0.1 ", None, 167837697, "::1", "169.254.169.254"])
def test_refuses_non_lab_targets(bad):
    with pytest.raises(guard.GuardError):
        guard.check_ip(bad)


@pytest.mark.parametrize("ok", ["10.77.0.1", "10.77.0.2", "10.77.0.3", "127.0.0.1", "127.1.2.3"])
def test_accepts_lab_targets(ok):
    assert guard.check_ip(ok) == ok


@pytest.mark.parametrize("n,cap", [(0, 100), (-1, 100), (101, 100), (True, 100), (1.5, 100), ("5", 100)])
def test_refuses_bad_counts(n, cap):
    with pytest.raises(guard.GuardError):
        guard.check_count(n, cap)


def test_caps_match_the_note():
    assert guard.MAX_PACKETS == 20000 and guard.MAX_RATE_PPS == 2000 and guard.MAX_DATAGRAMS == 5000
    with pytest.raises(guard.GuardError):
        guard.check_count(20001, guard.MAX_PACKETS)
    with pytest.raises(guard.GuardError):
        guard.check_rate(2001)
    with pytest.raises(guard.GuardError):
        guard.check_duration(121)
    assert guard.check_count(20000, guard.MAX_PACKETS) == 20000


@pytest.mark.parametrize("name", ["wlan0", "eth0", "docker0", "br-1234", "", None])
def test_refuses_unknown_interfaces(name):
    with pytest.raises(guard.GuardError):
        guard.check_iface(name)


def test_accepts_lab_interfaces():
    for n in ("lo", "fl-h", "fl-a"):
        assert guard.check_iface(n) == n


def test_port_check():
    for bad in (0, 65536, -1, "80", None, True):
        with pytest.raises(guard.GuardError):
            guard.check_port(bad)
    assert guard.check_port(80) == 80


def test_isolation_check_refuses_host_namespace(monkeypatch):
    monkeypatch.setattr(guard, "visible_interfaces", lambda: {"lo", "wlan0", "docker0"})
    with pytest.raises(guard.GuardError, match="not inside the lab namespace"):
        guard.check_isolated("netns")
    guard.check_isolated("lo")  # loopback mode only targets 127/8
    monkeypatch.setattr(guard, "visible_interfaces", lambda: {"lo", "fl-a"})
    guard.check_isolated("netns")


def test_endpoints_are_constants():
    assert guard.endpoints("netns", "attacker") == ("10.77.0.2", "10.77.0.1")
    assert guard.endpoints("netns", "client") == ("10.77.0.3", "10.77.0.1")
    assert guard.endpoints("lo", "attacker") == (None, "127.0.0.1")
    with pytest.raises(guard.GuardError):
        guard.endpoints("wan", "attacker")


@pytest.mark.parametrize("script", LAB_SCRIPTS, ids=lambda p: p.name)
def test_every_script_dry_runs_without_sockets_or_subprocess(script, monkeypatch, capsys):
    """Run each script's main() in-process with sockets and subprocess forbidden: the default is a dry run."""
    import importlib.util
    def boom(*a, **k):
        raise AssertionError("network or process used in dry run")
    spec = importlib.util.spec_from_file_location("labmod_" + script.stem, script)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # import first: stdlib imports need the real socket class
    monkeypatch.setattr(socket, "socket", boom)
    monkeypatch.setattr(subprocess, "run", boom)
    monkeypatch.setattr(subprocess, "Popen", boom)
    argv = [script.name] + (["--role", "client"] if "--role" in script.read_text() else [])
    monkeypatch.setattr(sys, "argv", argv)
    assert guard.main_guard(mod.main) == 0
    out = capsys.readouterr().out
    assert "DRY RUN" in out and "10.77.0.1" in out


@pytest.mark.parametrize("script", [s for s in LAB_SCRIPTS if s.name.startswith("attack_")], ids=lambda p: p.name)
def test_attack_scripts_reject_over_cap_and_have_no_target_option(script, monkeypatch, capsys):
    import importlib.util
    spec = importlib.util.spec_from_file_location("labmod2_" + script.stem, script)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    text = script.read_text()
    for opt in ("--target", "--host", "--dst", "--ip", "--addr"):
        assert opt not in text
    for arg in ("--count", "--ports", "--top-ports"):
        if arg in text:
            monkeypatch.setattr(sys, "argv", [script.name, arg, "999999"])
            assert guard.main_guard(mod.main) == 3
            assert "refused" in capsys.readouterr().err
            break
    monkeypatch.setattr(sys, "argv", [script.name, "--rate", "5000"]) if "--rate" in text else None
    if "--rate" in text:
        assert guard.main_guard(mod.main) == 3


def test_execute_in_host_namespace_is_refused_before_any_traffic(monkeypatch):
    import importlib.util
    monkeypatch.setattr(guard, "visible_interfaces", lambda: {"lo", "wlan0"})
    def boom(*a, **k):
        raise AssertionError("traffic attempted")
    monkeypatch.setattr(socket, "socket", boom)
    monkeypatch.setattr(subprocess, "run", boom)
    spec = importlib.util.spec_from_file_location("labmod3", ROOT / "lab" / "attack_udp_burst.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(sys, "argv", ["attack_udp_burst.py", "--execute"])
    assert guard.main_guard(mod.main) == 3


def test_shell_scripts_are_syntactically_valid_and_scoped():
    for n in ("netns_up.sh", "netns_down.sh"):
        p = ROOT / "lab" / n
        assert subprocess.run(["bash", "-n", str(p)]).returncode == 0
        text = p.read_text()
        assert "id -u" in text and "flowlab-a" in text
        assert "ip route add default" not in text and "ip_forward" not in text and "iptables" not in text


def test_live_validate_dry_run_and_cap(capsys):
    import live_validate as lv
    assert lv.main(["--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "DRY RUN" in out and "nmap_syn" in out and "sudo" in out
    assert lv.main(["--dry-run", "--runs", "21"]) == 3


def test_live_validate_score_synthetic_pcap(tmp_path, monkeypatch):
    import flowagent as fa
    import live_validate as lv
    sys.path.insert(0, str(ROOT / "tests"))
    from test_live_agent import SYN, ACK, RST, tcp, udp, handshake
    A, B, C = "10.77.0.2", "10.77.0.1", "10.77.0.3"
    pk = []
    for i in range(50):  # SYN scan from the attacker
        pk += [(i * 0.01, tcp(A, 40000 + i, B, 1 + i, SYN)), (i * 0.01 + 0.001, tcp(B, 1 + i, A, 40000 + i, RST | ACK, 0))]
    pk += handshake(5.0, 50000, 8765, C, B)
    pk.sort(key=lambda x: x[0])
    pcap = str(tmp_path / "lab.pcap")
    fa.write_pcap(pcap, pk)
    monkeypatch.setattr(lv, "RUNS", tmp_path / "runs")
    out = lv.score(pcap, "t-01", "nmap_syn", None)
    lines = [json.loads(l) for l in out.read_text().splitlines()]
    assert lines[0]["prototype"] is True and "live-proto" in lines[0]["model_version"]
    flows = lines[1:]
    assert sum(1 for f in flows if f["truth"] == "attack") == 50 and sum(1 for f in flows if f["truth"] == "benign") == 1
    assert all(0 <= f["p_attack"] <= 1 and f["verdict"] in ("normal", "review", "attack") for f in flows)
