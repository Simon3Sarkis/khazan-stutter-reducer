"""Automated test run for The First Berserker: Khazan with Glidepath.

Launches the game, replays the recorded menu navigation, waits for the save
to load, replays the recorded controller route (glidepath_input_1/_2.rec,
recorded once with [Input] Mode = record + F10: recording 1 is the menu, from
the title screen to "Continue"; recording 2 the route), takes screenshots,
quits the game, puts the save back as it was and collects the logs into
runs/<time>/.

  python tools/coldrun.py                 warm run (caches kept)
  python tools/coldrun.py --cold          empty the NVIDIA shader cache and Glidepath's recording first
  python tools/coldrun.py --observe 90    menu only, then watch for 90 s without the route (calibration)

Phases are told apart from glidepath_status.txt, which the DLL rewrites every
second in replay mode: frames, worst frame, GPU resource creates.
"""
import argparse, ctypes, os, re, shutil, subprocess, sys, time
from ctypes import wintypes

GAME_ROOT = r"H:\Games\The First Berserker Khazan\The First Berserker Khazan"
BIN = os.path.join(GAME_ROOT, r"BBQ\Binaries\Win64")
EXE = "BBQ-Win64-Shipping.exe"
LAUNCH = os.path.join(BIN, EXE)
DXCACHE = os.path.expandvars(r"%LOCALAPPDATA%\NVIDIA\DXCache")
SAVES = os.path.expandvars(r"%LOCALAPPDATA%\BBQ\Saved\SaveGames")
RUNS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "runs")

STATUS = os.path.join(BIN, "glidepath_status.txt")
CTL = os.path.join(BIN, "glidepath_input.ctl")
INI = os.path.join(BIN, "glidepath.ini")
LOG = os.path.join(BIN, "glidepath.log")


def running():
    out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {EXE}"], capture_output=True, text=True).stdout
    return EXE.lower() in out.lower()


def quit_game(force_after=20):
    if not running(): return
    subprocess.run(["taskkill", "/IM", EXE], capture_output=True)          # asks the window to close
    t = time.time()
    while running() and time.time() - t < force_after: time.sleep(1)
    if running(): subprocess.run(["taskkill", "/F", "/IM", EXE], capture_output=True)
    while running(): time.sleep(0.5)


def set_input_mode(mode):
    s = open(INI, "rb").read().decode("ascii")
    s = re.sub(r"(?ms)\r?\n\[Input\].*?(?=\r?\n\[|\Z)", "", s)
    s = s.rstrip("\r\n") + "\r\n\r\n[Input]\r\n; test automation (tools/coldrun.py): off | record | replay\r\nMode = %s\r\nRecordKey = F10\r\n" % mode
    open(INI, "wb").write(s.encode("ascii"))


def make_cold(run_dir):
    for name in ("glidepath_pipelines.bin",):
        p = os.path.join(BIN, name)
        if os.path.exists(p): shutil.move(p, os.path.join(run_dir, "previous_" + name))
    removed = kept = 0
    for root, dirs, files in os.walk(DXCACHE, topdown=False):
        for f in files:
            try: os.remove(os.path.join(root, f)); removed += 1
            except OSError: kept += 1
    print(f"cold: Glidepath recording moved aside; driver cache: {removed} files removed, {kept} locked")


def status():
    try:
        line = open(STATUS).read()
    except OSError:
        return None
    d = dict(kv.split("=", 1) for kv in line.split())
    return {"sec": int(d["sec"]), "frames": int(d["frames"]), "worst": float(d["worst_ms"]),
            "creates": int(d["creates"]), "replay": d["replay"]}


_seq = 0
def command(text):
    global _seq
    _seq += 1
    tmp = CTL + ".tmp"
    open(tmp, "w").write(f"{_seq} {text}\n")
    os.replace(tmp, CTL)


