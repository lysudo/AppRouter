import psutil
import subprocess
import netifaces

def list_processes():
    procs = []
    for p in psutil.process_iter(['pid', 'name']):
        try:
            procs.append((p.info['pid'], p.info['name']))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return procs

def get_ips_for_process(pid):
    ips = set()
    try:
        p = psutil.Process(pid)
        for conn in p.connections(kind='inet'):
            if conn.raddr:
                ips.add(conn.raddr.ip)
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        pass
    return list(ips)

def list_interfaces():
    interfaces = {}
    for iface in netifaces.interfaces():
        addrs = netifaces.ifaddresses(iface)
        if netifaces.AF_INET in addrs:
            ip_info = addrs[netifaces.AF_INET][0]
            ip = ip_info.get('addr')
            gw = netifaces.gateways().get('default', {}).get(netifaces.AF_INET, [None])[0]
            if ip:
                interfaces[iface] = {"ip": ip, "gw": gw}
    return interfaces

def add_route(ip, gw):
    try:
        cmd = ["route", "ADD", ip, "MASK", "255.255.255.255", gw]
        subprocess.run(cmd, check=True, shell=True)
        print(f"[+] Route added: {ip} -> {gw}")
    except subprocess.CalledProcessError:
        print(f"[!] Failed to add route for {ip}")

def main():
    # Step 1: Select process
    procs = list_processes()
    for i, (pid, name) in enumerate(procs[:50]):  # show first 50
        print(f"{i}: {name} (PID {pid})")
    choice = int(input("\nSelect app index: "))
    pid = procs[choice][0]

    # Step 2: Get IPs used by app
    ips = get_ips_for_process(pid)
    if not ips:
        print("No active connections found for this process.")
        return
    print("\nActive IPs:")
    for ip in ips:
        print(" -", ip)

    # Step 3: Select interface
    ifaces = list_interfaces()
    print("\nAvailable interfaces:")
    for i, (iface, data) in enumerate(ifaces.items()):
        print(f"{i}: {iface} - IP {data['ip']} GW {data['gw']}")
    iface_choice = int(input("\nSelect interface index: "))
    gw = list(ifaces.values())[iface_choice]['gw']

    # Step 4: Add static routes
    print("\nAdding routes...")
    for ip in ips:
        add_route(ip, gw)

if __name__ == "__main__":
    main()