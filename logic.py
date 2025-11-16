import psutil
import netifaces
import subprocess

__all__ = [
    'get_ips_for_process',
    'get_ips_for_pids',
    'get_all_pids_for_parent',
    'list_app_parents',
    'add_route',
    'list_active_interfaces'
]

def get_ips_for_process(pid: int):
    ips = set()
    try:
        p = psutil.Process(pid)
        for conn in p.connections(kind='inet'):
            if conn.raddr:
                ips.add(conn.raddr.ip)
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        pass
    return list(ips)


def get_ips_for_pids(pids):
    ips = set()
    for pid in pids:
        for ip in get_ips_for_process(pid):
            ips.add(ip)
    return list(ips)


def get_all_pids_for_parent(parent_pid: int):
    pids = set()
    try:
        p = psutil.Process(parent_pid)
        pids.add(p.pid)
        for child in p.children(recursive=True):
            try:
                pids.add(child.pid)
            except Exception:
                pass
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        pass
    return list(pids)


def list_app_parents():
    by_name = {}
    for p in psutil.process_iter(['pid', 'name', 'ppid']):
        try:
            name = p.info.get('name') or '<unknown>'
            pid = p.info.get('pid')
            ppid = p.info.get('ppid')
            by_name.setdefault(name, []).append((pid, ppid))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    results = []
    for name, items in by_name.items():
        pids = [pid for pid, _ in items]
        pid_set = set(pids)
        candidates = [pid for pid, ppid in items if ppid not in pid_set]
        parent_pid = min(candidates) if candidates else min(pids)
        results.append((parent_pid, name))
    results.sort(key=lambda x: x[1].lower())
    return results


def add_route(ip: str, gw: str) -> bool:
    try:
        cmd = ["route", "ADD", ip, "MASK", "255.255.255.255", gw]
        subprocess.run(cmd, check=True, shell=True)
        return True
    except subprocess.CalledProcessError:
        return False


def list_active_interfaces():
    interfaces = {}
    gateways = netifaces.gateways()
    default_entry = gateways.get('default', {}).get(netifaces.AF_INET)
    default_gw_ip = default_entry[0] if default_entry else None

    iface_to_gw = {}
    af_inet = gateways.get(netifaces.AF_INET)
    if isinstance(af_inet, list):
        for entry in af_inet:
            if len(entry) >= 2:
                gw_ip, gw_iface = entry[0], entry[1]
                iface_to_gw[gw_iface] = gw_ip
    elif isinstance(af_inet, dict):
        for gw_iface, gw_info in af_inet.items():
            if isinstance(gw_info, tuple) and len(gw_info) >= 1:
                iface_to_gw[gw_iface] = gw_info[0]

    stats = psutil.net_if_stats()

    for iface in netifaces.interfaces():
        st = stats.get(iface)
        if st is not None and not st.isup:
            continue
        addrs = netifaces.ifaddresses(iface)
        if netifaces.AF_INET not in addrs:
            continue
        ip_info = addrs[netifaces.AF_INET][0]
        ip = ip_info.get('addr')
        if not ip or ip.startswith('127.') or ip.startswith('169.254.'):
            continue
        gw = iface_to_gw.get(iface) or default_gw_ip
        if not gw:
            continue
        interfaces[iface] = {"ip": ip, "gw": gw}

    return interfaces