def game_window():
    """The game's main window (largest visible top-level window of the game's process)."""
    out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {EXE}", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout
    m = re.search(r'"[^"]+","(\d+)"', out)
    if not m: return None
    pid = int(m.group(1)); user32 = ctypes.windll.user32; best = [None, 0]
    def cb(h, _):
        p = wintypes.DWORD(); user32.GetWindowThreadProcessId(h, ctypes.byref(p))
        if p.value == pid and user32.IsWindowVisible(h):
            r = wintypes.RECT(); user32.GetWindowRect(h, ctypes.byref(r))
            area = (r.right - r.left) * (r.bottom - r.top)
            if area > best[1]: best[0], best[1] = h, area
        return True
    user32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)(cb), 0)
    return best[0]


def focus_game():
    """Unreal ignores the controller while its window isn't in front."""
    h = game_window()
    if not h: return False
    user32 = ctypes.windll.user32
    if user32.GetForegroundWindow() == h: return True
    user32.keybd_event(0x12, 0, 0, 0); user32.keybd_event(0x12, 0, 2, 0)   # a tap of Alt lets this process take the foreground
    user32.ShowWindow(h, 9); user32.SetForegroundWindow(h)
    time.sleep(0.3)
    return user32.GetForegroundWindow() == h


def screenshot(path):
    ps = ("Add-Type -AssemblyName System.Windows.Forms,System.Drawing; "
          "Add-Type -Name N -Namespace W -MemberDefinition '[DllImport(\"user32.dll\")] public static extern bool SetProcessDPIAware();'; "
          "[W.N]::SetProcessDPIAware() | Out-Null; "
          "$b=[System.Windows.Forms.Screen]::PrimaryScreen.Bounds; "
          "$bmp=New-Object System.Drawing.Bitmap $b.Width,$b.Height; "
          "$g=[System.Drawing.Graphics]::FromImage($bmp); $g.CopyFromScreen($b.Location,[System.Drawing.Point]::Empty,$b.Size); "
          "$small=New-Object System.Drawing.Bitmap $bmp,([int]($b.Width/2)),([int]($b.Height/2)); "
          f"$small.Save('{path}',[System.Drawing.Imaging.ImageFormat]::Jpeg); "
          # the player's health bar (bottom centre, red) is only on screen in the game itself
          "$y=[int]($small.Height*0.8815); $n=0; for($x=[int]($small.Width*0.44); $x -lt [int]($small.Width*0.56); $x++)"
          "{ $c=$small.GetPixel($x,$y); if($c.R -gt 140 -and $c.G -lt 70 -and $c.B -lt 70){$n++} }; Write-Output \"hud=$n\"")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True).stdout
    m = re.search(r"hud=(\d+)", out)
    return int(m.group(1)) if m else 0


