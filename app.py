import psutil
import netifaces
import subprocess
import tkinter as tk
from tkinter import ttk, messagebox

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
        for conn in p.net_connections(kind='inet'):
            if conn.raddr:
                ips.add(conn.raddr.ip)
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        pass
    return list(ips)

def list_interfaces():
    """Return active interfaces mapped to their IPv4 and gateway.

    Filter criteria for "active":
    - interface must be UP according to psutil.net_if_stats()
    - must have a non-loopback, non-APIPA IPv4 address
    - must have an associated gateway (either specific or default)

    This reduces virtual/inactive adapters from the list shown in the UI.
    """
    interfaces = {}
    gateways = netifaces.gateways()
    # default gateway tuple is like (gw_ip, iface) under gateways['default'][AF_INET]
    default = gateways.get('default', {}).get(netifaces.AF_INET)
    default_gw_ip = default[0] if default else None

    # Build a mapping iface -> gateway IP from AF_INET entries.
    # netifaces.gateways().get(AF_INET) may be a list of tuples or a dict depending on platform.
    iface_to_gw = {}
    af_inet = gateways.get(netifaces.AF_INET)
    if isinstance(af_inet, list):
        for entry in af_inet:
            # entry may be (gw, iface) or (gw, iface, is_default)
            if len(entry) >= 2:
                gw_ip, gw_iface = entry[0], entry[1]
                iface_to_gw[gw_iface] = gw_ip
    elif isinstance(af_inet, dict):
        # Some platforms return a mapping; values may be tuples
        for gw_iface, gw_info in af_inet.items():
            if isinstance(gw_info, tuple) and len(gw_info) >= 1:
                gw_ip = gw_info[0]
                iface_to_gw[gw_iface] = gw_ip

    stats = psutil.net_if_stats()

    for iface in netifaces.interfaces():
        st = stats.get(iface)
        # If we can't determine stats, assume interface may be valid; only skip if stats exist and it's down
        if st is not None and not st.isup:
            continue

        addrs = netifaces.ifaddresses(iface)
        if netifaces.AF_INET not in addrs:
            continue

        ip_info = addrs[netifaces.AF_INET][0]
        ip = ip_info.get('addr')
        if not ip:
            continue
        # skip loopback and APIPA addresses
        if ip.startswith('127.') or ip.startswith('169.254.'):
            continue

        gw = iface_to_gw.get(iface) or default_gw_ip
        if not gw:
            continue

        interfaces[iface] = {"ip": ip, "gw": gw}

    return interfaces

def add_route(ip, gw):
    try:
        cmd = ["route", "ADD", ip, "MASK", "255.255.255.255", gw]
        subprocess.run(cmd, check=True, shell=True)
        return True
    except subprocess.CalledProcessError:
        return False


class SearchableCombobox(ttk.Combobox):
    """A small extension to ttk.Combobox that filters its dropdown as the user types.

    - Keeps an internal copy of all values in `_all_values`.
    - On key release it filters values to those that start with the typed text (case-insensitive).
    - Clicking the widget restores the full list.
    """
    def __init__(self, master=None, **kwargs):
        values = kwargs.pop('values', [])
        super().__init__(master, values=values, **kwargs)
        self._all_values = list(values)
        # Bind key releases to filter the list
        self.bind('<KeyRelease>', self._on_keyrelease)
        # When clicking, restore full list so user can see everything
        self.bind('<Button-1>', self._on_click)

    def set_values(self, values):
        self._all_values = list(values)
        self['values'] = self._all_values

    def _on_click(self, event):
        # Restore the full values so the dropdown shows everything on click
        self['values'] = self._all_values

    def _on_keyrelease(self, event):
        text = self.get()
        if text == '':
            self['values'] = self._all_values
            return
        filtered = [v for v in self._all_values if v.lower().startswith(text.lower())]
        self['values'] = filtered
        if filtered:
            # Open the dropdown to show matches
            try:
                self.event_generate('<Down>')
            except Exception:
                pass


