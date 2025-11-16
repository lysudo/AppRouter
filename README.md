# App Router (CustomTkinter Refactor)

Refactored from a single `app.py` file into a modular structure using **CustomTkinter** for the GUI.

## Structure
- `logic.py` – Process enumeration, parent/child PID aggregation, interface filtering, route addition.
- `gui.py` – CustomTkinter-based GUI (`AppRouter`), searchable application combo box, interface selection, output display.
- `app.py` – Thin entry point importing `AppRouter` for backwards compatibility.
- `requirements.txt` – Python dependencies.

## Features
- Searchable application dropdown (type to filter by prefix).
- Aggregates IP connections from a parent process and all its children.
- Filters interfaces to show only active, routable IPv4 adapters.
- Adds static routes for each collected remote IP to the selected gateway.

## Install
```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

## Run
```powershell
python app.py
```

## Notes
- If `CTkTextbox` isn't available in your installed version of CustomTkinter, a standard Tk `Text` widget is used as fallback.
- Interface filtering may need tweaks if your environment uses unusual virtual adapters; adjust `list_active_interfaces()` in `logic.py`.

## Future Improvements
- Make interface dropdown searchable (reuse the `SearchableCTkComboBox`).
- Fuzzy/substring search for applications.
- Display child process count per application.
