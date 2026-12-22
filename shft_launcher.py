"""SHFT Launcher: a small window that gets everything running.

Start it with:   python shft_launcher.py     (Windows: double-click "Start SHFT.bat")

It can: install the Python packages, look for your MySQL server, try to start it,
test your MySQL user name and password, add demo data, and start or stop the website.
Only Python's built-in tkinter is needed for the window itself.
"""
import json
import os
import queue
import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("SHFT_DATA_DIR", Path.home() / "SHFT_data"))
SETTINGS_FILE = DATA_DIR / "launcher.json"   # remembers everything except the password
IS_WINDOWS = os.name == "nt"
NO_WINDOW = 0x08000000 if IS_WINDOWS else 0   # CREATE_NO_WINDOW
DETACHED = 0x00000008 if IS_WINDOWS else 0    # DETACHED_PROCESS
COMMON_MYSQL_PORTS = (3306, 3307, 3308, 3309, 3305, 8889)  # 8889 is MAMP


# ---------------------------------------------------------------- helpers (no window needed)
def port_open(host, port, timeout=0.6):
    """True if something is listening on host:port."""
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except (OSError, ValueError):
        return False


def find_mysql_ports(host="127.0.0.1"):
    """Ports from the usual list where something is listening."""
    return [p for p in COMMON_MYSQL_PORTS if port_open(host, p)]


def packages_installed():
    """(flask_ok, mysql_connector_ok, matplotlib_ok)."""
    def has(name):
        try:
            __import__(name)
            return True
        except ImportError:
            return False
    return has("flask"), has("mysql.connector"), has("matplotlib")


def test_mysql(host, port, user, password):
    """Try to log in. Returns (kind, message); kind is ok / denied / down / missing / error."""
    try:
        from db_manager import AccessDeniedError, DatabaseManager, ServerUnavailableError
    except ImportError:
        return "missing", "The Python packages are not installed yet. Click 'Install requirements'."
    settings = {"host": host, "port": int(port), "user": user, "password": password}
    try:
        conn = DatabaseManager._open(settings)
    except AccessDeniedError:
        return "denied", (f"MySQL is running, but it rejected user '{user}' and that password. "
                          "Check the user name and password above.")
    except ServerUnavailableError:
        return "down", f"No MySQL server is answering at {host}:{port}."
    except Exception as exc:  # anything else, shown as text
        return "error", f"Could not connect: {exc}"
    try:
        version = conn.get_server_info()
    finally:
        conn.close()
    return "ok", f"Connected to MySQL (server version {version})."


def _run(cmd, timeout=60):
    """Run a command quietly. Returns (exit_code, text)."""
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                              creationflags=NO_WINDOW)
        return done.returncode, (done.stdout + done.stderr).strip()
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, str(exc)


def windows_mysql_services():
    """Names of Windows services that look like MySQL or MariaDB."""
    _, text = _run(["sc", "query", "state=", "all"])
    names = [line.split(":", 1)[1].strip() for line in text.splitlines()
             if line.strip().upper().startswith("SERVICE_NAME")]
    return [n for n in names if "mysql" in n.lower() or "maria" in n.lower()]


def xampp_mysqld():
    """Path of XAMPP's mysqld.exe, if XAMPP is installed in a usual place."""
    for drive in "CDE":
        exe = Path(f"{drive}:\\xampp\\mysql\\bin\\mysqld.exe")
        if exe.exists():
            return exe
    return None


