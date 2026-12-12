"""Prueba REAL del plan GAMING en una VM Windows limpia (desechable), usando la app tal como la baja un cliente.
Por cada edicion: abre la app, pulsa GAMING, Aplicar seleccion, acepta, espera el resultado; revisa que Bluetooth,
WiFi, red, audio, Office, Store, OneDrive, drivers y servicios criticos sigan igual y que haya internet;
luego Recuperacion -> Restaurar TODOS los cambios y comprueba que los servicios vuelven exactamente como antes."""
import glob, json, os, re, sqlite3, subprocess, sys, time
from pywinauto import Desktop
from pywinauto.application import Application
from PIL import ImageGrab

OUT = os.path.abspath("gaming_out"); os.makedirs(OUT, exist_ok=True)
STATE = os.path.join(os.environ["LOCALAPPDATA"], "NorasFPSOptimizer")
PROTECT = ["bthserv", "BthAvctpSvc", "BTAGService", "WlanSvc", "WwanSvc", "NlaSvc", "netprofm", "Netman", "nsi",
           "Wcmsvc", "dot3svc", "Dhcp", "Dnscache", "LanmanWorkstation", "Audiosrv", "AudioEndpointBuilder",
           "ClickToRunSvc", "InstallService", "ClipSVC", "AppXSvc", "LicenseManager", "wlidsvc", "TokenBroker",
           "sppsvc", "wuauserv", "UsoSvc", "WinDefend", "mpssvc", "BFE", "CryptSvc", "Winmgmt",
           "EventLog", "Schedule", "RpcSs", "PlugPlay", "DeviceInstall", "DsmSvc", "Spooler", "Themes"]
fails, lines = [], []

def ps(cmd): return subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True).stdout
def services():
    return {s["Name"]: (str(s["StartType"]), str(s["Status"])) for s in json.loads(ps(
        "Get-Service | Select Name,@{n='StartType';e={[string]$_.StartType}},@{n='Status';e={[string]$_.Status}} | ConvertTo-Json -Compress"))}
def internet(): return "True" in ps("(Test-NetConnection github.com -Port 443 -WarningAction SilentlyContinue).TcpTestSucceeded")
def shot(name):
    try: ImageGrab.grab().save(os.path.join(OUT, name + ".png"))
    except Exception: pass
def dump(win, name):
    try:
        with open(os.path.join(OUT, name + "_controles.txt"), "w", encoding="utf-8") as f:
            for c in win.descendants():
                f.write(f"{c.element_info.control_type} | {c.window_text()!r}\n")
    except Exception as e: print("dump", e)
def texts(win):
    try: return " ".join(c.window_text() for c in win.descendants() if c.window_text())
    except Exception: return ""
CUR_PID = [None]
def click(win, pattern, ctype="Button", timeout=30, wide=False, invoke=False):
    end = time.time() + timeout
    while time.time() < end:
        roots = [win] + ([w for w in dialogs(CUR_PID[0]) if w.handle != win.handle] if wide and CUR_PID[0] else [])
        for r in roots:
            try:
                for c in (r.descendants(control_type=ctype) if ctype else r.descendants()):
                    if re.search(pattern, c.window_text() or "", re.I) and (invoke or c.is_visible()):
                        if invoke:   # botones dentro de un area con scroll: primero hacerlos visibles
                            try: c.iface_scroll_item.ScrollIntoView()
                            except Exception: pass
                            time.sleep(1)
                            if not c.is_visible():
                                win.set_focus(); win.type_keys("^{END}")   # bajar la pagina
                                time.sleep(1)
                        c.click_input(); return True
            except Exception: pass
        time.sleep(1)
    return False
def show(pid, name):
    """Imprime en el log los controles visibles (para depurar sin artefactos)."""
    for w in dialogs(pid):
        try:
            print(f"--- ventana {w.window_text()!r} {w.rectangle()}")
            for c in w.descendants()[:120]:
                if c.window_text(): print(f"   {c.element_info.control_type} | {c.window_text()[:70]!r}")
        except Exception as e: print("   (error)", e)
def dialogs(pid):
    return [w for w in Desktop(backend="uia").windows(process=pid)]
