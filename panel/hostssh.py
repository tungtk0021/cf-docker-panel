"""The SSH port of the machine itself. The panel only holds the Docker socket, so a one-off
privileged container enters the host's namespaces and runs apps/ssh/host_ssh.sh there."""
from . import docker, store
from .store import PanelError

IMAGE = "cf-docker-panel:local"  # already there, and it has nsenter


def port(new=None):
    """The port sshd listens on; with `new`, move sshd there first."""
    result = docker.run(
        ["run", "--rm", "-i", "--privileged", "--pid=host", "--network=host", "--entrypoint", "nsenter",
         IMAGE, "-t", "1", "-m", "-u", "-i", "-n", "-p", "--", "/bin/bash", "-s", "--",
         *([str(new)] if new else [])],
        input=(store.APPS_DIR / "ssh" / "host_ssh.sh").read_text(), timeout=120, check=False)
    output = result.stdout.strip().splitlines()
    if result.returncode != 0 or not output or not output[-1].isdigit():
        raise PanelError("err.ssh_port", message=(result.stderr.strip().splitlines() or ["?"])[-1])
    return int(output[-1])