def try_start_mysql(host, port, say):
    """Try the usual ways of starting MySQL. `say` receives progress lines."""
    if port_open(host, port):
        say(f"Something is already listening on {host}:{port}.")
        return True
    if host not in ("127.0.0.1", "localhost", "::1"):
        say("The host is another computer, so this program cannot start it from here.")
        return False

    if IS_WINDOWS:
        services = windows_mysql_services()
        say("Windows services found: " + (", ".join(services) if services else "none"))
        for name in services:
            code, out = _run(["net", "start", name])
            say(f"net start {name}: {out.splitlines()[-1] if out else code}")
            if "denied" in out.lower() or "error 5" in out.lower():
                say("Windows needs Administrator rights for that. Close this window, "
                    "right-click 'Start SHFT.bat' and choose 'Run as administrator'.")
        exe = xampp_mysqld()
        if exe and not port_open(host, port):
            ini = exe.parent / "my.ini"
            say(f"Found XAMPP MySQL at {exe}. Starting it...")
            args = [str(exe), "--standalone"] + ([f"--defaults-file={ini}"] if ini.exists() else [])
            try:
                subprocess.Popen(args, creationflags=NO_WINDOW | DETACHED,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError as exc:
                say(f"Could not start XAMPP MySQL: {exc}")
    elif sys.platform == "darwin":
        if shutil.which("brew"):
            for formula in ("mysql", "mariadb"):
                code, out = _run(["brew", "services", "start", formula])
                say(f"brew services start {formula}: {out.splitlines()[-1] if out else code}")
        else:
            say("Homebrew was not found. Start MySQL from System Settings > MySQL, or MAMP.")
    else:
        for name in ("mysql", "mysqld", "mariadb"):
            code, out = _run(["systemctl", "start", name])
            if code != 0 and shutil.which("pkexec"):
                code, out = _run(["pkexec", "systemctl", "start", name], timeout=120)
            say(f"systemctl start {name}: {'started' if code == 0 else (out or 'failed')}")
            if code == 0:
                break

    for _ in range(20):  # give the server up to 20 seconds to open its port
        if port_open(host, port):
            say("MySQL is now answering.")
            return True
        time.sleep(1)
    say("MySQL still is not answering. It is probably not installed, or it uses another port. "
        "Click 'Help: install MySQL' for the steps.")
    return False


HELP_TEXT = """If this program cannot find a MySQL server, one is not installed (or not running).
The easiest way on Windows is XAMPP:

1. Download XAMPP from https://www.apachefriends.org and install it (keep the MySQL box ticked).
2. Open the XAMPP Control Panel and press Start next to MySQL. It turns green.
3. Come back here. Use host 127.0.0.1, port 3306, user root, and leave the password EMPTY.

Or install the official MySQL Server from https://dev.mysql.com/downloads/installer/
(choose "Server only"). It runs as a Windows service and asks you to set a root password during
setup. Type that password in the Password box here.

Then press 'Test connection'. When it says Connected, press 'Start SHFT'."""


# ---------------------------------------------------------------- the window
class Launcher:
    """The launcher window."""

    def __init__(self, root, tk, ttk, messagebox):
        self.tk, self.ttk, self.messagebox = tk, ttk, messagebox
        self.root = root
        self.proc = None        # the running website, if any
        self.stopping = False
        self.messages = queue.Queue()
        root.title("SHFT Launcher")
        root.protocol("WM_DELETE_WINDOW", self.on_close)

        saved = self.load_settings()
        self.host = tk.StringVar(value=saved.get("host", "127.0.0.1"))
        self.port = tk.StringVar(value=str(saved.get("port", 3306)))
        self.user = tk.StringVar(value=saved.get("user", "root"))
        self.password = tk.StringVar(value="")
        self.web_port = tk.StringVar(value=str(saved.get("web_port", 5000)))
        self.restore = tk.BooleanVar(value=False)

        frame = ttk.Frame(root, padding=12)
        frame.grid(sticky="nsew")
        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(3, weight=1)

        # step 1
        step1 = ttk.LabelFrame(frame, text="Step 1: Python packages", padding=8)
        step1.grid(row=0, column=0, sticky="ew")
        self.pkg_status = ttk.Label(step1, text="")
        self.pkg_status.grid(row=0, column=0, sticky="w")
        ttk.Button(step1, text="Install requirements", command=self.install_requirements
                   ).grid(row=0, column=1, padx=(12, 0))
        step1.columnconfigure(0, weight=1)

        # step 2
        step2 = ttk.LabelFrame(frame, text="Step 2: MySQL server", padding=8)
        step2.grid(row=1, column=0, sticky="ew", pady=8)
        for col, (label, var, width, show) in enumerate((
                ("Host", self.host, 14, None), ("Port", self.port, 6, None),
                ("User", self.user, 12, None), ("Password", self.password, 16, "*"))):
            ttk.Label(step2, text=label).grid(row=0, column=col, sticky="w")
            ttk.Entry(step2, textvariable=var, width=width, show=show
                      ).grid(row=1, column=col, padx=(0, 8), sticky="w")
        self.mysql_status = ttk.Label(step2, text="Not checked yet.", wraplength=520)
        self.mysql_status.grid(row=2, column=0, columnspan=4, sticky="w", pady=(6, 4))
        buttons = ttk.Frame(step2)
        buttons.grid(row=3, column=0, columnspan=4, sticky="w")
        for text, command in (("Find MySQL", self.find_mysql), ("Start MySQL", self.start_mysql),
                              ("Test connection", self.check_connection),
                              ("Help: install MySQL", self.show_help)):
            ttk.Button(buttons, text=text, command=command).pack(side="left", padx=(0, 6))

        # step 3
        step3 = ttk.LabelFrame(frame, text="Step 3: the app", padding=8)
        step3.grid(row=2, column=0, sticky="ew")
        ttk.Label(step3, text="Web port").grid(row=0, column=0, sticky="w")
        ttk.Entry(step3, textvariable=self.web_port, width=6).grid(row=0, column=1, padx=6)
        ttk.Checkbutton(step3, text="Restore latest backup on start", variable=self.restore
                        ).grid(row=0, column=2, padx=6)
        row = ttk.Frame(step3)
        row.grid(row=1, column=0, columnspan=3, sticky="w", pady=(6, 0))
        self.start_button = ttk.Button(row, text="Start SHFT", command=self.start_app)
        self.stop_button = ttk.Button(row, text="Stop SHFT", command=self.stop_app, state="disabled")
        self.open_button = ttk.Button(row, text="Open in browser", command=self.open_browser)
        for widget in (self.start_button, self.stop_button, self.open_button,
                       ttk.Button(row, text="Add demo data", command=self.seed_demo)):
            widget.pack(side="left", padx=(0, 6))
        self.app_status = ttk.Label(step3, text="Stopped.")
        self.app_status.grid(row=2, column=0, columnspan=3, sticky="w", pady=(6, 0))

        # log
        self.log = tk.Text(frame, height=12, width=80, state="disabled", wrap="word")
        self.log.grid(row=3, column=0, sticky="nsew", pady=(8, 0))

        self.refresh_packages()
        self.root.after(150, self.drain)
        self.say("Welcome. Work down the steps. Demo login after adding demo data: "
                 "demo_user / Demo1234")
        self.find_mysql()

    # settings and logging
    @staticmethod
    def load_settings():
        try:
            return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def save_settings(self):
        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            SETTINGS_FILE.write_text(json.dumps({
                "host": self.host.get(), "port": self.port.get(), "user": self.user.get(),
                "web_port": self.web_port.get()}), encoding="utf-8")
        except OSError:
            pass

    def say(self, text):
        """Add a line to the log (safe to call from any thread)."""
        self.messages.put(("log", text))

    def drain(self):
        """Move queued messages onto the screen (runs on the window thread)."""
        try:
            while True:
                kind, text = self.messages.get_nowait()
                if kind == "log":
                    self.log.configure(state="normal")
                    self.log.insert("end", text + "\n")
                    self.log.see("end")
                    self.log.configure(state="disabled")
                elif kind == "mysql":
                    self.mysql_status.configure(text=text)
                elif kind == "app":
                    self.app_status.configure(text=text)
                elif kind == "packages":
                    self.refresh_packages()
                elif kind == "buttons":
                    running = text == "running"
                    self.start_button.configure(state="disabled" if running else "normal")
                    self.stop_button.configure(state="normal" if running else "disabled")
        except queue.Empty:
            pass
        self.root.after(150, self.drain)

    def background(self, work):
        threading.Thread(target=work, daemon=True).start()

    def settings(self):
        return self.host.get().strip(), self.port.get().strip(), self.user.get().strip()

    # step 1
    def refresh_packages(self):
        flask_ok, connector_ok, plot_ok = packages_installed()
        if flask_ok and connector_ok and plot_ok:
            self.pkg_status.configure(text="Flask, mysql-connector-python and matplotlib are installed.")
        else:
            missing = [n for n, ok in (("Flask", flask_ok), ("mysql-connector-python", connector_ok),
                                       ("matplotlib", plot_ok)) if not ok]
            self.pkg_status.configure(text="Missing: " + ", ".join(missing))

    def install_requirements(self):
        def work():
            self.say("Installing requirements (this needs internet)...")
            cmd = [sys.executable, "-m", "pip", "install", "-r", str(APP_DIR / "requirements.txt")]
            process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                       text=True, creationflags=NO_WINDOW)
            for line in process.stdout:
                self.say(line.rstrip())
            process.wait()
            self.say("Install finished." if process.returncode == 0 else
                     "Install failed. Read the lines above; check your internet connection.")
            self.messages.put(("packages", ""))
        self.background(work)

    # step 2
    def find_mysql(self):
        def work():
            host = self.host.get().strip() or "127.0.0.1"
            found = find_mysql_ports(host)
            if found:
                if int(self.port.get() or 0) not in found:
                    self.port.set(str(found[0]))
                self.messages.put(("mysql", f"Something is listening on port(s) {found}. "
                                            "Now enter your password and press 'Test connection'."))
                self.say(f"Found a server on port(s) {found}.")
            else:
                self.messages.put(("mysql", "No MySQL server found. Press 'Start MySQL', "
                                            "or 'Help: install MySQL'."))
                self.say("No server found on ports " + ", ".join(map(str, COMMON_MYSQL_PORTS)) + ".")
        self.background(work)

    def start_mysql(self):
        host, port, _ = self.settings()

        def work():
            self.messages.put(("mysql", "Trying to start MySQL..."))
            ok = try_start_mysql(host, port, self.say)
            self.messages.put(("mysql", "MySQL is answering. Press 'Test connection'." if ok else
                               "Could not start MySQL. Read the log below or press 'Help'."))
        self.background(work)

    def check_connection(self):
        host, port, user = self.settings()
        password = self.password.get()

        def work():
            kind, message = test_mysql(host, port, user, password)
            self.messages.put(("mysql", ("OK: " if kind == "ok" else "Problem: ") + message))
            self.say(message)
            if kind == "ok":
                self.save_settings()
        self.background(work)

    def show_help(self):
        self.messagebox.showinfo("Install MySQL", HELP_TEXT)

    # step 3
    def environment(self):
        host, port, user = self.settings()
        env = dict(os.environ, PYTHONUNBUFFERED="1", SHFT_MYSQL_HOST=host, SHFT_MYSQL_PORT=port,
                   SHFT_MYSQL_USER=user, SHFT_MYSQL_PASSWORD=self.password.get(),
                   SHFT_PORT=self.web_port.get().strip() or "5000")
        return env

    def run_script(self, args, env, done=None, is_app=False):
        """Run a project script and stream its output into the log."""
        cmd = [sys.executable, "-u"] + args
        process = subprocess.Popen(cmd, cwd=APP_DIR, env=env, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                   creationflags=NO_WINDOW)
        if is_app:
            self.proc = process
        for line in process.stdout:
            self.say(line.rstrip())
        process.wait()
        if done:
            done(process.returncode)

    def start_app(self):
        if self.proc and self.proc.poll() is None:
            return
        web_port = self.web_port.get().strip() or "5000"
        if port_open("127.0.0.1", web_port):
            self.messagebox.showwarning("Port busy", f"Port {web_port} is already in use. "
                                        "Change the Web port number and try again.")
            return
        self.save_settings()
        env = self.environment()
        args = ["main.py", "--no-browser"] + (["--restore"] if self.restore.get() else [])

        def finished(code):
            self.messages.put(("buttons", "stopped"))
            self.messages.put(("app", "Stopped." if self.stopping or code == 0 else
                               f"The app stopped by itself (exit code {code}). Read the log for why."))
            self.stopping = False
            self.proc = None

        def work():
            self.messages.put(("buttons", "running"))
            self.messages.put(("app", "Starting..."))
            threading.Thread(target=self.wait_then_open, args=(web_port,), daemon=True).start()
            self.run_script(args, env, finished, is_app=True)
        self.stopping = False
        self.background(work)

    def wait_then_open(self, web_port):
        for _ in range(60):
            if self.proc is None or self.proc.poll() is not None:
                return
            if port_open("127.0.0.1", web_port):
                self.messages.put(("app", f"Running at http://127.0.0.1:{web_port}"))
                webbrowser.open(f"http://127.0.0.1:{web_port}")
                return
            time.sleep(1)

    def stop_app(self):
        if self.proc and self.proc.poll() is None:
            self.stopping = True
            self.proc.terminate()
            self.say("Stopping the app...")

    def open_browser(self):
        webbrowser.open(f"http://127.0.0.1:{self.web_port.get().strip() or '5000'}")

    def seed_demo(self):
        env = self.environment()

        def work():
            self.say("Adding demo data (login: demo_user / Demo1234)...")
            self.run_script(["seed_data.py"], env, lambda code: self.say(
                "Demo data step finished." if code == 0 else f"Demo data failed (exit code {code})."))
        self.background(work)

    def on_close(self):
        self.stop_app()
        self.root.destroy()


def main():
    try:
        import tkinter as tk
        from tkinter import messagebox, ttk
    except ImportError:
        sys.exit("tkinter is missing. On Windows, reinstall Python and tick 'tcl/tk and IDLE'. "
                 "On Ubuntu/Debian run: sudo apt install python3-tk")
    root = tk.Tk()
    Launcher(root, tk, ttk, messagebox)
    root.mainloop()


if __name__ == "__main__":
    main()
