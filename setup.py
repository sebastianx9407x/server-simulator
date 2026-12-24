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

class NetworkNamespace:
    def __init__(self, namespace: str, veth: str, peer: str, ip: str):
        self.namespace = namespace
        self.veth = veth
        self.peer = peer
        self.ip = ip


def create_ip(machine_number: int) -> str:
    return f"10.0.0.{machine_number}/24"

def cleanup_network_namespace() -> None:
    for vdev in (os.listdir("/sys/class/net/")):
        if SERVER_VETH in vdev or CLIENT_VETH_PRE in vdev or BRIDGE_VBR in vdev :
            subprocess.run(["ip", "link", "delete", vdev], check=True)

    for name in (os.listdir("/var/run/netns/")):
        if SERVER_NAMESPACE in name or CLIENT_NETNS_PRE in name:
            subprocess.run(["ip", "netns", "delete", name], check=True)

def create_network_namespace(netns: NetworkNamespace) -> None:
    try:
        subprocess.run(["sudo", "ip", "netns", "add", netns.namespace], check=True)
        subprocess.run(
            ["sudo", "ip", "link", "add", netns.veth, "type", "veth", "peer", netns.peer],
            check=True,
        )
        subprocess.run(
            ["sudo", "ip", "link", "set", netns.veth, "up"],
            check=True,
        )
        subprocess.run(
            ["sudo", "ip", "link", "set", netns.peer, "netns", netns.namespace], check=True
        )
        subprocess.run(
            ["sudo", "ip", "netns", "exec", netns.namespace, "ip", "link", "set", "lo", "up"],
            check=True,
        )
        subprocess.run(
            ["sudo", "ip", "netns", "exec", netns.namespace, "ip", "link", "set", netns.peer, "up"],
            check=True,
        )
        subprocess.run(
            ["sudo", "ip", "netns", "exec", netns.namespace, "ip", "addr", "add", netns.ip, "dev", netns.peer],
            check=True,
        )
    except subprocess.CalledProcessError as e:
        print(f"Error creating namepace '{netns.namespace}' with error: {e}")
        raise

def create_bridge(name: str):
    try:
        subprocess.run(["sudo", "ip", "link", "add", "name", name, "type", "bridge"], check=True)
        subprocess.run(["sudo", "ip", "link", "set", name, "up"], check =True)
    except subprocess.CalledProcessError as e:
        print(f"Creating bridge error: {e}")


def connect_bridge_machine(bridge: str, machine_veth: str):

    try:
        subprocess.run(["sudo", "ip", "link", "set", machine_veth, "master", bridge], check=True)
    except subprocess.CalledProcessError as e:
        print(f"Creating bridge error: {e}")

def create_lan():
    cleanup_network_namespace()

    machines = []
    netns_ip = create_ip(len(machines) + 1)
    netns = NetworkNamespace(SERVER_NAMESPACE, SERVER_VETH, SERVER_VETH_PEER, netns_ip)
    create_network_namespace(netns)
    machines.append(netns)

    for i in range(CLIENT_COUNT):
        netns_ip = create_ip(len(machines) + 1)
        netns = NetworkNamespace(f"{CLIENT_NETNS_PRE}{i}", f"{CLIENT_VETH_PRE}{i}", CLIENT_PEER, netns_ip)
        create_network_namespace(netns)
        machines.append(netns)


    create_bridge(BRIDGE_VBR)

    for machine in machines:
        connect_bridge_machine(BRIDGE_VBR, machine.veth)




create_lan()







