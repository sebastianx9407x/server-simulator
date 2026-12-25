import os
import platform
import time
import subprocess
import sys

if platform.system() != "Linux":
    sys.exit(f"platform.system() {platform.system()} != Linux")

if os.geteuid() != 0:
    sys.exit("Must be ran with sudo")

SERVER_NAMESPACE = "server"
SERVER_VETH = "veth_server"
SERVER_VETH_PEER = "eth0"

CLIENT_NETNS_PRE = "client"
CLIENT_VETH_PRE = "veth_client"
CLIENT_PEER = "eth0"
CLIENT_COUNT = 3

BRIDGE_VBR = "vbr_bridge"

def create_ip(machine_number: int) -> str:
    return f"10.0.0.{machine_number}/24"

class NetworkNamespace:
    def __init__(self, namespace: str, veth: str, peer: str, ip: str):

        self.namespace = namespace
        self.veth = veth
        self.peer = peer
        self.ip = ip
        self.up = False
        self._create_network_namespace()

    def __str__(self):
        return f"NetworkNamespace: {self.namespace} {self.veth} {self.peer} {self.ip} {self.up}"

    def _create_network_namespace(self) -> None:
        try:
            subprocess.run(["sudo", "ip", "netns", "add", self.namespace], check=True)
            subprocess.run(
                    ["sudo", "ip", "link", "add", self.veth, "type", "veth", "peer", self.peer],
                    check=True,
                    )
            subprocess.run(
                    ["sudo", "ip", "link", "set", self.veth, "up"],
                    check=True,
                    )
            subprocess.run(
                    ["sudo", "ip", "link", "set", self.peer, "netns", self.namespace], check=True
                    )
            subprocess.run(
                    ["sudo", "ip", "netns", "exec", self.namespace, "ip", "link", "set", "lo", "up"],
                    check=True,
                    )
            subprocess.run(
                    ["sudo", "ip", "netns", "exec", self.namespace, "ip", "link", "set", self.peer, "up"],
                    check=True,
                    )
            subprocess.run(
                    ["sudo", "ip", "netns", "exec", self.namespace, "ip", "addr", "add", self.ip, "dev", self.peer],
                    check=True,
                    )
            self.up = True;

        except subprocess.CalledProcessError as e:
            print(f"Error creating namepace '{self.namespace}' with error: {e}")

class NetworkBridge:
    def __init__(self, name):
        self.name = name
        self.up = False
        self._create_bridge()

    def __str__(self):
        result = subprocess.run(["bridge", "link", "show", self.name], text=True, capture_output =True, check=True)
        connections = result.stdout
        return f"Bridge `{self.name}` with connections:\n{connections}"


    def connect_machine(self, machine_veth: str):
        try:
            subprocess.run(["sudo", "ip", "link", "set", machine_veth, "master", self.name], check=True)
        except subprocess.CalledProcessError as e:
            print(f"Error conntecting '{self.name}' to '{machine_veth}' with error : {e}")

    def _create_bridge(self):
        try:
            subprocess.run(["sudo", "ip", "link", "add", "name", self.name, "type", "bridge"], check=True)
            subprocess.run(["sudo", "ip", "link", "set", self.name, "up"], check =True)
            self.up = True
        except subprocess.CalledProcessError as e:
            print(f"Creating bridge error: {e}")


def cleanup_network_namespace() -> None:
    for vdev in (os.listdir("/sys/class/net/")):
        if SERVER_VETH in vdev or CLIENT_VETH_PRE in vdev or BRIDGE_VBR in vdev :
            subprocess.run(["ip", "link", "delete", vdev], check=True)

    for name in (os.listdir("/var/run/netns/")):
        if SERVER_NAMESPACE in name or CLIENT_NETNS_PRE in name:
            subprocess.run(["ip", "netns", "delete", name], check=True)

def create_lan():
    cleanup_network_namespace()
    bridge = NetworkBridge(BRIDGE_VBR)
    if not bridge.up:
        return False

    network_namespaces = []
    netns_ip = create_ip(len(network_namespaces) + 1)
    temp_netns = NetworkNamespace(SERVER_NAMESPACE, SERVER_VETH, SERVER_VETH_PEER, netns_ip)
    if not temp_netns.up:
        return False;
    network_namespaces.append(temp_netns)
    bridge.connect_machine(temp_netns.veth)

    for i in range(CLIENT_COUNT):
        netns_ip = create_ip(len(network_namespaces) + 1)
        temp_netns = NetworkNamespace(f"{CLIENT_NETNS_PRE}{i}", f"{CLIENT_VETH_PRE}{i}", CLIENT_PEER, netns_ip)
        if not temp_netns.up:
            return False
        network_namespaces.append(temp_netns)
        bridge.connect_machine(temp_netns.veth)

    print(bridge)
    print("With NetworkNamespaces:")
    for netns in network_namespaces:
        print(netns)


def main():
    create_lan()


if __name__ == "__main__":
    main()







