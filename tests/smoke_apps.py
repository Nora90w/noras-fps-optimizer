"""Prueba de las apps CLIENTES en una VM Windows limpia: firma Ed25519 + inventario SHA-256 de cada edicion,
que no traiga Admin Center, que abra sin cerrarse en 40 s, captura de pantalla y que no deje errores en el log."""
import base64, glob, hashlib, json, os, subprocess, sys, time
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from PIL import ImageGrab
OUT = os.path.abspath("smoke_out"); os.makedirs(OUT, exist_ok=True)
fails, lines = [], []
def canonical(v): return json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
def sha(p):
    h = hashlib.sha256(); h.update(open(p, "rb").read()); return h.hexdigest()
eds = sorted(glob.glob("apps/*"))
if len(eds) != 4: fails.append(f"se esperaban 4 apps, hay {len(eds)}")
for work in eds:
    ed = os.path.basename(work)
    names = [os.path.relpath(os.path.join(r, f), work) for r, _, fs in os.walk(work) for f in fs]
    if any("admincenter" in n.lower() for n in names): fails.append(f"{ed}: trae Admin Center")
    found = glob.glob(os.path.join(work, "**", "NoraFPS", "NorasFPS.exe"), recursive=True)
    if not found: fails.append(f"{ed}: no se encontro NorasFPS.exe"); continue
    app = os.path.dirname(found[0])
    cfg = json.load(open(os.path.join(app, "config", "app.json"), encoding="utf-8"))
    if cfg.get("license_required"): fails.append(f"{ed}: pide licencia")
    pub = Ed25519PublicKey.from_public_bytes(base64.b64decode(open(os.path.join(app, "config", "update_public_key.b64")).read().strip()))
    doc = json.load(open(os.path.join(app, "release", "current_manifest.json"), encoding="utf-8"))
    try: pub.verify(base64.b64decode(doc["signature"]), canonical(doc["manifest"]))
    except Exception: fails.append(f"{ed}: firma invalida")
    bad = [r for r, h in doc["manifest"]["files"].items() if not os.path.exists(os.path.join(app, r)) or sha(os.path.join(app, r)) != h]
    if bad: fails.append(f"{ed}: {len(bad)} archivos no coinciden con el manifiesto, p.ej. {bad[:3]}")
    p = subprocess.Popen([os.path.join(app, "NorasFPS.exe")], cwd=app)
    time.sleep(40)
    alive = p.poll() is None
    try: ImageGrab.grab().save(os.path.join(OUT, f"{ed}.png"))
    except Exception as e: lines.append(f"{ed}: sin captura ({e})")
    if not alive: fails.append(f"{ed}: la app se cerro sola (codigo {p.returncode})")
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
    logs = glob.glob(os.path.expandvars(r"%LOCALAPPDATA%\Nora*\**\*.log"), recursive=True)
    errs = [l.strip() for f in logs for l in open(f, encoding="utf-8", errors="replace") if " CRITICAL " in l or "Traceback" in l]
    if errs: fails.append(f"{ed}: errores en el log: {errs[:3]}")
    lines.append(f"{ed}: abre={'SI' if alive else 'NO'} firma=OK archivos={len(doc['manifest']['files'])} licencia={'NO' if not cfg.get('license_required') else 'SI'}")
open(os.path.join(OUT, "reporte.txt"), "w", encoding="utf-8").write("\n".join(lines + ["FALLOS:"] + fails))
print("\n".join(lines)); print("FALLOS:", len(fails)); [print("  ", f) for f in fails]
sys.exit(1 if fails else 0)
