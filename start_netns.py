import os
import platform
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from threading import Thread


class NetworkError(Exception):
    pass


class NetworkNamespace:
    def __init__(
        self, name: str, veth: str, peer: str, ip: str, isolated: bool = False
    ) -> None:
        self.name = name
        self.veth = veth
        self.peer = peer
        self.ip = ip
        self.up = False
        self.isolated = isolated

        self.proc: subprocess.Popen[str] | None = None
        self.thread: Thread | None = None
        self.last_stdout: str = ""
        self._create_network_namespace()

    def __repr__(self) -> str:

        return f"netns: {self.name}, veth: {self.veth}, peer: {self.peer}, ip: {self.ip}, up: {self.up}, isolated: {self.isolated}"

    def stop(self) -> None:
        self.kill_proc()
        subprocess.run(["sudo", "ip", "netns", "delete", self.name], check=True)
        self.up = False

    def kill_proc(self) -> None:
        if self.thread:
            self.thread.join()

        if self.proc is None:
            return

        self.proc.terminate()

        try:
            self.proc.wait(timeout=1)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()

    def capture_stdout(self) -> None:
        if self.proc is None:
            raise RuntimeError(f"Process for {self.name} was never created")

        if self.proc.stdout is None:
            raise RuntimeError(f"stdout for {self.name} {self.proc} was never created")

        for line in self.proc.stdout:
            self.last_stdout = line.strip()

    def exec(
        self,
        *args: str,
    ) -> None:
        try:
            self.kill_proc()
            command = ["ip", "netns", "exec", self.name] + list(args)
            self.proc = subprocess.Popen(command, stdout=subprocess.PIPE, text=True)
            self.thread = Thread(target=self.capture_stdout, daemon=True)
            self.thread.start()
        except subprocess.CalledProcessError as e:
            print(f"Error executing command {str(*args)}: {e}")

    def _create_network_namespace(self) -> None:
        try:
            subprocess.run(["sudo", "ip", "netns", "add", self.name], check=True)
            subprocess.run(
                [
                    "sudo",
                    "ip",
                    "link",
                    "add",
                    self.veth,
                    "type",
                    "veth",
                    "peer",
                    self.peer,
                ],
                check=True,
            )
            subprocess.run(
                ["sudo", "ip", "link", "set", self.veth, "up"],
                check=True,
            )
            subprocess.run(
                ["sudo", "ip", "link", "set", self.peer, "netns", self.name],
                check=True,
            )
            subprocess.run(
                [
                    "sudo",
                    "ip",
                    "netns",
                    "exec",
                    self.name,
                    "ip",
                    "link",
                    "set",
                    "lo",
                    "up",
                ],
                check=True,
            )
            subprocess.run(
                [
                    "sudo",
                    "ip",
                    "netns",
                    "exec",
                    self.name,
                    "ip",
                    "link",
                    "set",
                    self.peer,
                    "up",
                ],
                check=True,
            )
            subprocess.run(
                [
                    "sudo",
                    "ip",
                    "netns",
                    "exec",
                    self.name,
                    "ip",
                    "addr",
                    "add",
                    self.ip,
                    "dev",
                    self.peer,
                ],
                check=True,
            )
            self.up = True
        except subprocess.CalledProcessError as e:
            print(f"Error creating namepace '{self.name}' with error: {e}")


class NetworkBridge:
    def __init__(self, name: str) -> None:
        self.name = name
        self.up = False
        self.isolated: list[NetworkNamespace] = []
        self.non_isolated: list[NetworkNamespace] = []
        self._create_bridge()

    def __repr__(self) -> str:
        result = subprocess.run(
            ["bridge", "-p", "link", "show", self.name],
            text=True,
            capture_output=True,
            check=True,
        )
        connections = result.stdout
        return f"Bridge `{self.name}` with connections:\n{connections}"

    def stop(self) -> None:
        subprocess.run(["ip", "link", "delete", self.name], check=True)

    def connect_netns(self, netns: NetworkNamespace) -> None:
        try:
            subprocess.run(
                ["sudo", "ip", "link", "set", netns.veth, "master", self.name],
                check=True,
            )
            if netns.isolated:
                subprocess.run(
                    [
                        "sudo",
                        "ip",
                        "link",
                        "set",
                        "dev",
                        netns.veth,
                        "type",
                        "bridge_slave",
                        "isolated",
                        "on",
                    ],
                    check=True,
                )
                self.isolated.append(netns)
            else:
                self.non_isolated.append(netns)
        except subprocess.CalledProcessError as e:
            print(f"Error conntecting '{self.name}' to '{netns}' with error : {e}")

    def _create_bridge(self) -> None:
        try:
            subprocess.run(
                ["sudo", "ip", "link", "add", "name", self.name, "type", "bridge"],
                check=True,
            )
            subprocess.run(["sudo", "ip", "link", "set", self.name, "up"], check=True)
            self.up = True
        except subprocess.CalledProcessError as e:
            print(f"Creating bridge error: {e}")


