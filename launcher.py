import os, sys, json, shutil, threading, subprocess, hashlib, uuid, urllib.request, time
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_EXCEPTION
from pathlib import Path
import customtkinter as ctk
import minecraft_launcher_lib as mll

try:
    import kanayi_guide
except Exception:
    kanayi_guide = None

BASE = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent
CFG = json.loads((BASE / "config.json").read_text(encoding="utf-8"))
NAME = CFG["launcher_name"]
ROOT = Path(os.getenv("APPDATA", str(Path.home()))) / ("." + NAME)
GAME = ROOT / "game"
SETTINGS = ROOT / "settings.json"
CONTENT = BASE / "content"
MCV = CFG["minecraft_version"]
MANIFEST_URL = CFG.get("manifest_url", "").strip()
UA = {"User-Agent": NAME + "-Launcher"}

ctk.set_appearance_mode("dark")
RED, RED_H = "#c0392b", "#e74c3c"
LANGS = {"Türkçe": "tr_tr", "English": "en_us"}


def load_settings():
    try:
        return json.loads(SETTINGS.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_settings(d):
    ROOT.mkdir(parents=True, exist_ok=True)
    SETTINGS.write_text(json.dumps(d), encoding="utf-8")


def offline_uuid(name):
    h = bytearray(hashlib.md5(("OfflinePlayer:" + name).encode()).digest())
    h[6] = (h[6] & 0x0F) | 0x30
    h[8] = (h[8] & 0x3F) | 0x80
    return str(uuid.UUID(bytes=bytes(h)))


def _ps(s):
    return "'" + str(s).replace("'", "''") + "'"


def shortcut_cmd(exe, icon):
    folder = str(Path(exe).parent)
    script = ("$d=[Environment]::GetFolderPath('Desktop');"
              "$s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d %s));"
              "$s.TargetPath=%s;$s.WorkingDirectory=%s;$s.IconLocation=%s;$s.Save()"
              % (_ps(NAME + ".lnk"), _ps(exe), _ps(folder), _ps(icon)))
    return ["powershell", "-NoProfile", "-NonInteractive", "-Command", script]


def ensure_shortcut(st):
    if os.name != "nt" or not getattr(sys, "frozen", False):
        return
    exe = str(Path(sys.executable).resolve())
    if st.get("shortcut_target") == exe:
        return
    try:
        ico = BASE / "assets" / "icon.ico"
        icon = str(ico) if ico.exists() else exe + ",0"
        r = subprocess.run(shortcut_cmd(exe, icon), capture_output=True, creationflags=0x08000000, timeout=30)
        if r.returncode == 0:
            st["shortcut_target"] = exe
            save_settings(st)
    except Exception:
        pass


def load_guide_data():
    try:
        return json.loads((BASE / "assets" / "kanayi.json").read_text(encoding="utf-8"))
    except Exception:
        return None


def fetch_guide_data():
    url = CFG.get("info_url", "").strip()
    if not url:
        return None
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=8) as r:
            d = json.loads(r.read().decode("utf-8"))
        if d.get("mobs") and d.get("config"):
            return d
    except Exception:
        pass
    return None


def find_java():
    for exe in ("java.exe", "java"):
        for p in (GAME / "runtime").rglob(exe):
            return str(p)
    return None


MAVEN = "https://maven.neoforged.net/releases/net/neoforged/neoforge"


def install_neoforge(status):
    v = CFG["neoforge_version"]
    if not v:
        api = "https://maven.neoforged.net/api/maven/latest/version/releases/net/neoforged/neoforge?filter=" + MCV + "."
        with urllib.request.urlopen(api, timeout=30) as r:
            v = json.loads(r.read().decode())["version"]
    status("NeoForge %s indiriliyor..." % v)
    jar = ROOT / ("neoforge-%s-installer.jar" % v)
    urllib.request.urlretrieve("%s/%s/neoforge-%s-installer.jar" % (MAVEN, v, v), str(jar))
    prof = GAME / "launcher_profiles.json"
    if not prof.exists():
        prof.write_text('{"profiles":{},"version":3}', encoding="utf-8")
    java = find_java() or "java"
    status("NeoForge kuruluyor (birkaç dakika sürebilir)...")
    flags = 0x08000000 if os.name == "nt" else 0
    r = subprocess.run([java, "-jar", str(jar), "--installClient", str(GAME)],
                       capture_output=True, text=True, creationflags=flags)
    if r.returncode != 0:
        raise RuntimeError("NeoForge installer hatası: " + (r.stdout + r.stderr)[-300:])
    jar.unlink(missing_ok=True)


