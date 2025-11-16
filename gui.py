import tkinter.messagebox as messagebox
import customtkinter as ctk
from logic import (
    list_app_parents,
    get_all_pids_for_parent,
    get_ips_for_pids,
    add_route,
    list_active_interfaces,
)

class SearchableCTkComboBox(ctk.CTkComboBox):
    """A searchable combo box using starts-with filtering.
    User types; on key release we filter the internal list.
    """
    def __init__(self, master=None, **kwargs):
        values = kwargs.pop('values', [])
        super().__init__(master, values=values, **kwargs)
        self._all_values = list(values)
        self.bind('<KeyRelease>', self._on_keyrelease)

    def set_values(self, values):
        self._all_values = list(values)
        self.configure(values=self._all_values)

    def _on_keyrelease(self, event):
        text = self.get().strip()
        if not text:
            self.configure(values=self._all_values)
            return
        filtered = [v for v in self._all_values if v.lower().startswith(text.lower())]
        self.configure(values=filtered if filtered else self._all_values)

class AppRouter(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("App Router")
        self.geometry("600x500")
        ctk.set_default_color_theme("blue")

        # Data initialization
        self.app_parents = list_app_parents()  # list of (pid, name)
        self.proc_display = [f"{name} (Parent PID {pid})" for pid, name in self.app_parents]
        self.display_to_pid = {f"{name} (Parent PID {pid})": pid for pid, name in self.app_parents}
        self.interfaces = list_active_interfaces()

        # Layout frames
        self.main_frame = ctk.CTkFrame(self)
        self.main_frame.pack(fill='both', expand=True, padx=10, pady=10)

        # Application selection
        self.app_label = ctk.CTkLabel(self.main_frame, text="Select Application:")
        self.app_label.pack(anchor='w')
        self.proc_combo = SearchableCTkComboBox(self.main_frame, values=self.proc_display, width=400)
        self.proc_combo.pack(fill='x', pady=5)

        # Interface selection
        self.iface_label = ctk.CTkLabel(self.main_frame, text="Select Interface:")
        self.iface_label.pack(anchor='w', pady=(10, 0))
        self.iface_display = [f"{iface} - {data['ip']} GW {data['gw']}" for iface, data in self.interfaces.items()]
        self.iface_combo = ctk.CTkComboBox(self.main_frame, values=self.iface_display, width=400)
        if self.iface_display:
            self.iface_combo.set(self.iface_display[0])
        self.iface_combo.pack(fill='x', pady=5)

        # Buttons
        self.button_frame = ctk.CTkFrame(self.main_frame)
        self.button_frame.pack(fill='x', pady=10)
        self.fetch_button = ctk.CTkButton(self.button_frame, text="Fetch IPs", command=self.fetch_ips)
        self.fetch_button.pack(side='left', padx=(0, 10))
        self.route_button = ctk.CTkButton(self.button_frame, text="Apply Routing", command=self.apply_routes)
        self.route_button.pack(side='left')

        # Output textbox
        try:
            from customtkinter import CTkTextbox  # Available in newer versions
            self.output = CTkTextbox(self.main_frame, height=200)
        except Exception:
            # Fallback to legacy text widget inside a frame
            import tkinter as tk
            self.output = tk.Text(self.main_frame, height=12)
        self.output.pack(fill='both', expand=True, pady=(10, 0))

        self.ips = []

    def fetch_ips(self):
        sel = self.proc_combo.get().strip()
        if not sel:
            messagebox.showerror("Error", "Please select a process")
            return
        pid = self.display_to_pid.get(sel)
        if pid is None:
            for disp, p in self.display_to_pid.items():
                if disp.lower().startswith(sel.lower()):
                    pid = p
                    break
        if pid is None:
            messagebox.showerror("Error", "Please select a valid process from the list")
            return
        all_pids = get_all_pids_for_parent(pid)
        self.ips = get_ips_for_pids(all_pids)
        self.output.delete('1.0', 'end')
        if not self.ips:
            self.output.insert('end', "No active connections found.\n")
        else:
            self.output.insert('end', "Active IPs:\n")
            for ip in self.ips:
                self.output.insert('end', f" - {ip}\n")

    def apply_routes(self):
        if not self.ips:
            messagebox.showerror("Error", "No IPs found. Fetch IPs first.")
            return
        iface_choice = self.iface_combo.get().strip()
        if not iface_choice:
            messagebox.showerror("Error", "Please select an interface")
            return
        # Extract iface name before first ' - '
        iface_name = iface_choice.split(' - ')[0]
        data = self.interfaces.get(iface_name)
        if not data:
            messagebox.showerror("Error", "Interface data not found")
            return
        gw = data['gw']
        success = 0
        for ip in self.ips:
            if add_route(ip, gw):
                self.output.insert('end', f"[+] Routed {ip} -> {gw}\n")
                success += 1
            else:
                self.output.insert('end', f"[!] Failed to route {ip}\n")
        messagebox.showinfo("Done", f"Routes added: {success}/{len(self.ips)}")