def answer_dialogs(pid, main_handle, rules, seconds):
    """Responde dialogos emergentes segun reglas (titulo/texto regex -> boton regex) durante N segundos."""
    end, seen = time.time() + seconds, []
    while time.time() < end:
        cands = []
        for w in dialogs(pid):   # los QMessageBox de Qt salen como Window HIJA de la ventana principal en UIA
            if w.handle != main_handle: cands.append(w)
            try: cands += [c for c in w.descendants(control_type="Window")]
            except Exception: pass
        for w in cands:
            t = (w.window_text() or "") + " " + texts(w)
            for rule in rules:
                rx, btn = rule[0], rule[1]
                if re.search(rx, t, re.I | re.S):
                    seen.append(t[:300])
                    if len(rule) > 2 and rule[2] == "invoke":   # boton que solo cierra: UIA Invoke, sin depender del foco
                        try:
                            for c in w.descendants(control_type="Button"):
                                if re.search(btn, c.window_text() or "", re.I): c.invoke(); break
                        except Exception as e: print("invoke", e)
                    else:
                        click(w, btn, timeout=5)
                    time.sleep(2); break
        time.sleep(2)
    return seen

# la pregunta del plan MAXIMO RENDIMIENTO puede salir tarde (despues del escaneo): se responde "No" en cualquier momento
GAMING_Q = (r"Perfil GAMING|M.XIMO RENDIMIENTO", r"^(&?No)$")
def bench():
    """Benchmark de CPU en la VM (sin GPU real): 7-Zip 1 hilo y todos los hilos + 'frames' simulados (FPS y 1% low)."""
    out = {}
    for name, args in (("cpu_1hilo", ["-mmt1"]), ("cpu_todos", [])):
        r = subprocess.run(["7z", "b"] + args, capture_output=True, text=True).stdout
        tot = [l for l in r.splitlines() if l.startswith("Tot:")]
        out[name] = int(tot[-1].split()[-1]) if tot else 0
    ft, end = [], time.perf_counter() + 20
    while time.perf_counter() < end:
        t0 = time.perf_counter(); x = 0
        for i in range(20000): x += i * i % 7
        ft.append(time.perf_counter() - t0)
    ft.sort()
    out["fps"] = round(len(ft) / sum(ft)); out["fps_1low"] = round(1 / ft[int(len(ft) * 0.99)])
    return out
