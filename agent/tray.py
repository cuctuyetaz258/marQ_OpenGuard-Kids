"""Run in the child's interactive Windows session."""
import ctypes
from ctypes import wintypes
import json
import os
import queue
import threading
import uuid
import tkinter as tk
from multiprocessing.connection import Client
from pathlib import Path

import win32api
import win32con
import win32gui
import win32process
import psutil

ROOT = Path(os.environ["ProgramData"]) / "OpenGuardKids"


class InputInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


def session_sample():
    info = InputInfo()
    info.cbSize = ctypes.sizeof(info)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
        raise ctypes.WinError()
    idle = ((win32api.GetTickCount() - info.dwTime) & 0xffffffff) / 1000
    user = ctypes.windll.user32
    user.OpenInputDesktop.restype = wintypes.HANDLE
    desk = user.OpenInputDesktop(0, False, 0x0100)
    try:
        locked = not desk or not user.SwitchDesktop(wintypes.HANDLE(desk))
    finally:
        if desk:
            user.CloseDesktop(wintypes.HANDLE(desk))
    app=""
    if not locked:
        try:
            hwnd=win32gui.GetForegroundWindow()
            _,pid=win32process.GetWindowThreadProcessId(hwnd)
            app=psutil.Process(pid).name()
        except (OSError,psutil.Error):
            pass
    return idle, locked, app


def main():
    secret = bytes.fromhex((ROOT / "desktop.key").read_text().strip())
    window = tk.Tk()
    window.title("OpenGuard Kids")
    status = tk.StringVar(value="Đang kết nối dịch vụ…")
    message = tk.StringVar(value="Ứng dụng ghi nhận tên ứng dụng, tên miền và thời gian sử dụng.")
    report = tk.StringVar()
    for var in (status, message, report):
        if var is report:
            continue
        tk.Label(window, textvariable=var, wraplength=550, justify="left").pack(anchor="w", padx=14,pady=6)
    report_box=tk.Text(window,height=12,width=72,wrap="word",state="disabled")
    report_box.pack(fill="both",expand=True,padx=14,pady=6)
    def update_report(*_):
        report_box.config(state="normal")
        report_box.delete("1.0","end")
        report_box.insert("1.0",report.get())
        report_box.config(state="disabled")
    report.trace_add("write",update_report)
    pending = queue.Queue()
    def request(kind):
        pending.put((kind,str(uuid.uuid4())))
        message.set("Yêu cầu đang chờ gửi.")
    for label,kind in [("Xin thêm giờ","extra_time"),("Em nghĩ trang này bị chặn nhầm","wrong_block")]:
        tk.Button(window,text=label,command=lambda k=kind:request(k)).pack(fill="x",padx=14,pady=2)
    tk.Button(window,text="Thu nhỏ xuống khay",command=window.withdraw).pack(pady=5)
    window.protocol("WM_DELETE_WINDOW",window.withdraw)
    alive = threading.Event()
    alive.set()
    callback = win32con.WM_USER + 20
    restart = win32gui.RegisterWindowMessage("TaskbarCreated")
    def on_message(hwnd, msg, wparam, lparam):
        if msg == callback and lparam in (win32con.WM_LBUTTONUP,win32con.WM_RBUTTONUP):
            window.deiconify()
        if msg == restart:
            try:
                install_icon(hwnd)
            except Exception:
                alive.clear()
                window.destroy()
        return 0
    def install_icon(hwnd):
        data=(hwnd,1,win32gui.NIF_ICON | win32gui.NIF_MESSAGE | win32gui.NIF_TIP,callback,
              win32gui.LoadIcon(0,win32con.IDI_INFORMATION),"OpenGuard Kids")
        win32gui.Shell_NotifyIcon(win32gui.NIM_ADD,data)
    cls = win32gui.WNDCLASS()
    cls.lpszClassName="OpenGuardKidsTray"
    cls.hInstance=win32api.GetModuleHandle(None)
    cls.lpfnWndProc={callback:on_message,restart:on_message}
    atom=win32gui.RegisterClass(cls)
    hwnd=win32gui.CreateWindow(atom,"OpenGuard Kids",0,0,0,0,0,0,0,cls.hInstance,None)
    install_icon(hwnd)
    updates=queue.Queue()
    def poll():
        applied=False
        while alive.is_set():
            try:
                idle,locked,app=session_sample()
                with Client(("127.0.0.1",49723),authkey=secret) as peer:
                    kind, request_id = (None, None) if pending.empty() else pending.queue[0]
                    peer.send_bytes(json.dumps(dict(idle=idle,locked=locked,app=app,request=kind,request_id=request_id,lock_applied=applied)).encode())
                    if not peer.poll(3):
                        raise TimeoutError()
                    reply=json.loads(peer.recv_bytes(1048576))
                if kind:
                    pending.get()
                applied=False
                if reply["lock"] and alive.is_set():
                    applied=bool(ctypes.windll.user32.LockWorkStation())
                updates.put(reply)
            except (OSError,EOFError,ValueError):
                updates.put(None)
            threading.Event().wait(1)
    def draw():
        while not updates.empty():
            data=updates.get()
            if data is None:
                status.set("Đang chờ dịch vụ Windows.")
                continue
            seconds=data["remaining"]
            status.set("Đang chờ quy định." if seconds is None else f"Em còn {seconds//60} phút {seconds%60} giây.")
            if data["grace"] and not data["reason"]:
                status.set(f"Em còn {data['grace']} giây để lưu bài.")
            if data["reason"] or data["warnings"]:
                message.set((data["reason"] or ("Em có 60 giây lưu bài." if 0 in data["warnings"] else "Sắp hết thời gian."))+
                            " Người đặt luật: "+data["author"])
                window.deiconify()
            view=data["report"]
            lines=[view.get("summary","")]
            for title,key in (("Hôm nay","daily"),("7 ngày","weekly")):
                r=view.get(key,{})
                lines.append(title)
                lines.extend(f"  {x['subject']}: {x['seconds']:.0f} giây" for x in r.get("apps",[]))
                lines.extend(f"  {x['subject']}: {x['count']} lượt" for x in r.get("domains",[]))
            p=view.get("policy",{})
            if p:
                lines.append(f"Policy v{p['version']}: {p['weekday_minutes']} / {p['weekend_minutes']} min")
                lines.append(f"{p['author']}: {p['reason']}")
                lines.append("Blocked domains: "+", ".join(p.get("blocked_domains",[])))
            lines.extend(view.get("responses",[]))
            lines.extend(view.get("history",[]))
            for a in view.get("audit",[])[:5]:
                if a["action"]=="policy":
                    try:
                        old,new=json.loads(a["old"]),json.loads(a["new"])
                        lines.append(f"v{old['version']} -> v{new['version']}: {new['reason']}")
                    except (TypeError,KeyError,ValueError): pass
            report.set("\n".join(lines))
        window.after(250,draw)
    threading.Thread(target=poll,daemon=True).start()
    window.after(250,draw)
    try:
        window.mainloop()
    finally:
        alive.clear()
        win32gui.Shell_NotifyIcon(win32gui.NIM_DELETE,(hwnd,1))


if __name__=="__main__":
    main()