def find_installed_version():
    vdir = GAME / "versions"
    if vdir.exists():
        for d in sorted(vdir.iterdir(), reverse=True):
            if "neoforge" in d.name.lower() and (d / (d.name + ".json")).exists():
                if not CFG["neoforge_version"] or CFG["neoforge_version"] in d.name:
                    return d.name
    return None


def sync_dir(sub, delete_extra):
    src, dst = CONTENT / sub, GAME / sub
    if not src.exists():
        return
    dst.mkdir(parents=True, exist_ok=True)
    names = set()
    for f in src.rglob("*"):
        if f.is_file():
            rel = f.relative_to(src)
            names.add(rel)
            t = dst / rel
            t.parent.mkdir(parents=True, exist_ok=True)
            if not t.exists() or t.stat().st_size != f.stat().st_size or int(t.stat().st_mtime) < int(f.stat().st_mtime):
                shutil.copy2(f, t)
    if delete_extra:
        for f in list(dst.rglob("*")):
            if f.is_file() and f.relative_to(dst) not in names:
                f.unlink()


def sync_content():
    sync_dir("mods", True)
    sync_dir("resourcepacks", True)
    sync_dir("shaderpacks", False)
    sync_dir("config", False)


def http_json(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def sha256_of(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""):
            h.update(ch)
    return h.hexdigest()


def download(url, dest, on_chunk=None, size=None):
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    have = tmp.stat().st_size if size and tmp.exists() else 0
    if size and have >= size:
        have = 0
    headers = dict(UA)
    if have:
        headers["Range"] = "bytes=%d-" % have
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as r:
        if r.status != 206:
            have = 0
        if have and on_chunk:
            on_chunk(have)
        with open(tmp, "ab" if have else "wb") as out:
            while True:
                ch = r.read(1 << 16)
                if not ch:
                    break
                out.write(ch)
                if on_chunk:
                    on_chunk(len(ch))
    if size and tmp.stat().st_size < size:
        raise RuntimeError("bağlantı yarıda koptu")
    os.replace(tmp, dest)


def sync_manifest(m, status, progress, enabled=()):
    files = m.get("files", [])
    if not files:
        raise RuntimeError("Manifest boş, güncelleme iptal edildi.")
    managed = m.get("managed_dirs", ["mods", "resourcepacks"])
    root = GAME.resolve()
    wanted = {}
    for e in files:
        g = e.get("optional")
        if g and g not in enabled:
            continue
        t = (GAME / e["path"]).resolve()
        if root not in t.parents:
            raise RuntimeError("Manifestte geçersiz yol: " + e["path"])
        wanted[t] = e
    status("Dosyalar kontrol ediliyor...")
    todo = []
    for t, e in wanted.items():
        if t.exists() and t.stat().st_size == e["size"] and sha256_of(t) == e["sha256"]:
            continue
        todo.append((t, e))
    total = sum(e["size"] for _, e in todo) or 1
    done = [0]
    lock = threading.Lock()

    def fetch(t, e):
        for attempt in range(1, 21):
            got = [0]

            def tick(n):
                got[0] += n
                with lock:
                    done[0] += n

            try:
                download(e["url"], t, tick, e["size"])
                if sha256_of(t) != e["sha256"]:
                    t.unlink(missing_ok=True)
                    raise RuntimeError("hash uyuşmuyor")
                return
            except Exception as ex:
                with lock:
                    done[0] -= got[0]
                if attempt == 20:
                    raise RuntimeError("%s indirilemedi: %s" % (t.name, ex))
                time.sleep(2)

    pool = ThreadPoolExecutor(max_workers=6)
    try:
        pending = {pool.submit(fetch, t, e) for t, e in todo}
        last, last_time, speed = 0, time.time(), 0
        while pending:
            finished, pending = wait(pending, timeout=1, return_when=FIRST_EXCEPTION)
            for f in finished:
                f.result()
            now = time.time()
            if now - last_time >= 1:
                speed = max(0, done[0] - last) / (now - last_time)
                last, last_time = done[0], now
            status("İndiriliyor (%d/%d)\n%.1f / %.1f MB  •  %.2f MB/s" % (
                len(todo) - len(pending), len(todo), done[0] / 1e6, total / 1e6, speed / 1e6))
            progress(done[0] / total)
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
    for d in managed:
        base = GAME / d
        if base.exists():
            for f in list(base.rglob("*")):
                if f.is_file() and f.resolve() not in wanted:
                    f.unlink()
    progress(1)


def enabled_optionals(st):
    sel = st.get("optional", {})
    return {o["id"] for o in CFG.get("optional_mods", []) if sel.get(o["id"], o.get("default", False))}


def update_content(st, status, progress):
    if MANIFEST_URL:
        try:
            m = http_json(MANIFEST_URL)
        except Exception:
            m = None
        if m:
            sync_manifest(m, status, progress, enabled_optionals(st))
            st["manifest_synced"] = True
            return
        if st.get("manifest_synced"):
            status("Güncelleme listesine ulaşılamadı, mevcut dosyalarla açılıyor...")
            return
        status("Liste alınamadı, paket içindeki dosyalar kullanılıyor...")
    sync_content()


def ensure_options(st):
    opt = GAME / "options.txt"
    lang = st.get("lang") or CFG.get("language", "tr_tr")
    if not opt.exists():
        packs = ['"vanilla"'] + ['"file/%s"' % p.name for p in sorted((GAME / "resourcepacks").glob("*"))]
        opt.write_text('lang:%s\nresourcePacks:[%s]\n' % (lang, ",".join(packs)), encoding="utf-8")
        return
    lines = opt.read_text(encoding="utf-8", errors="ignore").splitlines()
    out, found = [], False
    for l in lines:
        if l.startswith("lang:"):
            out.append("lang:" + lang)
            found = True
        else:
            out.append(l)
    if not found:
        out.append("lang:" + lang)
    text = "\n".join(out) + "\n"
    if text != "\n".join(lines) + "\n":
        opt.write_text(text, encoding="utf-8")


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title(NAME + " Launcher")
        self.geometry("820x480")
        self.resizable(False, False)
        self.st = load_settings()
        bg = BASE / "assets" / "background.png"
        if bg.exists():
            from PIL import Image
            img = ctk.CTkImage(Image.open(bg), size=(820, 480))
            ctk.CTkLabel(self, image=img, text="").place(x=0, y=0, relwidth=1, relheight=1)
        panel = ctk.CTkFrame(self, width=330, height=480, corner_radius=0, fg_color="#14141a")
        panel.place(x=0, y=0)
        ctk.CTkLabel(panel, text=NAME, font=("Segoe UI", 38, "bold"), text_color=RED_H).place(x=30, y=30)
        ctk.CTkLabel(panel, text="Minecraft %s  •  NeoForge" % MCV, text_color="#999").place(x=32, y=85)
        ctk.CTkLabel(panel, text="Oyuncu adı").place(x=32, y=140)
        self.name = ctk.CTkEntry(panel, width=266, height=36)
        self.name.insert(0, self.st.get("name", ""))
        self.name.place(x=32, y=165)
        self.ram_v = ctk.IntVar(value=self.st.get("ram", CFG["default_ram_gb"]))
        self.ram_l = ctk.CTkLabel(panel, text="")
        self.ram_l.place(x=32, y=215)
        ctk.CTkSlider(panel, from_=2, to=16, number_of_steps=14, variable=self.ram_v, width=266,
                      command=lambda v: self.ram_l.configure(text="RAM: %d GB" % v)).place(x=32, y=245)
        self.ram_l.configure(text="RAM: %d GB" % self.ram_v.get())
        ctk.CTkLabel(panel, text="Dil").place(x=32, y=274)
        cur = self.st.get("lang") or CFG.get("language", "tr_tr")
        cur_name = next((k for k, v in LANGS.items() if v == cur), "Türkçe")
        self.lang_var = ctk.StringVar(value=cur_name)
        ctk.CTkOptionMenu(panel, values=list(LANGS), variable=self.lang_var, width=194, height=30,
                          fg_color="#2a2a33", button_color=RED, button_hover_color=RED_H).place(x=72, y=270)
        self.opt_vars = {}
        sel = self.st.get("optional", {})
        oy = 312
        for o in CFG.get("optional_mods", []):
            v = ctk.IntVar(value=1 if sel.get(o["id"], o.get("default", False)) else 0)
            self.opt_vars[o["id"]] = v
            ctk.CTkCheckBox(panel, text=o["label"], variable=v, onvalue=1, offvalue=0,
                            fg_color=RED, hover_color=RED_H).place(x=32, y=oy)
            oy += 28
        self.bar = ctk.CTkProgressBar(panel, width=266, progress_color=RED)
        self.bar.set(0)
        self.bar.place(x=32, y=345)
        self.status = ctk.CTkLabel(panel, text="", text_color="#aaa", wraplength=270, justify="left")
        self.status.place(x=32, y=360)
        self.btn = ctk.CTkButton(panel, text="", width=266, height=52, font=("Segoe UI", 18, "bold"),
                                 fg_color=RED, hover_color=RED_H, command=self.on_click)
        self.btn.place(x=32, y=405)
        self.guide_data = load_guide_data()
        threading.Thread(target=self.refresh_guide, daemon=True).start()
        ctk.CTkButton(self, text="KANLI AY REHBERİ", width=230, height=46, font=("Segoe UI", 15, "bold"),
                      fg_color="#2a0d0d", hover_color=RED, border_width=2, border_color=RED,
                      command=self.open_guide).place(x=565, y=410)
        self.refresh_btn()
        threading.Thread(target=ensure_shortcut, args=(self.st,), daemon=True).start()

    def refresh_guide(self):
        d = fetch_guide_data()
        if d:
            self.guide_data = d

    def open_guide(self):
        if kanayi_guide is None or not self.guide_data:
            self.status.configure(text="Rehber dosyası bulunamadı (assets/kanayi.json).")
            return
        try:
            kanayi_guide.open_guide(self, self.guide_data)
        except Exception as e:
            self.status.configure(text="Rehber açılamadı: %s" % e)

    def installed(self):
        return bool(self.st.get("installed")) and find_installed_version() is not None

    def refresh_btn(self):
        self.btn.configure(text="OYNA" if self.installed() else "OYUNCU KUR", state="normal")

    def set_status(self, t):
        self.after(0, lambda: self.status.configure(text=t))

    def set_progress(self, p):
        self.after(0, lambda: self.bar.set(max(0, min(p, 1))))

    def cb(self):
        mx = {"v": 1}
        return {
            "setStatus": lambda t: self.set_status(t),
            "setMax": lambda m: mx.update(v=max(m, 1)),
            "setProgress": lambda p: self.after(0, lambda: self.bar.set(min(p / mx["v"], 1))),
        }

    def on_click(self):
        n = self.name.get().strip()
        if not (3 <= len(n) <= 16) or not all(c.isalnum() or c == "_" for c in n):
            self.status.configure(text="Oyuncu adı 3-16 karakter, harf/rakam/_ olmalı.")
            return
        self.st.update(name=n, ram=self.ram_v.get(), lang=LANGS.get(self.lang_var.get(), "tr_tr"),
                       optional={k: bool(v.get()) for k, v in self.opt_vars.items()})
        save_settings(self.st)
        self.btn.configure(state="disabled")
        threading.Thread(target=self.work, args=(n,), daemon=True).start()

    def work(self, n):
        try:
            GAME.mkdir(parents=True, exist_ok=True)
            if not self.installed():
                self.set_status("Minecraft kuruluyor...")
                mll.install.install_minecraft_version(MCV, str(GAME), callback=self.cb())
                self.set_status("NeoForge kuruluyor...")
                install_neoforge(self.set_status)
                self.st["installed"] = True
                save_settings(self.st)
            self.set_status("Modlar ve texturepackler güncelleniyor...")
            update_content(self.st, self.set_status, self.set_progress)
            ensure_options(self.st)
            save_settings(self.st)
            ver = find_installed_version()
            opts = {"username": n, "uuid": offline_uuid(n), "token": "",
                    "jvmArguments": ["-Xmx%dG" % self.st["ram"], "-Xms1G"],
                    "gameDirectory": str(GAME)}
            if CFG.get("server_ip"):
                opts["quickPlayMultiplayer"] = CFG["server_ip"]
            j = find_java()
            if j:
                opts["executablePath"] = j.replace("java.exe", "javaw.exe") if os.name == "nt" else j
            cmd = mll.command.get_minecraft_command(ver, str(GAME), opts)
            flags = 0x08000000 if os.name == "nt" else 0
            subprocess.Popen(cmd, cwd=str(GAME), creationflags=flags)
            self.set_status("Oyun açılıyor, iyi eğlenceler!")
            self.after(0, lambda: self.bar.set(1))
        except Exception as e:
            self.set_status("Hata: %s" % e)
        finally:
            self.after(0, self.refresh_btn)


if __name__ == "__main__":
    App().mainloop()
