"""SCM entry point and authenticated, JSON-only desktop IPC."""
import json
import os
import subprocess
import sys
import threading
import time
from multiprocessing.connection import Listener
from pathlib import Path

import win32service
import win32serviceutil

sys.path.insert(0, str(Path(__file__).resolve().parent))
from runtime import Agent
from filter_runtime import FilterRuntime
from device_identity import load_identity

ROOT = Path(os.environ["ProgramData"]) / "OpenGuardKids"
ADDRESS = ("127.0.0.1", 49723)


def reopen_tray():
    """Chạy lại tác vụ do register_tray.ps1 tạo: khay mở trong phiên của trẻ, bằng quyền của trẻ.

    Trẻ đã đăng xuất thì Windows từ chối, và service tự dừng như bình thường.
    """
    subprocess.Popen(
        [str(Path(os.environ["SystemRoot"]) / "System32" / "schtasks.exe"), "/run", "/tn", "OpenGuardKidsVisibleTray"],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )


class KidsService(win32serviceutil.ServiceFramework):
    _svc_name_ = "OpenGuardKids"
    _svc_display_name_ = "OpenGuard Kids"

    def SvcStop(self):
        self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
        self.halt.set()

    def SvcDoRun(self):
        self.halt = threading.Event()
        private = ROOT / "private"
        config = load_identity(private/"device.dpapi") if (private/"device.dpapi").exists() else json.loads((private/"device.json").read_text())
        agent = Agent(ROOT / "private", config)

        def serve():
            from multiprocessing import AuthenticationError
            with Listener(ADDRESS, authkey=bytes.fromhex(config["ipc_key"])) as listener:
                while not self.halt.is_set():
                    try:
                        with listener.accept() as peer:
                            if peer.poll(2):
                                msg = json.loads(peer.recv_bytes(4096))
                                peer.send_bytes(json.dumps(agent.desktop(msg)).encode())
                    except (ValueError, KeyError, TypeError, OSError, EOFError, AuthenticationError):
                        continue

        workers = [threading.Thread(target=f, daemon=True) for f in (serve,agent.network_loop,agent.command_loop)]
        for worker in workers:
            worker.start()
        started = time.monotonic()
        filters = FilterRuntime(agent,int(config.get('dns_port',15353)),config.get('lab_username'),
                                dry_run=not bool(config.get('enable_app_enforcement',False)))
        try:
            while not self.halt.wait(.5):
                if not workers[0].is_alive() or agent.tray_lost(started):
                    break
                if agent.tray_needs_reopen():
                    reopen_tray()
                if config.get('enable_filters',False):
                    filters.update()
        finally:
            agent.stop.set()
            filters.close()


if __name__ == "__main__":
    win32serviceutil.HandleCommandLine(KidsService)