class Network:
    # Creates a lan enviornment with N namespaces
    NETNS_PRE = "ns"
    VETH_PRE = "veth"
    VETH_PEER = "veth"
    BRIDGE = "vbr"

    def __init__(self, non_isolated: int, isolated: int) -> None:
        self.non_isolated = non_isolated
        self.isolated = isolated
        self.n = non_isolated + isolated
        self.namespaces: dict[str, NetworkNamespace] = {}
        self.bridge: NetworkBridge | None = None

    def __str__(self) -> str:
        return f"{self.bridge}\nNetworkNamespaces:\n{'\n'.join(f'  {key}: {val}' for key, val in self.namespaces.items())}"

    # TODO verify everyhting is up
    def run(self) -> None:
        self._create_bridge()
        self._create_namespaces()

    def stop(self) -> None:
        for ns in self.namespaces.values():
            ns.stop()
        if self.bridge:
            self.bridge.stop()

    def exec(self, netns_name: str, *args: str) -> bool:
        netns = self.namespaces.get(netns_name)
        if not netns:
            print(f"{netns_name} does not exist")
            return False
        netns.exec(*args)
        return True

    def get_namespaces(
        self, condition: Callable[[NetworkNamespace], bool] | None = None
    ) -> list[NetworkNamespace]:
        if condition is None:
            return list(self.namespaces.values())
        return [ns for ns in self.namespaces.values() if condition(ns)]

    def get_procs_snapshot(self) -> str:
        snapshot = "Network:\n"
        if self.bridge is not None:
            snapshot += f"  bridge: {self.bridge.name}\n"

        for key, value in self.namespaces.items():
            snapshot += f"  {key} : {value.last_stdout}\n"
        return snapshot

    def _create_bridge(self) -> None:
        self.bridge = NetworkBridge(self.BRIDGE)

    def _create_namespaces(self) -> None:
        if self.bridge is None:
            raise NetworkError("Bridge has not been created")

        for i in range(self.n):
            netns_name = f"{self.NETNS_PRE}{i}"
            isolated = not i < self.non_isolated
            netns = NetworkNamespace(
                netns_name,
                f"{self.VETH_PRE}{i}",
                self.VETH_PEER,
                f"10.0.0.{i + 1}/24",
                isolated,
            )
            self.namespaces[netns_name] = netns
            self.bridge.connect_netns(netns)


def main() -> None:

    if platform.system() != "Linux":
        sys.exit(f"platform.system() {platform.system()} != Linux")

    if os.geteuid() != 0:
        sys.exit("Must be ran with sudo")

    PYTHON3 = shutil.which("python3")
    if PYTHON3 is None:
        sys.exit("Could not find python3 path")

    network = Network(1, 2)
    try:
        network.run()
        servers = network.get_namespaces(lambda ns: not ns.isolated)
        clients = network.get_namespaces(lambda ns: ns.isolated)
        if len(servers) == 0:
            raise NetworkError("No servers were initialized")
        if len(clients) == 0:
            print("No clients were initialized")
            return
        server = servers[0]
        server.exec(PYTHON3, "dummy_process.py")
        for client in clients:
            client.exec(PYTHON3, "dummy_process.py")
        while True:
            print("\033[H\033[J", end="")
            print(network)
            print(network.get_procs_snapshot())
            time.sleep(0.1)
    except KeyboardInterrupt as e:
        print(e)
    except NetworkError as e:
        print(e)
    finally:
        print("Shuting down network")
        network.stop()


if __name__ == "__main__":
    main()