def list_app_parents():
    """Return a list of (pid, name) where pid is the chosen 'parent' PID for that application name.

    Logic:
    - Group processes by name.
    - For each name, look for processes whose parent PID is NOT another PID in the same name group — those are considered parent candidates.
    - If candidates exist pick the smallest PID among them (deterministic); otherwise fall back to the smallest PID in the group.
    This gives one representative parent PID per application name, which we use in the UI.
    """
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
        # candidates whose parent is not in the same-name set
        candidates = [pid for pid, ppid in items if ppid not in pid_set]
        if candidates:
            parent_pid = min(candidates)
        else:
            parent_pid = min(pids)
        results.append((parent_pid, name))
    # sort results by name for stable UI ordering
    results.sort(key=lambda x: x[1].lower())
    return results


def get_all_pids_for_parent(parent_pid):
    """Return a list of PIDs including the parent and all descendant child PIDs (recursive)."""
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


def get_ips_for_pids(pids):
    """Collect unique connection IPs for a list of PIDs."""
    ips = set()
    for pid in pids:
        for ip in get_ips_for_process(pid):
            ips.add(ip)
    return list(ips)

# ---------------- GUI ----------------
class AppRouter(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("App Router")
        self.geometry("500x400")
        self.resizable(False, False)

        # Processes (one entry per application name, mapped to a parent PID)
        self.app_parents = list_app_parents()  # list of (pid, name)
        tk.Label(self, text="Select Application:").pack(pady=5)
        # Prepare display strings and a mapping back to parent pid so we can keep filtered lists
        self.proc_display = [f"{name} (Parent PID {pid})" for pid, name in self.app_parents]
        self.display_to_pid = {f"{name} (Parent PID {pid})": pid for pid, name in self.app_parents}
        self.proc_combo = SearchableCombobox(self, values=self.proc_display)
        self.proc_combo.pack(fill='x', padx=10)

        # Interfaces
        self.interfaces = list_interfaces()
        tk.Label(self, text="Select Interface:").pack(pady=5)
        self.iface_combo = ttk.Combobox(self, values=[f"{iface} - {data['ip']} GW {data['gw']}" for iface, data in self.interfaces.items()])
        self.iface_combo.pack(fill='x', padx=10)

        # Buttons
        tk.Button(self, text="Fetch IPs", command=self.fetch_ips).pack(pady=10)
        tk.Button(self, text="Apply Routing", command=self.apply_routes).pack()

        # Output box
        self.output = tk.Text(self, height=10)
        self.output.pack(fill='both', padx=10, pady=10)

        self.ips = []

    def fetch_ips(self):
        sel = self.proc_combo.get()
        if not sel:
            messagebox.showerror("Error", "Please select a process")
            return

        pid = self.display_to_pid.get(sel)
        if pid is None:
            # Try a best-effort match (user may have typed a partial display string)
            for disp, p in self.display_to_pid.items():
                if disp.lower().startswith(sel.lower()):
                    pid = p
                    break

        if pid is None:
            messagebox.showerror("Error", "Please select a valid process from the list")
            return

        # Collect IPs from the parent process and all its children
        all_pids = get_all_pids_for_parent(pid)
        self.ips = get_ips_for_pids(all_pids)

        self.output.delete(1.0, tk.END)
        if not self.ips:
            self.output.insert(tk.END, "No active connections found.\n")
        else:
            self.output.insert(tk.END, "Active IPs:\n")
            for ip in self.ips:
                self.output.insert(tk.END, f" - {ip}\n")

    def apply_routes(self):
        if not self.ips:
            messagebox.showerror("Error", "No IPs found. Fetch IPs first.")
            return
        iface_choice = self.iface_combo.current()
        if iface_choice == -1:
            messagebox.showerror("Error", "Please select an interface")
            return

        gw = list(self.interfaces.values())[iface_choice]['gw']
        success_count = 0
        for ip in self.ips:
            if add_route(ip, gw):
                self.output.insert(tk.END, f"[+] Routed {ip} -> {gw}\n")
                success_count += 1
            else:
                self.output.insert(tk.END, f"[!] Failed to route {ip}\n")

        messagebox.showinfo("Done", f"Routes added: {success_count}/{len(self.ips)}")

if __name__ == "__main__":
    app = AppRouter()
    app.mainloop()