def diff(a, b): return {k: f"{(b[k] - a[k]) * 100 / a[k]:+.1f}%" for k in a if a[k]}
BENCH = []
base_svc, base_net = services(), internet()
B0 = bench(); lines.append(f"VM sin Nora: {B0}")
lines.append(f"VM: internet={base_net} servicios={len(base_svc)}")
for app in sorted(glob.glob("apps/*")):
    ed = os.path.basename(app)
    exe = glob.glob(os.path.join(app, "**", "NoraFPS", "NorasFPS.exe"), recursive=True)[0]
    before = services()
    p = Application(backend="uia").start(f'"{exe}"', work_dir=os.path.dirname(exe))
    pid = p.process
    CUR_PID[0] = pid
    win = None
    for _ in range(90):   # espera la ventana principal (no el splash): la que tiene el menu "Ajustes"
        for w in dialogs(pid):
            try:
                if any((c.window_text() or "") == "Ajustes" for c in w.descendants(control_type="CheckBox")):
                    win = w; break
            except Exception: pass
        if win: break
        time.sleep(2)
    if not win: fails.append(f"{ed}: la ventana principal no aparecio"); show(pid, ed); p.kill(); continue
    time.sleep(3); win.set_focus(); shot(f"{ed}_1_abierta")
    time.sleep(20); BA = bench(); lines.append(f"{ed}: app ABIERTA sin aplicar {BA} vs sin Nora {diff(B0, BA)}")
    answer_dialogs(pid, win.handle, [(r".", r"^(OK|Aceptar|Ahora no)$")], 6)
    if not click(win, r"^Ajustes$", ctype="CheckBox", wide=True): fails.append(f"{ed}: no encontre Ajustes"); show(pid, ed); p.kill(); continue
    time.sleep(3)
    if not click(win, r"^GAMING$", wide=True): fails.append(f"{ed}: no encontre GAMING"); show(pid, ed); p.kill(); continue
    answer_dialogs(pid, win.handle, [GAMING_Q], 20)
    time.sleep(2); sel = re.search(r"(\d+) de (\d+) ajustes", texts(win)); shot(f"{ed}_2_gaming")
    if not click(win, r"^Aplicar selecci", wide=True): fails.append(f"{ed}: no encontre Aplicar"); show(pid, ed); p.kill(); continue
    seen = answer_dialogs(pid, win.handle, [
        GAMING_Q,
        (r"ACEPTAR Y APLICAR", r"ACEPTAR Y APLICAR"),
        (r"Punto de restauraci.n no disponible|Continuar y aplicar", r"^(&?Yes|&?S.)$"),
        (r"Completar GAMING con punto NUEVO", r"^(&?No)$"),
        (r"Optimizaci.n lista", r"Ahora no"),
    ], 25)
    status, t0 = "", time.time()
    while time.time() - t0 < 420:
        allt = " ".join(texts(w) for w in dialogs(pid))
        m = re.search(r"(Completado:.*?evaluadas\.|Transacci.n fallida.*?\.|ALERTA: rollback PARCIAL.*?\.|Lote rechazado.*?\.)", allt, re.S)
        if m: status = m.group(1); break
        answer_dialogs(pid, win.handle, [GAMING_Q, (r"Punto de restauraci.n no disponible", r"^(&?Yes|&?S.)$"), (r"Optimizaci.n lista", r"Ahora no")], 3)
    shot(f"{ed}_3_resultado")
    lines.append(f"{ed}: GAMING seleccionados={sel.group(1) if sel else '?'} -> {status or 'SIN RESULTADO'}")
    if not status.startswith("Completado"): fails.append(f"{ed}: GAMING no termino bien: {status or 'sin resultado'}"); show(pid, ed)
    # la ventana de progreso "Aplicando optimizacion segura" queda abierta (modal) hasta pulsar Cerrar
    answer_dialogs(pid, win.handle, [(r"Aplicando optimizaci", r"^Cerrar$", "invoke"), (r".", r"^(OK|Aceptar|Ahora no)$")], 10)
    B1 = bench(); lines.append(f"{ed}: con GAMING {B1} vs sin Nora {diff(B0, B1)} | solo efecto de los ajustes: {diff(BA, B1)}")
    mid = services()
    touched = [s for s in PROTECT if s in before and before[s][0] != mid.get(s, ("?",))[0]]
    if touched: fails.append(f"{ed}: GAMING toco servicios protegidos: {touched}")
    if base_net and not internet(): fails.append(f"{ed}: sin internet despues de GAMING")
    changed = [s for s in before if before[s][0] != mid.get(s, ("?",))[0]]
    lines.append(f"{ed}: servicios cambiados por GAMING: {changed}")
    try:
        con = sqlite3.connect(os.path.join(STATE, "data", "state.db"))
        errs = con.execute("SELECT action_id,status FROM tx_actions WHERE status LIKE '%ERROR%' OR status LIKE '%FAIL%'").fetchall()
        if errs: fails.append(f"{ed}: acciones con error: {errs[:8]}")
        con.close()
    except Exception as e: lines.append(f"{ed}: state.db no leido ({e})")
    # deshacer todo
    win.set_focus()
    if not click(win, r"^Recuperaci", ctype="CheckBox", wide=True): fails.append(f"{ed}: no encontre Recuperacion"); p.kill(); continue
    time.sleep(3)
    if not click(win, r"Restaurar TODOS los cambios", wide=True, invoke=True): fails.append(f"{ed}: no encontre Restaurar TODOS"); show(pid, ed); p.kill(); continue
    res, t0 = "", time.time()
    while time.time() - t0 < 600:
        cands = []
        for w in dialogs(pid):
            if w.handle != win.handle: cands.append(w)
            try: cands += [c for c in w.descendants(control_type="Window")]
            except Exception: pass
        for w in cands:
            t = (w.window_text() or "") + " " + texts(w)
            if re.search(r"Restaurar todos los cambios", w.window_text() or "", re.I) and "Continuar" in t:
                click(w, r"^(&?Yes|&?S.)$", timeout=5)
            m = re.search(r"Restauraci.n (completa|parcial).*?(Transacciones restauradas: \d+)", t, re.S)
            if m: res = m.group(0)[:200]; click(w, r"^(OK|Aceptar|&?OK)$", timeout=5); break
        if res: break
        time.sleep(2)
    shot(f"{ed}_4_restaurado")
    lines.append(f"{ed}: deshacer -> {res or 'SIN RESULTADO'}")
    if "completa" not in res: fails.append(f"{ed}: deshacer no fue completo: {res or 'sin resultado'}")
    after = services()
    back = [s for s in before if before[s][0] != after.get(s, ("?",))[0]]
    if back: fails.append(f"{ed}: servicios no volvieron como antes: {back}")
    p.kill(); time.sleep(3)
final = services()
diff = [s for s in base_svc if base_svc[s][0] != final.get(s, ("?",))[0] and s not in ("BITS",)]   # BITS: lo cambia Windows solo (visto sin abrir Nora)
if diff: fails.append(f"al final, servicios distintos al inicio: {diff}")
if base_net and not internet(): fails.append("al final, sin internet")
open(os.path.join(OUT, "reporte.txt"), "w", encoding="utf-8").write("\n".join(lines + ["FALLOS:"] + fails))
print("\n".join(lines)); print("FALLOS:", len(fails)); [print("  ", f) for f in fails]
sys.exit(1 if fails else 0)