def next_second(last, timeout=15):
    """The next new line of the status file (one a second), or None if the game stops writing."""
    t = time.time()
    while time.time() - t < timeout:
        s = status()
        if s and s["sec"] != last: return s
        if not running(): return None
        time.sleep(0.1)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cold", action="store_true")
    ap.add_argument("--observe", type=int, default=0, help="seconds to watch after the menu, without replaying")
    ap.add_argument("--shots", type=float, default=5.0, help="seconds between screenshots")
    ap.add_argument("--title", type=float, default=30.0, help="seconds of LS taps before the menu recording (logos + 'Press any key')")
    ap.add_argument("--calm", type=float, default=8.0, help="GPU resource creates per frame under which loading counts as over")
    a = ap.parse_args()

    run_dir = os.path.join(RUNS, time.strftime("%Y%m%d-%H%M%S") + ("-cold" if a.cold else "-warm") + ("-observe" if a.observe else ""))
    os.makedirs(run_dir, exist_ok=True)
    trace = open(os.path.join(run_dir, "trace.txt"), "w")
    def note(msg):
        line = f"{time.strftime('%H:%M:%S')} {msg}"
        print(line); trace.write(line + "\n"); trace.flush()

    quit_game()
    for n in (1, 2):
        if not os.path.exists(os.path.join(BIN, f"glidepath_input_{n}.rec")):
            sys.exit(f"no glidepath_input_{n}.rec yet: record the menu (1) and the route (2) first ([Input] Mode = record, F10 starts and stops each)")
    # the save is copied first and put back afterwards: every run starts from the same place, and nothing a replay does is kept
    shutil.copytree(SAVES, os.path.join(run_dir, "SaveGames"))
    if a.cold: make_cold(run_dir)
    set_input_mode("replay")
    for p in (STATUS, CTL):
        if os.path.exists(p): os.remove(p)

    note("launching")
    subprocess.Popen([LAUNCH], cwd=BIN)
    t0 = time.time()
    while status() is None:
        if time.time() - t0 > 240: note("no status file after 240 s - giving up"); quit_game(); sys.exit(1)
        time.sleep(0.5)

    # startup -> title ("Press any key": taps of the left stick button, which does nothing in the menu)
    # -> menu (recording 1 gets to "Continue") -> loading -> route (recording 2)
    last = -1; flowing = 0; phase = "startup"; calm = 0; waited = 0; shots = 0; last_shot = 0
    title_until = 0; last_tap = 0; playing_seen = False; load_seen = False
    deadline = time.time() + 900
    while time.time() < deadline:
        s = next_second(last)
        if s is None: note("the game stopped writing its status (closed or crashed)"); break
        last = s["sec"]
        per = s["creates"] / max(s["frames"], 1)
        note(f"[{phase}] sec {s['sec']}: {s['frames']} frames, worst {s['worst']:.0f} ms, {s['creates']} creates ({per:.1f}/frame), replay {s['replay']}")
        now = time.time()
        if phase != "startup" and not focus_game(): note("the game's window is not in front - input may be ignored")
        hud = 0
        if phase == "loading" or (now - last_shot >= a.shots and phase != "startup"):
            shots += 1; hud = screenshot(os.path.join(run_dir, f"shot{shots:03d}-{phase}.jpg")); last_shot = now
        if s["replay"] == "playing": playing_seen = True
        if phase == "startup":
            flowing = flowing + 1 if (s["frames"] >= 20 and s["worst"] < 200) else 0
            if flowing >= 4:
                focus_game()
                phase = "title"; title_until = now + a.title; note(f"frames are flowing - tapping LS for {a.title:.0f} s to get past the logos and 'Press any key'")
        elif phase == "title":
            if now >= title_until + 4:
                phase = "menu"; playing_seen = False; command("play 1"); note("main menu - replaying recording 1")
            elif now < title_until and now - last_tap >= 1.5: command("tap LS"); last_tap = now
        elif phase == "menu":
            if playing_seen and s["replay"] == "done": phase = "loading"; calm = waited = 0; note("menu done - waiting for the save to load")
        elif phase == "loading":
            waited += 1
            # in the game = the health bar is on screen, two looks in a row
            calm = calm + 1 if hud >= 15 else 0
            if hud: note(f"health bar pixels: {hud}")
            if calm >= 2 or waited >= 240:
                if calm < 2: note("no health bar seen in 240 s - going on anyway")
                time.sleep(1.5)
                if a.observe: phase = "observe"; end = now + a.observe; note(f"in the game - watching for {a.observe} s")
                else: phase = "route"; playing_seen = False; command("play 2"); note("in the game - replaying recording 2 (the route)")
        elif phase == "observe":
            if now >= end: break
        elif phase == "route":
            if playing_seen and s["replay"] == "done": note("route finished"); time.sleep(2); break
    else:
        note("timed out")

    shots += 1; screenshot(os.path.join(run_dir, f"shot{shots:03d}-end.jpg"))
    note("closing the game")
    quit_game()
    time.sleep(1)
    for name in ("glidepath.log", "glidepath_marks.txt"):
        p = os.path.join(BIN, name)
        if os.path.exists(p): shutil.copy2(p, run_dir)
    for f in os.listdir(BIN):
        if f.startswith("glidepath_crash_"): shutil.move(os.path.join(BIN, f), run_dir)
    for f in os.listdir(os.path.join(run_dir, "SaveGames")):
        shutil.copy2(os.path.join(run_dir, "SaveGames", f), os.path.join(SAVES, f))
    note("save restored to how it was before the run")
    set_input_mode("off")
    note(f"done: {run_dir}")
    print(run_dir)


if __name__ == "__main__":
    main()
