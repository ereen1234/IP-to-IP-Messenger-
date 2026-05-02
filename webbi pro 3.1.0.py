# ═══════════════════════════════════════════════════════════════════════════════
#  WEBBİ PRO v3  –  Gelişmiş Şifreli Anlık Mesajlaşma
#  Özellikler: Oda sistemi, DM, emoji tepkileri, alıntı, yazıyor göstergesi,
#              okundu bilgisi, profil, bildirim, dosya gönderme, tema, admin araçları
# ═══════════════════════════════════════════════════════════════════════════════

import socket, threading, tkinter as tk, time, sqlite3, os, json, base64
import hashlib, random, struct, io, sys, csv
from tkinter import messagebox, ttk, filedialog, simpledialog, colorchooser
from datetime import datetime, timedelta
from cryptography.fernet import Fernet

# ─────────────────────────────────────────────────────────────
#  TEMALAR
# ─────────────────────────────────────────────────────────────
THEMES = {
    "Koyu (Varsayılan)": {
        "BG_MAIN": "#111b21", "BG_PANEL": "#202c33", "BG_INPUT": "#2a3942",
        "BG_BUBBLE_ME": "#005c4b", "BG_BUBBLE_OTHER": "#1f2c34",
        "BG_HEADER": "#202c33", "BG_SIDEBAR": "#111b21",
        "CLR_TEXT": "#e9edef", "CLR_SUBTEXT": "#8696a0",
        "CLR_GREEN": "#00a884", "CLR_ACCENT": "#25D366",
    },
    "Açık": {
        "BG_MAIN": "#f0f2f5", "BG_PANEL": "#ffffff", "BG_INPUT": "#e8e8e8",
        "BG_BUBBLE_ME": "#d9fdd3", "BG_BUBBLE_OTHER": "#ffffff",
        "BG_HEADER": "#008069", "BG_SIDEBAR": "#f0f2f5",
        "CLR_TEXT": "#111b21", "CLR_SUBTEXT": "#667781",
        "CLR_GREEN": "#008069", "CLR_ACCENT": "#25D366",
    },
    "Gece Mavisi": {
        "BG_MAIN": "#0d1b2a", "BG_PANEL": "#1b2838", "BG_INPUT": "#243447",
        "BG_BUBBLE_ME": "#1a4a6b", "BG_BUBBLE_OTHER": "#1b2838",
        "BG_HEADER": "#1b2838", "BG_SIDEBAR": "#0d1b2a",
        "CLR_TEXT": "#c7d5e0", "CLR_SUBTEXT": "#8a9ba8",
        "CLR_GREEN": "#66c0f4", "CLR_ACCENT": "#1b9af5",
    },
}

# Aktif tema renkleri (başlangıçta koyu)
T = dict(THEMES["Koyu (Varsayılan)"])
CLR_DANGER  = "#ff4d4d"
CLR_WARN    = "#ffd166"
CLR_ONLINE  = "#00d26a"
CLR_OFFLINE = "#8696a0"
PORT        = 55555
MAX_MSG     = 8192          # normal mesajlar için
MAX_PKT     = 10*1024*1024  # 10 MB – dosya paketleri için
HIST_LIMIT  = 150
MAX_FILE_MB = 5

USER_COLORS = [
    "#e53935","#d81b60","#8e24aa","#5e35b1",
    "#1e88e5","#00897b","#43a047","#fb8c00",
    "#6d4c41","#546e7a","#e64a19","#00acc1",
]

EMOJI_LIST = [
    "😀","😂","😍","😎","😢","😡","👍","👎","🙏","🎉",
    "❤️","🔥","💯","🤔","😴","🤝","✅","❌","⭐","🎯",
    "💬","📢","🚀","💡","😇","🥳","😤","🫡","💀","🫶",
    "🍕","☕","🎮","🏆","👀","🤣","😬","🫠","💪","🌟",
]

REACTION_EMOJIS = ["👍","❤️","😂","😮","😢","👏","🔥","💯"]

STATUS_OPTIONS = ["🟢 Müsait","🟡 Meşgul","🔴 Rahatsız Etme","⚫ Görünmez"]

# ─────────────────────────────────────────────────────────────
#  YARDIMCI FONKSİYONLAR
# ─────────────────────────────────────────────────────────────
def t(key):             return T.get(key, "#ffffff")
def user_color(name):   return USER_COLORS[int(hashlib.md5(name.encode()).hexdigest(),16) % len(USER_COLORS)]
def initials(name):
    p = name.strip().split()
    return (p[0][0]+p[1][0]).upper() if len(p)>=2 else name[:2].upper() or "??"
def fmt_time(dt):       return dt.strftime("%H:%M")
def fmt_date(dt):
    d = datetime.now().date()
    return "Bugün" if dt.date()==d else ("Dün" if dt.date()==d-timedelta(days=1) else dt.strftime("%d.%m.%Y"))
def hash_pw(pw):        return hashlib.sha256(pw.encode()).hexdigest()
def now_str():          return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
def short_ts():         return datetime.now().strftime("%H:%M")

def play_beep():
    """Windows'ta sistem sesi çal, diğer OS'ta sessiz geç."""
    try:
        if sys.platform == "win32":
            import winsound
            winsound.MessageBeep(winsound.MB_OK)
    except Exception:
        pass

def flash_taskbar(root):
    """Windows görev çubuğunda yanıp sön."""
    try:
        if sys.platform == "win32":
            import ctypes
            hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
            ctypes.windll.user32.FlashWindow(hwnd, True)
    except Exception:
        pass

# ─────────────────────────────────────────────────────────────
#  VERİTABANI
# ─────────────────────────────────────────────────────────────
class ChatDB:
    def __init__(self, path="webbi_v3.db"):
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.Lock()
        self._init()

    def _init(self):
        c = self.conn.cursor()
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            name TEXT PRIMARY KEY,
            password_hash TEXT,
            color TEXT,
            status TEXT DEFAULT '🟢 Müsait',
            avatar_color TEXT,
            joined_at TEXT
        );
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender TEXT, content TEXT, ts TEXT,
            room TEXT DEFAULT 'genel',
            reply_to INTEGER DEFAULT NULL,
            edited INTEGER DEFAULT 0,
            deleted INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS reactions (
            msg_id INTEGER, emoji TEXT, user TEXT,
            PRIMARY KEY(msg_id, emoji, user)
        );
        CREATE TABLE IF NOT EXISTS banned_ips (
            ip TEXT PRIMARY KEY, name TEXT, ts TEXT,
            until TEXT DEFAULT NULL
        );
        CREATE TABLE IF NOT EXISTS rooms (
            name TEXT PRIMARY KEY,
            password_hash TEXT DEFAULT NULL,
            created_by TEXT,
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS read_receipts (
            msg_id INTEGER, user TEXT,
            PRIMARY KEY(msg_id, user)
        );
        """)
        # Varsayılan odalar
        for room in ["genel","duyuru","oyun","destek"]:
            c.execute("INSERT OR IGNORE INTO rooms VALUES (?,NULL,'sistem',?)",(room,now_str()))
        self.conn.commit()

    # ── Kullanıcı ──
    def register(self, name, pw):
        with self.lock:
            c = self.conn.cursor()
            c.execute("SELECT 1 FROM users WHERE name=?",(name,))
            if c.fetchone(): return False,"Bu kullanıcı adı alınmış."
            c.execute("INSERT INTO users VALUES (?,?,?,?,?,?)",
                      (name,hash_pw(pw),user_color(name),"🟢 Müsait",user_color(name),now_str()))
            self.conn.commit()
            return True,""

    def login(self, name, pw):
        with self.lock:
            c = self.conn.cursor()
            c.execute("SELECT password_hash FROM users WHERE name=?",(name,))
            row = c.fetchone()
            if not row: return False,"Kullanıcı bulunamadı."
            if row[0] != hash_pw(pw): return False,"Yanlış şifre."
            return True,""

    def guest_login(self, name):
        """Şifresiz misafir girişi – kullanıcı yoksa oluştur."""
        with self.lock:
            c = self.conn.cursor()
            c.execute("SELECT 1 FROM users WHERE name=?",(name,))
            if not c.fetchone():
                c.execute("INSERT INTO users VALUES (?,?,?,?,?,?)",
                          (name,None,user_color(name),"🟢 Müsait",user_color(name),now_str()))
                self.conn.commit()
        return True,""

    def set_status(self, name, status):
        with self.lock:
            c = self.conn.cursor()
            c.execute("UPDATE users SET status=? WHERE name=?",(status,name))
            self.conn.commit()

    def get_status(self, name):
        with self.lock:
            c = self.conn.cursor()
            c.execute("SELECT status FROM users WHERE name=?",(name,))
            row = c.fetchone()
            return row[0] if row else "🟢 Müsait"

    def set_avatar_color(self, name, color):
        with self.lock:
            c = self.conn.cursor()
            c.execute("UPDATE users SET avatar_color=? WHERE name=?",(color,name))
            self.conn.commit()

    def get_user_info(self, name):
        with self.lock:
            c = self.conn.cursor()
            c.execute("SELECT name,color,status,avatar_color,joined_at FROM users WHERE name=?",(name,))
            return c.fetchone()

    # ── Mesajlar ──
    def save_msg(self, sender, content, room="genel", reply_to=None):
        ts = now_str()
        with self.lock:
            c = self.conn.cursor()
            c.execute("INSERT INTO messages(sender,content,ts,room,reply_to) VALUES(?,?,?,?,?)",
                      (sender,content,ts,room,reply_to))
            self.conn.commit()
            return c.lastrowid

    def edit_msg(self, msg_id, new_content):
        with self.lock:
            c = self.conn.cursor()
            c.execute("UPDATE messages SET content=?,edited=1 WHERE id=?",(new_content,msg_id))
            self.conn.commit()

    def delete_msg(self, msg_id):
        with self.lock:
            c = self.conn.cursor()
            c.execute("UPDATE messages SET deleted=1,content='[Mesaj silindi]' WHERE id=?",(msg_id,))
            self.conn.commit()

    def get_msg(self, msg_id):
        with self.lock:
            c = self.conn.cursor()
            c.execute("SELECT id,sender,content,ts FROM messages WHERE id=?",(msg_id,))
            return c.fetchone()

    def get_recent(self, room="genel", limit=HIST_LIMIT):
        with self.lock:
            c = self.conn.cursor()
            c.execute("""SELECT id,sender,content,ts,reply_to,edited,deleted
                         FROM messages WHERE room=? ORDER BY id DESC LIMIT ?""",(room,limit))
            return list(reversed(c.fetchall()))

    def search(self, kw, room="genel"):
        with self.lock:
            c = self.conn.cursor()
            c.execute("""SELECT id,sender,content,ts FROM messages
                         WHERE room=? AND content LIKE ? AND deleted=0
                         ORDER BY id DESC LIMIT 60""",(room,f"%{kw}%"))
            return c.fetchall()

    def export_csv(self, room, path):
        rows = self.get_recent(room, limit=99999)
        with open(path,"w",newline="",encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["ID","Gönderen","İçerik","Zaman","Alıntı","Düzenlendi","Silindi"])
            w.writerows(rows)

    # ── Tepkiler ──
    def add_reaction(self, msg_id, emoji, user):
        with self.lock:
            c = self.conn.cursor()
            c.execute("INSERT OR IGNORE INTO reactions VALUES(?,?,?)",(msg_id,emoji,user))
            self.conn.commit()

    def remove_reaction(self, msg_id, emoji, user):
        with self.lock:
            c = self.conn.cursor()
            c.execute("DELETE FROM reactions WHERE msg_id=? AND emoji=? AND user=?",(msg_id,emoji,user))
            self.conn.commit()

    def get_reactions(self, msg_id):
        with self.lock:
            c = self.conn.cursor()
            c.execute("SELECT emoji,COUNT(*) FROM reactions WHERE msg_id=? GROUP BY emoji",(msg_id,))
            return c.fetchall()

    # ── Banlar ──
    def add_ban(self, ip, name, minutes=None):
        until = (datetime.now()+timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M:%S") if minutes else None
        with self.lock:
            c = self.conn.cursor()
            c.execute("INSERT OR REPLACE INTO banned_ips VALUES(?,?,?,?)",(ip,name,now_str(),until))
            self.conn.commit()

    def remove_ban(self, ip):
        with self.lock:
            c = self.conn.cursor()
            c.execute("DELETE FROM banned_ips WHERE ip=?",(ip,))
            self.conn.commit()

    def is_banned(self, ip):
        with self.lock:
            c = self.conn.cursor()
            c.execute("SELECT until FROM banned_ips WHERE ip=?",(ip,))
            row = c.fetchone()
            if not row: return False
            if row[0] is None: return True
            return datetime.now() < datetime.strptime(row[0],"%Y-%m-%d %H:%M:%S")

    def get_bans(self):
        with self.lock:
            c = self.conn.cursor()
            c.execute("SELECT ip,name,ts,until FROM banned_ips")
            return c.fetchall()

    def clear_bans(self):
        with self.lock:
            c = self.conn.cursor()
            c.execute("DELETE FROM banned_ips")
            self.conn.commit()

    # ── Odalar ──
    def get_rooms(self):
        with self.lock:
            c = self.conn.cursor()
            c.execute("SELECT name,password_hash FROM rooms")
            return c.fetchall()

    def add_room(self, name, pw=None, creator="sistem"):
        ph = hash_pw(pw) if pw else None
        with self.lock:
            c = self.conn.cursor()
            c.execute("INSERT OR IGNORE INTO rooms VALUES(?,?,?,?)",(name,ph,creator,now_str()))
            self.conn.commit()

    def check_room_pw(self, name, pw):
        with self.lock:
            c = self.conn.cursor()
            c.execute("SELECT password_hash FROM rooms WHERE name=?",(name,))
            row = c.fetchone()
            if not row: return False
            if row[0] is None: return True
            return row[0] == hash_pw(pw)

    # ── Okundu bilgisi ──
    def mark_read(self, msg_id, user):
        with self.lock:
            c = self.conn.cursor()
            c.execute("INSERT OR IGNORE INTO read_receipts VALUES(?,?)",(msg_id,user))
            self.conn.commit()

    def get_readers(self, msg_id):
        with self.lock:
            c = self.conn.cursor()
            c.execute("SELECT user FROM read_receipts WHERE msg_id=?",(msg_id,))
            return [r[0] for r in c.fetchall()]

    # ── İstatistik ──
    def stats(self, room="genel"):
        with self.lock:
            c = self.conn.cursor()
            c.execute("SELECT COUNT(*) FROM messages WHERE room=? AND deleted=0",(room,))
            total = c.fetchone()[0]
            c.execute("""SELECT sender,COUNT(*) as n FROM messages
                         WHERE room=? AND deleted=0 GROUP BY sender ORDER BY n DESC LIMIT 10""",(room,))
            top = c.fetchall()
            c.execute("SELECT COUNT(*) FROM banned_ips")
            bans = c.fetchone()[0]
            return {"total":total,"top_users":top,"bans":bans}

    def close(self):
        self.conn.close()

# ─────────────────────────────────────────────────────────────
#  ANA UYGULAMA
# ─────────────────────────────────────────────────────────────
class WebbIPro:
    def __init__(self, root):
        self.root = root
        self.root.title("WEBBİ PRO v3")
        self.root.geometry("1080x720")
        self.root.minsize(360,420)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        # Durum
        self.nickname    = ""
        self.target_ip   = ""
        self.is_connected= False
        self.is_admin    = False
        self.cipher      = None
        self.server_key  = None
        self.client      = None
        self.server_sock = None
        self._alive      = True
        self.current_room= "genel"
        self.reply_to_id = None   # alıntı yapılan mesaj id'si
        self.reply_to_txt= None

        # Sunucu veri yapıları
        self.server_clients = {}  # conn -> (nick, ip)
        self.client_conns   = {}  # nick -> conn
        self.banned_ips     = {}  # ip -> nick (önbellek)
        self.typing_users   = {}  # nick -> timer
        self.user_statuses  = {}  # nick -> status string

        # UI referansları
        self.msg_container  = None
        self.canvas         = None
        self.msg_ent        = None
        self.user_listbox   = None
        self.room_listbox   = None
        self.admin_win      = None
        self.search_win     = None
        self.profile_win    = None
        self._msg_window_id = None
        self.bubble_map     = {}   # msg_id -> frame widget
        self.reaction_frames= {}   # msg_id -> reaction_frame widget

        self.status_var      = tk.StringVar(value="Bağlı değil")
        self.online_count_var= tk.StringVar(value="0 çevrimiçi")
        self.typing_var      = tk.StringVar(value="")
        self.unread          = 0
        self.notif_sound     = tk.BooleanVar(value=True)
        self.notif_flash     = tk.BooleanVar(value=True)
        self.font_size_var   = tk.IntVar(value=10)
        self.theme_var       = tk.StringVar(value="Koyu (Varsayılan)")
        self.hoş_geldin_msg  = tk.StringVar(value="Sohbet odasına hoş geldiniz! 🎉")
        self.welcome_enabled = tk.BooleanVar(value=True)

        self.db = ChatDB()
        self._setup_fonts()
        self._apply_theme("Koyu (Varsayılan)")
        self._build_login_ui()

    # ── Güvenli after ──
    def _safe_after(self, fn, *args):
        if self._alive:
            try: self.root.after(0, fn, *args)
            except RuntimeError: pass

    # ── Fontlar ──
    def _setup_fonts(self):
        sz = self.font_size_var.get()
        self.font_title  = ("Segoe UI", 22, "bold")
        self.font_header = ("Segoe UI", 11, "bold")
        self.font_body   = ("Segoe UI", sz)
        self.font_small  = ("Segoe UI", sz-2)
        self.font_bold   = ("Segoe UI", sz, "bold")
        self.font_mono   = ("Consolas", sz-1)

    # ── Tema uygula ──
    def _apply_theme(self, name):
        global T
        T = dict(THEMES.get(name, THEMES["Koyu (Varsayılan)"]))

    # ════════════════════════════════════════════════════════
    #  GİRİŞ / KAYIT EKRANI
    # ════════════════════════════════════════════════════════
    def _build_login_ui(self):
        self.login_frame = tk.Frame(self.root, bg=t("BG_MAIN"))
        self.login_frame.place(relx=0.5, rely=0.5, anchor="center")

        tk.Label(self.login_frame, text="WEBBİ PRO", fg=t("CLR_ACCENT"),
                 bg=t("BG_MAIN"), font=("Segoe UI",32,"bold")).pack(pady=(0,4))
        tk.Label(self.login_frame, text="v3 — Güvenli Şifreli Mesajlaşma",
                 fg=t("CLR_SUBTEXT"), bg=t("BG_MAIN"), font=self.font_small).pack(pady=(0,24))

        # Notebook: Giriş / Kayıt
        nb = ttk.Notebook(self.login_frame)
        nb.pack()

        f_login  = tk.Frame(nb, bg=t("BG_MAIN"), padx=30, pady=20)
        f_reg    = tk.Frame(nb, bg=t("BG_MAIN"), padx=30, pady=20)
        f_guest  = tk.Frame(nb, bg=t("BG_MAIN"), padx=30, pady=20)
        nb.add(f_login, text=" 🔑 Giriş ")
        nb.add(f_reg,   text=" 📝 Kayıt ")
        nb.add(f_guest, text=" 👤 Misafir ")

        # ── Giriş sekmesi
        self._field(f_login, "Kullanıcı Adı")
        self.login_name = self._entry(f_login); self.login_name.pack(pady=(0,8))
        self._field(f_login, "Şifre")
        self.login_pw   = self._entry(f_login, show="●"); self.login_pw.pack(pady=(0,8))
        self._field(f_login, "Sunucu IP")
        self.login_ip   = self._entry(f_login); self.login_ip.insert(0, socket.gethostbyname(socket.gethostname()))
        self.login_ip.pack(pady=(0,14))
        self._btn(f_login,"🖥  Sunucu Kur & Giriş",lambda: self._do_login(host=True), bg="#075E54").pack(fill="x",pady=2)
        self._btn(f_login,"🔗  Sadece Giriş Yap",   lambda: self._do_login(host=False),bg=t("CLR_GREEN")).pack(fill="x",pady=2)

        # ── Kayıt sekmesi
        self._field(f_reg, "Kullanıcı Adı")
        self.reg_name = self._entry(f_reg); self.reg_name.pack(pady=(0,8))
        self._field(f_reg, "Şifre")
        self.reg_pw   = self._entry(f_reg, show="●"); self.reg_pw.pack(pady=(0,8))
        self._field(f_reg, "Şifre (Tekrar)")
        self.reg_pw2  = self._entry(f_reg, show="●"); self.reg_pw2.pack(pady=(0,14))
        self._btn(f_reg,"✅  Hesap Oluştur", self._do_register, bg=t("CLR_GREEN")).pack(fill="x")

        # ── Misafir sekmesi
        self._field(f_guest, "Takma Ad")
        self.guest_name= self._entry(f_guest); self.guest_name.pack(pady=(0,8))
        self._field(f_guest, "Sunucu IP")
        self.guest_ip  = self._entry(f_guest); self.guest_ip.insert(0, socket.gethostbyname(socket.gethostname()))
        self.guest_ip.pack(pady=(0,14))
        self._btn(f_guest,"🖥  Sunucu Kur & Giriş",lambda: self._do_guest(host=True), bg="#075E54").pack(fill="x",pady=2)
        self._btn(f_guest,"🔗  Misafir Olarak Katıl",lambda: self._do_guest(host=False),bg=t("CLR_GREEN")).pack(fill="x",pady=2)

        self.login_status = tk.Label(self.login_frame, text="", fg=CLR_WARN,
                                     bg=t("BG_MAIN"), font=self.font_small)
        self.login_status.pack(pady=8)

    def _field(self, p, txt):
        tk.Label(p, text=txt, fg=t("CLR_SUBTEXT"), bg=t("BG_MAIN"),
                 font=self.font_small, anchor="w").pack(fill="x")

    def _entry(self, p, show="", width=28):
        e = tk.Entry(p, bg=t("BG_INPUT"), fg=t("CLR_TEXT"), insertbackground=t("CLR_TEXT"),
                     relief="flat", font=self.font_body, width=width, show=show)
        e.configure(highlightthickness=1, highlightbackground=t("BG_PANEL"),
                    highlightcolor=t("CLR_GREEN"))
        return e

    def _do_register(self):
        n,p,p2 = self.reg_name.get().strip(), self.reg_pw.get(), self.reg_pw2.get()
        if not n: self.login_status.config(text="⚠ Ad girin!"); return
        if len(n)>24: self.login_status.config(text="⚠ Ad 24 karakter max!"); return
        if p != p2:   self.login_status.config(text="⚠ Şifreler uyuşmuyor!"); return
        if len(p)<4:  self.login_status.config(text="⚠ Şifre en az 4 karakter!"); return
        ok, msg = self.db.register(n, p)
        if ok: self.login_status.config(text="✅ Kayıt başarılı! Giriş yapabilirsiniz.", fg=CLR_ONLINE)
        else:  self.login_status.config(text=f"⚠ {msg}", fg=CLR_WARN)

    def _do_login(self, host=False):
        n = self.login_name.get().strip()
        p = self.login_pw.get()
        ip= self.login_ip.get().strip()
        if not n: self.login_status.config(text="⚠ Ad girin!"); return
        ok, msg = self.db.login(n, p)
        if not ok: self.login_status.config(text=f"⚠ {msg}"); return
        self.nickname = n; self.target_ip = ip
        self.login_status.config(text="⏳ Bağlanıyor…", fg=CLR_WARN)
        if host: self.is_admin=True; threading.Thread(target=self._run_server,daemon=True).start(); time.sleep(0.5)
        threading.Thread(target=self._connect_task, daemon=True).start()

    def _do_guest(self, host=False):
        n  = self.guest_name.get().strip()
        ip = self.guest_ip.get().strip()
        if not n: self.login_status.config(text="⚠ Takma ad girin!"); return
        self.db.guest_login(n)
        self.nickname = n; self.target_ip = ip
        self.login_status.config(text="⏳ Bağlanıyor…", fg=CLR_WARN)
        if host: self.is_admin=True; threading.Thread(target=self._run_server,daemon=True).start(); time.sleep(0.5)
        threading.Thread(target=self._connect_task, daemon=True).start()

    # ════════════════════════════════════════════════════════
    #  SUNUCU
    # ════════════════════════════════════════════════════════
    def _run_server(self):
        self.server_key = Fernet.generate_key()
        self.cipher     = Fernet(self.server_key)
        self.server_sock= socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            self.server_sock.bind(("0.0.0.0", PORT))
            self.server_sock.listen(50)
            while self._alive:
                try:
                    conn, addr = self.server_sock.accept()
                    threading.Thread(target=self._relay, args=(conn,addr), daemon=True).start()
                except OSError: break
        except Exception: pass

    @staticmethod
    def _recv_exact(sock, n):
        """Tam olarak n byte oku."""
        buf = b""
        while len(buf) < n:
            chunk = sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("Bağlantı kapandı")
            buf += chunk
        return buf

    @staticmethod
    def _recv_packet(sock, cipher):
        """4-byte uzunluk öneki + şifreli veriyi oku, çöz."""
        raw_len = WebbIPro._recv_exact(sock, 4)
        length  = struct.unpack(">I", raw_len)[0]
        if length > MAX_PKT:
            raise ValueError(f"Paket çok büyük: {length}")
        data = WebbIPro._recv_exact(sock, length)
        return cipher.decrypt(data).decode()

    def _relay(self, conn, addr):
        nick = "?"
        try:
            # Anahtar gönder (sabit 44 byte, ham)
            conn.sendall(self.server_key)
            # İlk paket: şifreli takma ad
            nick_raw = self._recv_exact(conn, 4)
            nick_len = struct.unpack(">I", nick_raw)[0]
            nick_enc = self._recv_exact(conn, nick_len)
            nick = self.cipher.decrypt(nick_enc).decode()
            if self.db.is_banned(addr[0]):
                self._send_to(conn, "SYS_KICK:IP adresiniz banlanmış.")
                conn.close(); return
            self.server_clients[conn] = (nick, addr[0])
            self.client_conns[nick]   = conn
            self.db.upsert_user(nick) if hasattr(self.db,"upsert_user") else self.db.guest_login(nick)
            if self.welcome_enabled.get():
                self._send_to(conn, f"SYS_NOTIF:{self.hoş_geldin_msg.get()}")
            self._broadcast_sys(f"{nick} odaya katıldı 🎉")
            self._safe_after(self._refresh_user_list)
            self._safe_after(self._update_admin_ui)
            while True:
                dec = self._recv_packet(conn, self.cipher)
                if self.db.is_banned(addr[0]):
                    self._send_to(conn,"SYS_NOTIF:🚫 Mesajınız susturuldu."); continue
                self._route_packet(nick, addr[0], dec)
        except Exception: pass
        finally:
            nick_left = self.server_clients.pop(conn, (nick,""))[0]
            self.client_conns.pop(nick_left, None)
            self._broadcast_sys(f"{nick_left} ayrıldı 👋")
            self._safe_after(self._refresh_user_list)
            self._safe_after(self._update_admin_ui)
            conn.close()

    def _route_packet(self, nick, ip, dec):
        """Sunucu: gelen paketi türüne göre yönlendir."""
        if dec.startswith("DM|"):
            _, target, content = dec.split("|",2)
            self._relay_dm(nick, target, content); return
        if dec.startswith("TYPING|"):
            _, room = dec.split("|",1)
            self._broadcast_typing(nick, room); return
        if dec.startswith("REACTION|"):
            _, msg_id, emoji = dec.split("|",2)
            self.db.add_reaction(int(msg_id), emoji, nick)
            self._broadcast_raw(f"REACT_UPDATE|{msg_id}|{emoji}|{nick}"); return
        if dec.startswith("READ|"):
            _, msg_id = dec.split("|",1)
            self.db.mark_read(int(msg_id), nick)
            self._broadcast_raw(f"READ_UPDATE|{msg_id}|{nick}"); return
        if dec.startswith("FILE|"):
            self._broadcast_raw(dec); return
        if dec.startswith("EDIT_MSG|"):
            _, msg_id, new_content = dec.split("|",2)
            self.db.edit_msg(int(msg_id), new_content)
            self._broadcast_raw(f"EDIT_UPDATE|{msg_id}|{new_content}"); return
        if dec.startswith("DEL_MSG|"):
            _, msg_id = dec.split("|",1)
            self.db.delete_msg(int(msg_id))
            self._broadcast_raw(f"DEL_UPDATE|{msg_id}"); return
        if dec.startswith("STATUS|"):
            _, status = dec.split("|",1)
            self.db.set_status(nick, status)
            self._broadcast_raw(f"STATUS_UPDATE|{nick}|{status}"); return
        # Normal mesaj: ROOM|ROOM_NAME|CONTENT veya sadece içerik
        if dec.startswith("ROOM_MSG|"):
            _, room, content = dec.split("|",2)
            mid = self.db.save_msg(nick, content, room)
            self._broadcast_raw(f"MSG|{room}|{nick}|{mid}|{content}"); return
        # Geriye dönük uyumluluk
        mid = self.db.save_msg(nick, dec)
        self._broadcast_raw(f"MSG|genel|{nick}|{mid}|{dec}")

    def _relay_dm(self, sender, target, content):
        packet = f"DM_RECV|{sender}|{content}"
        for n in [sender, target]:
            c = self.client_conns.get(n)
            if c:
                try: self._send_to(c, packet)
                except Exception: pass

    def _broadcast_sys(self, msg):
        self._broadcast_raw(f"SYS_NOTIF:{msg}")

    def _broadcast_typing(self, nick, room):
        self._broadcast_raw(f"TYPING_NOTIF|{nick}|{room}")

    def _broadcast_raw(self, text):
        if not self.cipher: return
        data = self.cipher.encrypt(text.encode())
        packet = struct.pack(">I", len(data)) + data
        for c in list(self.server_clients.keys()):
            try: c.sendall(packet)
            except Exception: pass

    def _send_to(self, conn, text):
        if not self.cipher: return
        data = self.cipher.encrypt(text.encode())
        conn.sendall(struct.pack(">I", len(data)) + data)

    # ════════════════════════════════════════════════════════
    #  İSTEMCİ BAĞLANTI
    # ════════════════════════════════════════════════════════
    def _connect_task(self):
        self.client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.client.settimeout(7)
        try:
            self.client.connect((self.target_ip, PORT))
            self.client.settimeout(None)
            key = self._recv_exact(self.client, 44)
            self.cipher = Fernet(key)
            enc_nick = self.cipher.encrypt(self.nickname.encode())
            self.client.sendall(struct.pack(">I", len(enc_nick)) + enc_nick)
            self.is_connected = True
            self._safe_after(self._show_chat_ui)
            threading.Thread(target=self._recv_loop, daemon=True).start()
        except socket.timeout:
            self._safe_after(lambda: self.login_status.config(text="❌ Zaman aşımı!"))
        except ConnectionRefusedError:
            self._safe_after(lambda: self.login_status.config(text="❌ Bağlantı reddedildi!"))
        except Exception as ex:
            self._safe_after(lambda: self.login_status.config(text=f"❌ {ex}"))

    def _recv_loop(self):
        while self.is_connected and self._alive:
            try:
                dec = self._recv_packet(self.client, self.cipher)
                self._safe_after(self._process, dec)
            except Exception: break
        self._safe_after(self._on_disconnect)

    def _process(self, dec):
        if dec.startswith("SYS_NOTIF:"):
            self._sys_label(dec[10:]); return
        if dec.startswith("SYS_KICK:"):
            messagebox.showerror("Atıldınız", dec[9:])
            self._on_disconnect(); return
        if dec.startswith("DM_RECV|"):
            _, sender, content = dec.split("|",2)
            tag = "(Özel)" if sender==self.nickname else f"(Özel ← {sender})"
            self._add_bubble(sender, f"{tag} {content}", is_dm=True)
            self._notify(f"Özel mesaj: {sender}"); return
        if dec.startswith("TYPING_NOTIF|"):
            _, nick, room = dec.split("|",2)
            if nick!=self.nickname and room==self.current_room:
                self._show_typing(nick); return
        if dec.startswith("REACT_UPDATE|"):
            _, mid, emoji, user = dec.split("|",3)
            self._update_reaction_ui(int(mid), emoji, user); return
        if dec.startswith("READ_UPDATE|"):
            _, mid, user = dec.split("|",2)
            self._update_read_ui(int(mid), user); return
        if dec.startswith("STATUS_UPDATE|"):
            _, nick, status = dec.split("|",2)
            self.user_statuses[nick] = status
            self._refresh_user_list(); return
        if dec.startswith("MSG|"):
            parts = dec.split("|",4)
            if len(parts)==5:
                _, room, sender, mid, content = parts
                if room == self.current_room:
                    is_me = (sender==self.nickname)
                    if not is_me:
                        self._add_bubble(sender, content, msg_id=int(mid))
                        self._notify(f"{sender}: {content[:40]}")
                    self.db.mark_read(int(mid), self.nickname)
                    self._send_packet(f"READ|{mid}")
            return
        if dec.startswith("FILE|"):
            self._add_file_from_packet(dec); return
        if dec.startswith("EDIT_UPDATE|"):
            _, mid, new_content = dec.split("|",2)
            self._apply_edit_ui(int(mid), new_content); return
        if dec.startswith("DEL_UPDATE|"):
            _, mid = dec.split("|",1)
            self._apply_delete_ui(int(mid)); return

    # ════════════════════════════════════════════════════════
    #  SOHBET UI
    # ════════════════════════════════════════════════════════
    def _show_chat_ui(self):
        self.login_frame.destroy()
        self.root.title(f"WEBBİ PRO v3 — {self.nickname}")
        self.root.columnconfigure(0, minsize=200)
        self.root.columnconfigure(1, minsize=140)
        self.root.columnconfigure(2, weight=1)
        self.root.rowconfigure(0, weight=1)
        self._build_sidebar()
        self._build_room_panel()
        self._build_chat_panel()
        self._load_history()

    # ── Sol: Kullanıcı listesi ─────────────────────────────
    def _build_sidebar(self):
        sb = tk.Frame(self.root, bg=t("BG_SIDEBAR"), width=200)
        sb.grid(row=0, column=0, sticky="nsew"); sb.grid_propagate(False)
        sb.rowconfigure(2, weight=1); sb.columnconfigure(0, weight=1)

        # Üst başlık
        hdr = tk.Frame(sb, bg=t("BG_HEADER"), height=52)
        hdr.grid(row=0, column=0, sticky="ew"); hdr.grid_propagate(False)
        tk.Label(hdr, text="WEBBİ", fg=t("CLR_ACCENT"), bg=t("BG_HEADER"),
                 font=("Segoe UI",14,"bold")).place(relx=0.5,rely=0.5,anchor="center")

        # Kendi profil satırı
        prow = tk.Frame(sb, bg=t("BG_SIDEBAR"))
        prow.grid(row=1, column=0, sticky="ew", padx=6, pady=4)
        av = tk.Label(prow, text=initials(self.nickname), bg=user_color(self.nickname),
                      fg="white", font=self.font_small, width=3, height=1)
        av.pack(side="left", padx=(0,6))
        av.bind("<Button-1>", lambda e: self._open_profile())
        nick_lbl = tk.Label(prow, text=self.nickname, fg=t("CLR_TEXT"),
                            bg=t("BG_SIDEBAR"), font=self.font_bold, cursor="hand2")
        nick_lbl.pack(side="left")
        nick_lbl.bind("<Button-1>", lambda e: self._open_profile())
        if self.is_admin:
            tk.Label(prow, text="👑", bg=t("BG_SIDEBAR"), font=self.font_small).pack(side="left")

        # Çevrimiçi sayacı
        tk.Label(sb, textvariable=self.online_count_var, fg=t("CLR_SUBTEXT"),
                 bg=t("BG_SIDEBAR"), font=self.font_small).grid(row=2, column=0, sticky="nw", padx=8)

        # Kullanıcı listesi
        lf = tk.Frame(sb, bg=t("BG_SIDEBAR"))
        lf.grid(row=3, column=0, sticky="nsew", pady=(20,0))
        lf.rowconfigure(0, weight=1); lf.columnconfigure(0, weight=1)
        sb.rowconfigure(3, weight=1)

        self.user_listbox = tk.Listbox(lf, bg=t("BG_SIDEBAR"), fg=t("CLR_TEXT"),
                                       selectbackground=t("BG_PANEL"), relief="flat",
                                       bd=0, font=self.font_body, activestyle="none",
                                       cursor="hand2")
        self.user_listbox.grid(row=0, column=0, sticky="nsew")
        self.user_listbox.bind("<Double-Button-1>", self._open_dm)

        scr = tk.Scrollbar(lf, orient="vertical", command=self.user_listbox.yview)
        scr.grid(row=0, column=1, sticky="ns")
        self.user_listbox.config(yscrollcommand=scr.set)

        # Yazıyor göstergesi
        tk.Label(sb, textvariable=self.typing_var, fg=t("CLR_GREEN"),
                 bg=t("BG_SIDEBAR"), font=("Segoe UI",8,"italic")).grid(
                 row=4, column=0, sticky="w", padx=8)

        # Alt butonlar
        bot = tk.Frame(sb, bg=t("BG_SIDEBAR"))
        bot.grid(row=5, column=0, sticky="ew", padx=6, pady=6)
        if self.is_admin:
            self._btn(bot,"⚙ Yönetim",self._open_admin,bg="#075E54",font=self.font_small).pack(fill="x",pady=1)
        self._btn(bot,"🔍 Ara",    self._open_search, bg=t("BG_PANEL"),font=self.font_small).pack(fill="x",pady=1)
        self._btn(bot,"🎨 Tema",   self._open_settings,bg=t("BG_PANEL"),font=self.font_small).pack(fill="x",pady=1)
        self._btn(bot,"🚪 Çıkış",  self._on_close,    bg=CLR_DANGER,  font=self.font_small).pack(fill="x",pady=1)

        self._refresh_user_list()

    # ── Orta: Oda listesi ──────────────────────────────────
    def _build_room_panel(self):
        rp = tk.Frame(self.root, bg=t("BG_PANEL"), width=140)
        rp.grid(row=0, column=1, sticky="nsew"); rp.grid_propagate(False)
        rp.rowconfigure(1, weight=1); rp.columnconfigure(0, weight=1)

        tk.Label(rp, text="ODALAR", fg=t("CLR_SUBTEXT"), bg=t("BG_PANEL"),
                 font=self.font_small).pack(pady=(10,4), padx=6, anchor="w")

        lf = tk.Frame(rp, bg=t("BG_PANEL"))
        lf.pack(fill="both", expand=True)
        lf.rowconfigure(0, weight=1); lf.columnconfigure(0, weight=1)

        self.room_listbox = tk.Listbox(lf, bg=t("BG_PANEL"), fg=t("CLR_TEXT"),
                                       selectbackground=t("BG_INPUT"), relief="flat",
                                       bd=0, font=self.font_body, activestyle="none",
                                       cursor="hand2")
        self.room_listbox.grid(row=0, column=0, sticky="nsew")
        self.room_listbox.bind("<<ListboxSelect>>", self._change_room)

        for name, pw in self.db.get_rooms():
            icon = "🔒" if pw else "#"
            self.room_listbox.insert("end", f" {icon} {name}")

        if self.is_admin:
            self._btn(rp,"+ Oda Ekle",self._add_room,bg=t("BG_INPUT"),font=self.font_small).pack(fill="x",padx=6,pady=6)

    # ── Sağ: Sohbet paneli ─────────────────────────────────
    def _build_chat_panel(self):
        cp = tk.Frame(self.root, bg=t("BG_MAIN"))
        cp.grid(row=0, column=2, sticky="nsew")
        cp.rowconfigure(1, weight=1); cp.columnconfigure(0, weight=1)
        self._chat_panel = cp

        # Başlık
        hdr = tk.Frame(cp, bg=t("BG_HEADER"), height=52)
        hdr.grid(row=0, column=0, sticky="ew"); hdr.grid_propagate(False)
        self.room_title_lbl = tk.Label(hdr, text=f"# {self.current_room}",
                                       fg=t("CLR_TEXT"), bg=t("BG_HEADER"), font=self.font_header)
        self.room_title_lbl.pack(side="left", padx=16)
        tk.Label(hdr, text="●", fg=CLR_ONLINE, bg=t("BG_HEADER"), font=self.font_body).pack(side="right",padx=4)
        tk.Label(hdr, textvariable=self.status_var, fg=t("CLR_SUBTEXT"),
                 bg=t("BG_HEADER"), font=self.font_small).pack(side="right")

        # Mesaj alanı
        ma = tk.Frame(cp, bg=t("BG_MAIN"))
        ma.grid(row=1, column=0, sticky="nsew")
        ma.rowconfigure(0, weight=1); ma.columnconfigure(0, weight=1)

        self.canvas = tk.Canvas(ma, bg=t("BG_MAIN"), highlightthickness=0)
        self.canvas.grid(row=0, column=0, sticky="nsew")

        scr = tk.Scrollbar(ma, orient="vertical", command=self.canvas.yview)
        scr.grid(row=0, column=1, sticky="ns")
        self.canvas.config(yscrollcommand=scr.set)

        self.msg_container = tk.Frame(self.canvas, bg=t("BG_MAIN"))
        self._msg_window_id = self.canvas.create_window((0,0), window=self.msg_container, anchor="nw")

        self.msg_container.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfig(self._msg_window_id, width=e.width-16))
        self.canvas.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(int(-1*(e.delta/120)),"units"))

        # Alıntı bandı
        self.reply_bar = tk.Frame(cp, bg=t("BG_INPUT"), height=32)
        self.reply_label= tk.Label(self.reply_bar, text="", fg=t("CLR_SUBTEXT"),
                                   bg=t("BG_INPUT"), font=self.font_small)
        self.reply_label.pack(side="left", padx=10)
        self._btn(self.reply_bar,"✕",self._clear_reply,bg=t("BG_INPUT"),font=self.font_small).pack(side="right",padx=6)

        # Giriş çubuğu
        self._build_input_bar(cp)

    def _build_input_bar(self, parent):
        ib = tk.Frame(parent, bg=t("BG_PANEL"), height=54)
        ib.grid(row=3, column=0, sticky="ew"); ib.grid_propagate(False)
        ib.columnconfigure(2, weight=1)

        # Emoji butonu
        el = tk.Label(ib, text="😊", bg=t("BG_PANEL"), font=("Segoe UI",16), cursor="hand2")
        el.grid(row=0, column=0, padx=(10,2), pady=10)
        el.bind("<Button-1>", self._toggle_emoji)

        # Dosya butonu
        fl = tk.Label(ib, text="📎", bg=t("BG_PANEL"), font=("Segoe UI",16), cursor="hand2")
        fl.grid(row=0, column=1, padx=2, pady=10)
        fl.bind("<Button-1>", lambda e: self._send_file())

        self.msg_ent = tk.Entry(ib, bg=t("BG_INPUT"), fg=t("CLR_TEXT"),
                                insertbackground=t("CLR_TEXT"), relief="flat",
                                font=self.font_body)
        self.msg_ent.grid(row=0, column=2, sticky="ew", ipady=8, pady=10, padx=6)
        self.msg_ent.bind("<Return>",    lambda e: self._send_message())
        self.msg_ent.bind("<KeyRelease>",self._on_key_release)

        self._btn(ib,"➤",self._send_message, bg=t("CLR_GREEN"),
                  font=("Segoe UI",12,"bold")).grid(row=0, column=3, padx=(0,10), pady=10, ipady=4)
        self.msg_ent.focus_set()

    # ════════════════════════════════════════════════════════
    #  ODA DEĞİŞTİRME
    # ════════════════════════════════════════════════════════
    def _change_room(self, event=None):
        if not self.room_listbox: return
        sel = self.room_listbox.curselection()
        if not sel: return
        raw = self.room_listbox.get(sel[0]).strip()
        # " # genel" veya " 🔒 özel" formatını parse et
        room_name = raw.lstrip("🔒# ").strip()
        if room_name == self.current_room: return
        # Şifreli oda kontrolü
        rooms = {n:p for n,p in self.db.get_rooms()}
        if rooms.get(room_name):
            pw = simpledialog.askstring("Şifre", f"#{room_name} odası şifreli:", show="●", parent=self.root)
            if not self.db.check_room_pw(room_name, pw):
                messagebox.showerror("Hata","Yanlış şifre!"); return
        self.current_room = room_name
        if self.room_title_lbl:
            self.room_title_lbl.config(text=f"# {room_name}")
        if self.msg_container:
            for w in self.msg_container.winfo_children(): w.destroy()
        self.bubble_map.clear()
        self.reaction_frames.clear()
        self._load_history()

    def _add_room(self):
        pop = tk.Toplevel(self.root)
        pop.title("Yeni Oda"); pop.configure(bg=t("BG_MAIN")); pop.geometry("300x180")
        tk.Label(pop, text="Oda Adı:", fg=t("CLR_TEXT"), bg=t("BG_MAIN")).pack(pady=(12,2))
        name_e = self._entry(pop,width=26); name_e.pack()
        tk.Label(pop, text="Şifre (boş bırak=açık):", fg=t("CLR_SUBTEXT"), bg=t("BG_MAIN"), font=self.font_small).pack(pady=(8,2))
        pw_e = self._entry(pop,show="●",width=26); pw_e.pack()
        def _create():
            n = name_e.get().strip(); p = pw_e.get()
            if not n: return
            self.db.add_room(n, p if p else None, self.nickname)
            icon = "🔒" if p else "#"
            if self.room_listbox: self.room_listbox.insert("end", f" {icon} {n}")
            pop.destroy()
        self._btn(pop,"Oluştur",_create,bg=t("CLR_GREEN")).pack(pady=12)

    # ════════════════════════════════════════════════════════
    #  MESAJ GÖNDERME
    # ════════════════════════════════════════════════════════
    def _send_message(self):
        if not self.msg_ent or not self.is_connected: return
        msg = self.msg_ent.get().strip()
        if not msg: return
        full = msg
        reply_id = self.reply_to_id
        if reply_id:
            row = self.db.get_msg(reply_id)
            if row:
                full = f"[↩ {row[1]}: {row[2][:30]}…] {msg}"
        packet = f"ROOM_MSG|{self.current_room}|{full}"
        self._send_packet(packet)
        mid = self.db.save_msg(self.nickname, full, self.current_room, reply_id)
        self._add_bubble(self.nickname, full, is_self=True, msg_id=mid)
        self.msg_ent.delete(0,"end")
        self._clear_reply()

    def _send_packet(self, text):
        if not self.client or not self.cipher: return
        try:
            data = self.cipher.encrypt(text.encode())
            self.client.sendall(struct.pack(">I", len(data)) + data)
        except Exception: pass

    def _on_key_release(self, event=None):
        if event and event.keysym not in ("Return","Escape"):
            self._send_packet(f"TYPING|{self.current_room}")

    # ── Dosya gönderme ────────────────────────────────────
    def _send_file(self):
        path = filedialog.askopenfilename(
            title="Dosya Seç",
            filetypes=[("Tüm Dosyalar","*.*"),("Resimler","*.png *.jpg *.jpeg *.gif"),
                       ("Belgeler","*.pdf *.txt *.docx")])
        if not path: return
        size = os.path.getsize(path)
        if size > MAX_FILE_MB * 1024 * 1024:
            messagebox.showwarning("Hata", f"Dosya {MAX_FILE_MB} MB'dan büyük olamaz!"); return
        with open(path,"rb") as f:
            data = f.read()
        b64 = base64.b64encode(data).decode()
        fname = os.path.basename(path)
        packet = f"FILE|{self.current_room}|{self.nickname}|{fname}|{b64}"
        self._send_packet(packet)
        self._add_file_bubble(self.nickname, fname, data, is_self=True)

    # ════════════════════════════════════════════════════════
    #  MESAJ BALONLARI
    # ════════════════════════════════════════════════════════
    def _add_bubble(self, sender, content, is_self=False, is_dm=False, msg_id=None, ts=None):
        if not self.msg_container: return
        ts = ts or short_ts()
        is_me = is_self or (sender == self.nickname)

        row = tk.Frame(self.msg_container, bg=t("BG_MAIN"))
        row.pack(fill="x", pady=2, padx=6)

        if is_dm:       bg = "#1a3a5c" if is_me else "#2a1a5c"
        elif is_me:     bg = t("BG_BUBBLE_ME")
        else:           bg = t("BG_BUBBLE_OTHER")

        side = "right" if is_me else "left"

        # Avatar (başkaları için)
        if not is_me:
            av_color = user_color(sender)
            av = tk.Label(row, text=initials(sender), bg=av_color,
                          fg="white", font=self.font_small, width=3, height=1)
            av.pack(side="left", padx=(2,4), anchor="n", pady=6)
            av.bind("<Button-1>", lambda e, n=sender: self._show_user_profile(n))

        bubble = tk.Frame(row, bg=bg, padx=10, pady=6)
        bubble.pack(side=side, anchor="n")

        if not is_me:
            status = self.user_statuses.get(sender, "")
            hdr_txt = f"{sender}  {status}"
            tk.Label(bubble, text=hdr_txt, fg=user_color(sender),
                     bg=bg, font=("Segoe UI",8,"bold")).pack(anchor="w")

        tk.Label(bubble, text=content, bg=bg, fg=t("CLR_TEXT"),
                 font=self.font_body, wraplength=380, justify="left").pack(anchor="w")

        # Alt çizgi: saat + okundu + düzenle/sil butonları
        footer = tk.Frame(bubble, bg=bg)
        footer.pack(fill="x", anchor="e")
        tk.Label(footer, text=ts, bg=bg, fg=t("CLR_SUBTEXT"), font=self.font_small).pack(side="left")

        if msg_id:
            read_lbl = tk.Label(footer, text="✓", bg=bg, fg=t("CLR_SUBTEXT"), font=self.font_small)
            read_lbl.pack(side="left", padx=2)
            if msg_id not in self.bubble_map:
                self.bubble_map[msg_id] = {"row":row,"footer":footer,"read_lbl":read_lbl,"bg":bg}

        # Sağ tık menüsü
        def show_ctx(e, _sender=sender, _mid=msg_id, _content=content, _is_me=is_me, _bubble=bubble):
            menu = tk.Menu(self.root, tearoff=0, bg=t("BG_PANEL"), fg=t("CLR_TEXT"))
            menu.add_command(label="↩ Alıntıla", command=lambda: self._set_reply(_mid, _sender, _content))
            menu.add_command(label="📋 Kopyala", command=lambda: self._copy_text(_content))
            if _mid:
                menu.add_separator()
                menu.add_command(label="😊 Tepki Ekle", command=lambda: self._open_reaction_picker(_mid))
            if _is_me and _mid:
                menu.add_separator()
                menu.add_command(label="✏️ Düzenle", command=lambda: self._edit_msg(_mid, _content))
                menu.add_command(label="🗑 Sil",    command=lambda: self._delete_msg(_mid))
            menu.tk_popup(e.x_root, e.y_root)
        bubble.bind("<Button-3>", show_ctx)
        for child in bubble.winfo_children():
            child.bind("<Button-3>", show_ctx)

        # Tepki alanı
        if msg_id:
            rf = tk.Frame(row, bg=t("BG_MAIN"))
            rf.pack(side=side, anchor="n", padx=(0,4))
            self.reaction_frames[msg_id] = rf
            self._render_reactions(msg_id)

        if msg_id:
            self.bubble_map[msg_id] = self.bubble_map.get(msg_id, {})
            self.bubble_map[msg_id]["row"] = row

        self._scroll_bottom()

    def _add_file_bubble(self, sender, fname, data, is_self=False):
        if not self.msg_container: return
        is_me = is_self or (sender==self.nickname)
        bg = t("BG_BUBBLE_ME") if is_me else t("BG_BUBBLE_OTHER")
        side = "right" if is_me else "left"
        row = tk.Frame(self.msg_container, bg=t("BG_MAIN"))
        row.pack(fill="x", pady=2, padx=6)
        bubble = tk.Frame(row, bg=bg, padx=10, pady=6)
        bubble.pack(side=side, anchor="n")
        if not is_me:
            tk.Label(bubble, text=sender, fg=user_color(sender), bg=bg,
                     font=("Segoe UI",8,"bold")).pack(anchor="w")
        tk.Label(bubble, text=f"📎 {fname}", bg=bg, fg=t("CLR_TEXT"),
                 font=self.font_body).pack(anchor="w")
        ext = fname.lower().rsplit(".",1)[-1]
        if ext in ("png","jpg","jpeg","gif","bmp"):
            try:
                import tkinter.font as tkfont
                from PIL import Image, ImageTk
                img = Image.open(io.BytesIO(data))
                img.thumbnail((300,200))
                photo = ImageTk.PhotoImage(img)
                lbl = tk.Label(bubble, image=photo, bg=bg)
                lbl.image = photo
                lbl.pack()
            except Exception:
                pass

        def _save():
            sp = filedialog.asksaveasfilename(initialfile=fname)
            if sp:
                with open(sp,"wb") as f: f.write(data)
                messagebox.showinfo("Kaydedildi", sp)

        self._btn(bubble,"💾 Kaydet",_save,bg=t("CLR_GREEN"),font=self.font_small).pack(anchor="w",pady=4)
        self._scroll_bottom()

    def _add_file_from_packet(self, dec):
        _, room, sender, fname, b64 = dec.split("|",4)
        if room != self.current_room: return
        data = base64.b64decode(b64.encode())
        self._add_file_bubble(sender, fname, data)
        self._notify(f"{sender} dosya gönderdi: {fname}")

    def _sys_label(self, text):
        if not self.msg_container: return
        row = tk.Frame(self.msg_container, bg=t("BG_MAIN"))
        row.pack(fill="x", pady=4)
        fr = tk.Frame(row, bg=t("BG_PANEL"), padx=12, pady=3)
        fr.pack()
        tk.Label(fr, text=text, fg=t("CLR_SUBTEXT"), bg=t("BG_PANEL"),
                 font=("Segoe UI",8,"italic")).pack()
        self._scroll_bottom()

    def _add_date_div(self, ds):
        if not self.msg_container: return
        row = tk.Frame(self.msg_container, bg=t("BG_MAIN"))
        row.pack(fill="x", pady=6)
        tk.Frame(row,bg=t("BG_PANEL"),height=1).pack(fill="x",side="left",expand=True,padx=10)
        tk.Label(row,text=ds,fg=t("CLR_SUBTEXT"),bg=t("BG_MAIN"),font=self.font_small).pack(side="left",padx=6)
        tk.Frame(row,bg=t("BG_PANEL"),height=1).pack(fill="x",side="left",expand=True,padx=10)

    def _scroll_bottom(self):
        if self.canvas:
            self.root.update_idletasks()
            self.canvas.yview_moveto(1.0)

    # ── Tepkiler ──────────────────────────────────────────
    def _open_reaction_picker(self, msg_id):
        pop = tk.Toplevel(self.root)
        pop.overrideredirect(True)
        pop.configure(bg=t("BG_PANEL"))
        for i, em in enumerate(REACTION_EMOJIS):
            b = tk.Label(pop, text=em, bg=t("BG_PANEL"), font=("Segoe UI",16), cursor="hand2", padx=4)
            b.grid(row=0, column=i, padx=2, pady=4)
            b.bind("<Button-1>", lambda e, emoji=em: [
                self._send_packet(f"REACTION|{msg_id}|{emoji}"),
                self.db.add_reaction(msg_id, emoji, self.nickname),
                self._update_reaction_ui(msg_id, emoji, self.nickname),
                pop.destroy()])
        pop.geometry(f"+{self.root.winfo_pointerx()}+{self.root.winfo_pointery()-50}")
        pop.focus_set()
        pop.bind("<FocusOut>", lambda e: pop.destroy())

    def _render_reactions(self, msg_id):
        rf = self.reaction_frames.get(msg_id)
        if not rf: return
        for w in rf.winfo_children(): w.destroy()
        for emoji, count in self.db.get_reactions(msg_id):
            b = tk.Label(rf, text=f"{emoji}{count}", bg=t("BG_PANEL"), fg=t("CLR_TEXT"),
                         font=self.font_small, padx=4, pady=1, cursor="hand2",
                         relief="flat", bd=1)
            b.pack(side="left", padx=1)
            b.bind("<Button-1>", lambda e, _mid=msg_id, _em=emoji: [
                self._send_packet(f"REACTION|{_mid}|{_em}"),
                self.db.add_reaction(_mid, _em, self.nickname),
                self._update_reaction_ui(_mid, _em, self.nickname)])

    def _update_reaction_ui(self, msg_id, emoji, user):
        self._render_reactions(msg_id)

    def _update_read_ui(self, msg_id, user):
        info = self.bubble_map.get(msg_id)
        if info and "read_lbl" in info:
            info["read_lbl"].config(text="✓✓", fg=t("CLR_GREEN"))

    def _apply_edit_ui(self, msg_id, new_content):
        """Başka kullanıcının düzenlediği mesajı balonda güncelle."""
        info = self.bubble_map.get(msg_id)
        if not info: return
        row = info.get("row")
        if not row or not row.winfo_exists(): return
        # İçerik etiketi balonun 2. çocuğu (0: gönderen adı, 1: içerik veya sadece 0: içerik)
        bubble = None
        for child in row.winfo_children():
            if isinstance(child, tk.Frame) and child != info.get("footer"):
                bubble = child; break
        if not bubble: return
        for lbl in bubble.winfo_children():
            if isinstance(lbl, tk.Label) and lbl.cget("wraplength") == 380:
                lbl.config(text=new_content + "  *(düzenlendi)*")
                break

    def _apply_delete_ui(self, msg_id):
        """Başka kullanıcının sildiği mesajı balonda göster."""
        self._apply_edit_ui(msg_id, "[Mesaj silindi]")

    # ── Alıntı ──────────────────────────────────────────
    def _set_reply(self, msg_id, sender, content):
        if not msg_id: return
        self.reply_to_id  = msg_id
        self.reply_to_txt = content
        self.reply_bar.grid(row=2, column=0, sticky="ew")
        self.reply_label.config(text=f"↩ {sender}: {content[:50]}")
        if self.msg_ent: self.msg_ent.focus_set()

    def _clear_reply(self):
        self.reply_to_id  = None
        self.reply_to_txt = None
        self.reply_bar.grid_remove()

    # ── Mesaj düzenle / sil ──────────────────────────────
    def _edit_msg(self, msg_id, old_content):
        new = simpledialog.askstring("Düzenle","Yeni içerik:",initialvalue=old_content,parent=self.root)
        if new and new.strip():
            new = new.strip()
            self.db.edit_msg(msg_id, new)
            self._send_packet(f"EDIT_MSG|{msg_id}|{new}")
            self._sys_label(f"✏️ Mesaj düzenlendi (ID:{msg_id})")

    def _delete_msg(self, msg_id):
        if messagebox.askyesno("Sil","Bu mesajı silmek istiyor musunuz?"):
            self.db.delete_msg(msg_id)
            self._send_packet(f"DEL_MSG|{msg_id}")
            self._sys_label(f"🗑 Mesaj silindi (ID:{msg_id})")

    def _copy_text(self, text):
        self.root.clipboard_clear()
        self.root.clipboard_append(text)

    # ── Yazıyor göstergesi ──────────────────────────────
    def _show_typing(self, nick):
        self.typing_var.set(f"{nick} yazıyor…")
        key = f"_typing_{nick}"
        if hasattr(self, key) and getattr(self, key):
            try: self.root.after_cancel(getattr(self, key))
            except Exception: pass
        setattr(self, key, self.root.after(3000, lambda: self.typing_var.set("")))

    # ── Bildirim ────────────────────────────────────────
    def _notify(self, text):
        self.unread += 1
        self.root.title(f"WEBBİ PRO v3 ({self.unread}) — {self.nickname}")
        if self.notif_sound.get(): play_beep()
        if self.notif_flash.get(): flash_taskbar(self.root)

    # ════════════════════════════════════════════════════════
    #  GEÇMİŞ YÜKLEME
    # ════════════════════════════════════════════════════════
    def _load_history(self):
        rows = self.db.get_recent(self.current_room)
        if not rows:
            self._sys_label("Henüz mesaj yok. İlk mesajı gönder! 👋"); return
        self._sys_label(f"── Son {len(rows)} mesaj ──")
        last_date = None
        for mid, sender, content, ts_str, reply_to, edited, deleted in rows:
            try: dt = datetime.strptime(ts_str,"%Y-%m-%d %H:%M:%S")
            except: dt = datetime.now()
            dd = fmt_date(dt)
            if dd != last_date:
                self._add_date_div(dd); last_date = dd
            label = content
            if edited and not deleted: label += "  *(düzenlendi)*"
            is_me = (sender==self.nickname)
            self._add_bubble(sender, label, is_self=is_me, ts=fmt_time(dt), msg_id=mid)

    # ════════════════════════════════════════════════════════
    #  EMOJİ SEÇİCİ
    # ════════════════════════════════════════════════════════
    def _toggle_emoji(self, event=None):
        if hasattr(self,"_ep") and self._ep and self._ep.winfo_exists():
            self._ep.destroy(); return
        pop = tk.Toplevel(self.root); pop.overrideredirect(True)
        pop.configure(bg=t("BG_PANEL")); self._ep = pop
        cols = 8
        for i, em in enumerate(EMOJI_LIST):
            b = tk.Label(pop, text=em, bg=t("BG_PANEL"), font=("Segoe UI",15),
                         cursor="hand2", padx=3, pady=2)
            b.grid(row=i//cols, column=i%cols, padx=2, pady=2)
            b.bind("<Button-1>", lambda e, emoji=em: [
                self.msg_ent.insert("end",emoji), pop.destroy(), self.msg_ent.focus_set()])
        self.root.update_idletasks()
        x = self.msg_ent.winfo_rootx()
        y = self.msg_ent.winfo_rooty() - pop.winfo_reqheight() - 10
        pop.geometry(f"+{x}+{y}")
        pop.focus_set()
        pop.bind("<FocusOut>", lambda e: pop.destroy())

    # ════════════════════════════════════════════════════════
    #  DM
    # ════════════════════════════════════════════════════════
    def _open_dm(self, event=None):
        if not self.user_listbox: return
        sel = self.user_listbox.curselection()
        if not sel: return
        raw   = self.user_listbox.get(sel[0])
        target= raw.lstrip("👑🟢🔵🔴⚫🟡 ")
        if target == self.nickname:
            messagebox.showinfo("DM","Kendinize DM gönderemezsiniz."); return
        content = simpledialog.askstring("Özel Mesaj",
                                         f"{target} kullanıcısına özel mesaj:", parent=self.root)
        if content and content.strip():
            self._send_packet(f"DM|{target}|{content.strip()}")
            self._add_bubble(self.nickname, f"(Özel → {target}) {content.strip()}", is_self=True, is_dm=True)

    # ════════════════════════════════════════════════════════
    #  PROFİL
    # ════════════════════════════════════════════════════════
    def _open_profile(self):
        if self.profile_win and self.profile_win.winfo_exists():
            self.profile_win.lift(); return
        self.profile_win = win = tk.Toplevel(self.root)
        win.title("Profil"); win.geometry("340x420"); win.configure(bg=t("BG_MAIN"))

        av_frame = tk.Frame(win, bg=user_color(self.nickname), width=80, height=80)
        av_frame.pack(pady=20); av_frame.pack_propagate(False)
        tk.Label(av_frame, text=initials(self.nickname), bg=user_color(self.nickname),
                 fg="white", font=("Segoe UI",22,"bold")).place(relx=0.5,rely=0.5,anchor="center")

        self._btn(win,"🎨 Avatar Rengi Değiştir", self._change_avatar_color,
                  bg=t("BG_PANEL"), font=self.font_small).pack(pady=4)

        tk.Label(win, text=self.nickname, fg=t("CLR_ACCENT"), bg=t("BG_MAIN"),
                 font=("Segoe UI",16,"bold")).pack()

        info = self.db.get_user_info(self.nickname)
        if info:
            tk.Label(win, text=f"Kayıt: {info[4][:10] if info[4] else '-'}",
                     fg=t("CLR_SUBTEXT"), bg=t("BG_MAIN"), font=self.font_small).pack(pady=2)

        # Durum seçimi
        tk.Label(win, text="Durum:", fg=t("CLR_TEXT"), bg=t("BG_MAIN"), font=self.font_bold).pack(pady=(16,4))
        status_var = tk.StringVar(value=self.db.get_status(self.nickname))
        for s in STATUS_OPTIONS:
            rb = tk.Radiobutton(win, text=s, variable=status_var, value=s,
                                fg=t("CLR_TEXT"), bg=t("BG_MAIN"), selectcolor=t("BG_PANEL"),
                                font=self.font_body, activebackground=t("BG_MAIN"))
            rb.pack(anchor="w", padx=40)

        def _save_status():
            st = status_var.get()
            self.db.set_status(self.nickname, st)
            self.user_statuses[self.nickname] = st
            self._send_packet(f"STATUS|{st}")
            win.destroy()

        self._btn(win,"💾 Kaydet", _save_status, bg=t("CLR_GREEN")).pack(pady=16)

    def _change_avatar_color(self):
        color = colorchooser.askcolor(title="Avatar Rengi", parent=self.profile_win)
        if color[1]:
            self.db.set_avatar_color(self.nickname, color[1])
            messagebox.showinfo("Kaydedildi","Avatar rengi güncellendi.")

    def _show_user_profile(self, name):
        info = self.db.get_user_info(name)
        if not info: return
        pop = tk.Toplevel(self.root)
        pop.title(f"Profil: {name}"); pop.geometry("280x220"); pop.configure(bg=t("BG_MAIN"))
        av_c = info[3] or user_color(name)
        af = tk.Frame(pop, bg=av_c, width=60, height=60)
        af.pack(pady=16); af.pack_propagate(False)
        tk.Label(af, text=initials(name), bg=av_c, fg="white",
                 font=("Segoe UI",18,"bold")).place(relx=0.5,rely=0.5,anchor="center")
        tk.Label(pop, text=name, fg=t("CLR_ACCENT"), bg=t("BG_MAIN"),
                 font=("Segoe UI",13,"bold")).pack()
        tk.Label(pop, text=info[2] or "🟢 Müsait", fg=t("CLR_TEXT"),
                 bg=t("BG_MAIN"), font=self.font_body).pack(pady=4)
        tk.Label(pop, text=f"Kayıt: {info[4][:10] if info[4] else '-'}",
                 fg=t("CLR_SUBTEXT"), bg=t("BG_MAIN"), font=self.font_small).pack()
        self._btn(pop, "💬 DM Gönder",
                  lambda: [pop.destroy(), self._open_dm_to(name)],
                  bg=t("CLR_GREEN")).pack(pady=12)

    def _open_dm_to(self, target):
        content = simpledialog.askstring("Özel Mesaj",
                                         f"{target} kullanıcısına özel mesaj:", parent=self.root)
        if content and content.strip():
            self._send_packet(f"DM|{target}|{content.strip()}")
            self._add_bubble(self.nickname, f"(Özel → {target}) {content.strip()}", is_self=True, is_dm=True)

    # ════════════════════════════════════════════════════════
    #  ARAMA
    # ════════════════════════════════════════════════════════
    def _open_search(self):
        if self.search_win and self.search_win.winfo_exists():
            self.search_win.lift(); return
        self.search_win = win = tk.Toplevel(self.root)
        win.title("Mesaj Ara"); win.geometry("520x540"); win.configure(bg=t("BG_MAIN"))
        tk.Label(win, text="🔍 Mesaj Ara", fg=t("CLR_TEXT"), bg=t("BG_MAIN"),
                 font=self.font_header).pack(pady=10)
        sf = tk.Frame(win, bg=t("BG_MAIN"))
        sf.pack(fill="x", padx=16)
        self._sch_ent = self._entry(sf, width=38); self._sch_ent.pack(side="left", fill="x", expand=True)
        self._btn(sf,"Ara",self._do_search,bg=t("CLR_GREEN")).pack(side="left",padx=6)
        self._sch_ent.bind("<Return>", lambda e: self._do_search())
        self._sch_res = tk.Text(win, bg=t("BG_PANEL"), fg=t("CLR_TEXT"), font=self.font_body,
                                relief="flat", state="disabled", wrap="word", height=20)
        self._sch_res.pack(fill="both", expand=True, padx=16, pady=12)

    def _do_search(self):
        kw = self._sch_ent.get().strip()
        if not kw: return
        rows = self.db.search(kw, self.current_room)
        self._sch_res.config(state="normal"); self._sch_res.delete("1.0","end")
        if not rows: self._sch_res.insert("end","Sonuç bulunamadı.")
        else:
            for mid, sender, content, ts_str in rows:
                self._sch_res.insert("end", f"[{ts_str[:16]}]  {sender}\n  {content}\n\n")
        self._sch_res.config(state="disabled")

    # ════════════════════════════════════════════════════════
    #  AYARLAR / TEMA
    # ════════════════════════════════════════════════════════
    def _open_settings(self):
        win = tk.Toplevel(self.root)
        win.title("Ayarlar & Tema"); win.geometry("380x480"); win.configure(bg=t("BG_MAIN"))
        tk.Label(win, text="🎨 Tema", fg=t("CLR_TEXT"), bg=t("BG_MAIN"),
                 font=self.font_header).pack(pady=(16,8))
        for theme_name in THEMES:
            rb = tk.Radiobutton(win, text=theme_name, variable=self.theme_var, value=theme_name,
                                fg=t("CLR_TEXT"), bg=t("BG_MAIN"), selectcolor=t("BG_PANEL"),
                                font=self.font_body, activebackground=t("BG_MAIN"))
            rb.pack(anchor="w", padx=40, pady=2)

        tk.Label(win, text="📏 Yazı Boyutu", fg=t("CLR_TEXT"), bg=t("BG_MAIN"),
                 font=self.font_bold).pack(pady=(20,4))
        sz_frame = tk.Frame(win, bg=t("BG_MAIN"))
        sz_frame.pack()
        for sz in [8, 9, 10, 11, 12, 14]:
            tk.Radiobutton(sz_frame, text=str(sz), variable=self.font_size_var, value=sz,
                           fg=t("CLR_TEXT"), bg=t("BG_MAIN"), selectcolor=t("BG_PANEL"),
                           font=self.font_body, activebackground=t("BG_MAIN")).pack(side="left", padx=6)

        tk.Label(win, text="🔔 Bildirimler", fg=t("CLR_TEXT"), bg=t("BG_MAIN"),
                 font=self.font_bold).pack(pady=(20,4))
        tk.Checkbutton(win, text="Ses bildirimi", variable=self.notif_sound,
                       fg=t("CLR_TEXT"), bg=t("BG_MAIN"), selectcolor=t("BG_PANEL"),
                       font=self.font_body, activebackground=t("BG_MAIN")).pack(anchor="w", padx=40)
        tk.Checkbutton(win, text="Görev çubuğu yanıp sönme", variable=self.notif_flash,
                       fg=t("CLR_TEXT"), bg=t("BG_MAIN"), selectcolor=t("BG_PANEL"),
                       font=self.font_body, activebackground=t("BG_MAIN")).pack(anchor="w", padx=40)

        def _apply():
            self._apply_theme(self.theme_var.get())
            self._setup_fonts()
            messagebox.showinfo("Tema", "Değişiklikler bir sonraki başlatmada tam olarak uygulanır.")
            win.destroy()

        self._btn(win, "✅ Uygula", _apply, bg=t("CLR_GREEN")).pack(pady=20)

    # ════════════════════════════════════════════════════════
    #  YÖNETİM PANELİ
    # ════════════════════════════════════════════════════════
    def _open_admin(self):
        if self.admin_win and self.admin_win.winfo_exists():
            self.admin_win.lift(); return
        self.admin_win = win = tk.Toplevel(self.root)
        win.title("⚙ Yönetim Paneli"); win.geometry("560x700"); win.configure(bg=t("BG_MAIN"))

        nb = ttk.Notebook(win)
        nb.pack(fill="both", expand=True, padx=10, pady=10)

        # ── Sekme 1: Kullanıcılar
        f_users = tk.Frame(nb, bg=t("BG_MAIN")); nb.add(f_users, text=" 👥 Kullanıcılar ")
        self._build_admin_users_tab(f_users)

        # ── Sekme 2: Banlar
        f_bans = tk.Frame(nb, bg=t("BG_MAIN")); nb.add(f_bans, text=" 🔇 Banlar ")
        self._build_admin_bans_tab(f_bans)

        # ── Sekme 3: Araçlar
        f_tools = tk.Frame(nb, bg=t("BG_MAIN")); nb.add(f_tools, text=" 🛠 Araçlar ")
        self._build_admin_tools_tab(f_tools)

        # ── Sekme 4: İstatistik
        f_stats = tk.Frame(nb, bg=t("BG_MAIN")); nb.add(f_stats, text=" 📊 İstatistik ")
        self._build_admin_stats_tab(f_stats)

        self._update_admin_ui()

    def _build_admin_users_tab(self, parent):
        style = ttk.Style()
        style.configure("Dark.Treeview", background=t("BG_PANEL"), foreground=t("CLR_TEXT"),
                        fieldbackground=t("BG_PANEL"), rowheight=24)
        style.configure("Dark.Treeview.Heading", background=t("BG_HEADER"), foreground=t("CLR_SUBTEXT"))

        tk.Label(parent, text="AKTİF KULLANICILAR", fg=t("CLR_SUBTEXT"),
                 bg=t("BG_MAIN"), font=self.font_small).pack(anchor="w", padx=10, pady=(10,2))
        self.adm_user_tree = ttk.Treeview(parent, columns=("name","ip","status"),
                                           show="headings", height=8, style="Dark.Treeview")
        for col,w,txt in [("name",150,"İsim"),("ip",140,"IP"),("status",120,"Durum")]:
            self.adm_user_tree.heading(col,text=txt); self.adm_user_tree.column(col,width=w)
        self.adm_user_tree.pack(padx=10, pady=4, fill="x")

        bf = tk.Frame(parent, bg=t("BG_MAIN")); bf.pack(fill="x", padx=10, pady=4)
        self._btn(bf,"🔇 Sustur (Ban)",    self._ban_sel,     bg=CLR_DANGER).pack(side="left",fill="x",expand=True,padx=2)
        self._btn(bf,"⏱ Geçici Ban",      self._temp_ban_sel, bg="#cc6600").pack(side="left",fill="x",expand=True,padx=2)
        self._btn(bf,"❌ Kick",            self._kick_sel,    bg="#884400").pack(side="left",fill="x",expand=True,padx=2)

    def _build_admin_bans_tab(self, parent):
        tk.Label(parent, text="BANLI IP'LER", fg=t("CLR_SUBTEXT"),
                 bg=t("BG_MAIN"), font=self.font_small).pack(anchor="w", padx=10, pady=(10,2))
        self.adm_ban_tree = ttk.Treeview(parent, columns=("name","ip","ts","until"),
                                          show="headings", height=8, style="Dark.Treeview")
        for col,w,txt in [("name",120,"İsim"),("ip",120,"IP"),("ts",90,"Tarih"),("until",90,"Bitiş")]:
            self.adm_ban_tree.heading(col,text=txt); self.adm_ban_tree.column(col,width=w)
        self.adm_ban_tree.pack(padx=10, pady=4, fill="x")
        bf2 = tk.Frame(parent, bg=t("BG_MAIN")); bf2.pack(fill="x", padx=10, pady=4)
        self._btn(bf2,"✅ Ban Kaldır",      self._unban_sel,   bg=t("CLR_GREEN")).pack(side="left",fill="x",expand=True,padx=2)
        self._btn(bf2,"🗑 Tümünü Temizle", self._clear_bans,  bg=t("BG_PANEL")).pack(side="left",fill="x",expand=True,padx=2)

    def _build_admin_tools_tab(self, parent):
        # Hoş geldin mesajı
        tk.Label(parent, text="Hoş Geldin Mesajı:", fg=t("CLR_TEXT"),
                 bg=t("BG_MAIN"), font=self.font_bold).pack(anchor="w", padx=16, pady=(16,4))
        tk.Checkbutton(parent, text="Etkin", variable=self.welcome_enabled,
                       fg=t("CLR_TEXT"), bg=t("BG_MAIN"), selectcolor=t("BG_PANEL"),
                       activebackground=t("BG_MAIN")).pack(anchor="w", padx=24)
        hm_ent = self._entry(parent, width=50); hm_ent.pack(padx=16, pady=4)
        hm_ent.insert(0, self.hoş_geldin_msg.get())
        def _save_hm(): self.hoş_geldin_msg.set(hm_ent.get())
        self._btn(parent,"💾 Kaydet",_save_hm,bg=t("CLR_GREEN"),font=self.font_small).pack(anchor="w",padx=16)

        tk.Frame(parent, bg=t("BG_PANEL"), height=1).pack(fill="x", padx=16, pady=12)

        # Araç butonları
        self._btn(parent,"📢 Genel Duyuru",  self._send_announcement, bg="#34B7F1",fg="black").pack(fill="x",padx=16,pady=3)
        self._btn(parent,"🧹 Sohbeti Temizle",self._clear_chat,        bg=t("BG_PANEL")).pack(fill="x",padx=16,pady=3)
        self._btn(parent,"📥 CSV Dışa Aktar", self._export_csv,        bg=t("BG_PANEL")).pack(fill="x",padx=16,pady=3)

    def _build_admin_stats_tab(self, parent):
        stats = self.db.stats(self.current_room)
        tk.Label(parent, text=f"Oda: #{self.current_room}", fg=t("CLR_ACCENT"),
                 bg=t("BG_MAIN"), font=self.font_header).pack(pady=(16,8))
        tk.Label(parent, text=f"Toplam Mesaj: {stats['total']}",
                 fg=t("CLR_TEXT"), bg=t("BG_MAIN"), font=self.font_bold).pack(pady=4)
        tk.Label(parent, text=f"Banlı IP: {stats['bans']}",
                 fg=t("CLR_TEXT"), bg=t("BG_MAIN"), font=self.font_bold).pack(pady=4)
        tk.Label(parent, text="En Aktif Kullanıcılar:", fg=t("CLR_SUBTEXT"),
                 bg=t("BG_MAIN"), font=self.font_small).pack(pady=(16,4))
        for nick, count in stats["top_users"]:
            tk.Label(parent, text=f"  {nick}: {count} mesaj",
                     fg=t("CLR_TEXT"), bg=t("BG_MAIN"), font=self.font_body).pack(anchor="w", padx=40)

    def _update_admin_ui(self):
        if not (self.admin_win and self.admin_win.winfo_exists()): return
        if hasattr(self,"adm_user_tree"):
            for i in self.adm_user_tree.get_children(): self.adm_user_tree.delete(i)
            self.adm_user_tree.insert("","end",values=(f"👑 {self.nickname}","localhost (sen)",
                                                        self.db.get_status(self.nickname)))
            for conn,(nick,ip) in list(self.server_clients.items()):
                st = self.db.get_status(nick)
                self.adm_user_tree.insert("","end",values=(nick,ip,st))
        if hasattr(self,"adm_ban_tree"):
            for i in self.adm_ban_tree.get_children(): self.adm_ban_tree.delete(i)
            for ip,name,ts,until in self.db.get_bans():
                self.banned_ips[ip]=name
                self.adm_ban_tree.insert("","end",values=(name,ip,ts[:16],until[:16] if until else "Süresiz"))

    def _ban_sel(self):
        sel = self.adm_user_tree.selection()
        if not sel: return
        name,ip,_ = self.adm_user_tree.item(sel[0])["values"]
        name = str(name).lstrip("👑 ")
        if name==self.nickname or ip=="localhost (sen)": return
        if messagebox.askyesno("Onay",f"'{name}' kalıcı ban?"):
            self.db.add_ban(ip,name)
            self.banned_ips[ip]=name
            self._broadcast_sys(f"🔇 {name} banlandı.")
            self._update_admin_ui()

    def _temp_ban_sel(self):
        sel = self.adm_user_tree.selection()
        if not sel: return
        name,ip,_ = self.adm_user_tree.item(sel[0])["values"]
        name = str(name).lstrip("👑 ")
        if name==self.nickname or ip=="localhost (sen)": return
        mins = simpledialog.askinteger("Geçici Ban","Kaç dakika?",minvalue=1,maxvalue=10080,parent=self.admin_win)
        if mins:
            self.db.add_ban(ip,name,mins)
            self.banned_ips[ip]=name
            self._broadcast_sys(f"⏱ {name} {mins} dakika susturuldu.")
            self._update_admin_ui()

    def _kick_sel(self):
        sel = self.adm_user_tree.selection()
        if not sel: return
        name,ip,_ = self.adm_user_tree.item(sel[0])["values"]
        name = str(name).lstrip("👑 ")
        if name==self.nickname or ip=="localhost (sen)": return
        if messagebox.askyesno("Onay",f"'{name}' odadan atılsın mı?"):
            c = self.client_conns.get(name)
            if c:
                try: self._send_to(c,"SYS_KICK:Yönetici tarafından atıldınız!"); c.close()
                except Exception: pass
            self._broadcast_sys(f"⛔ {name} atıldı.")

    def _unban_sel(self):
        sel = self.adm_ban_tree.selection()
        if not sel: return
        name,ip,_,__ = self.adm_ban_tree.item(sel[0])["values"]
        if messagebox.askyesno("Onay",f"'{name}' banı kaldırılsın mı?"):
            self.db.remove_ban(ip); self.banned_ips.pop(ip,None)
            self._update_admin_ui()

    def _clear_bans(self):
        if messagebox.askyesno("Onay","Tüm banlar kaldırılsın mı?"):
            self.db.clear_bans(); self.banned_ips.clear(); self._update_admin_ui()

    def _send_announcement(self):
        pop = tk.Toplevel(self.admin_win); pop.title("Duyuru")
        pop.configure(bg=t("BG_MAIN")); pop.geometry("380x140")
        # Sadece "text=" ekledik:
        tk.Label(pop, text="Duyuru metni:", fg=t("CLR_TEXT"), bg=t("BG_MAIN"), font=self.font_body).pack(pady=8)
        ent = self._entry(pop,width=46); ent.pack(padx=16)
        def _pub():
            txt=ent.get().strip()
            if txt: self._broadcast_sys(f"📢 [DUYURU] {txt}"); pop.destroy()
        self._btn(pop,"Yayınla",_pub,bg=t("CLR_GREEN")).pack(pady=10)
        ent.bind("<Return>",lambda e:_pub()); ent.focus_set()

    def _clear_chat(self):
        if not messagebox.askyesno("Onay","Ekran temizlensin mi? (DB korunur)"): return
        if self.msg_container:
            for w in self.msg_container.winfo_children(): w.destroy()
        self.bubble_map.clear(); self.reaction_frames.clear()
        self._broadcast_sys("🧹 Yönetici sohbeti temizledi.")

    def _export_csv(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".csv", filetypes=[("CSV","*.csv")],
            initialfile=f"webbi_{self.current_room}_{datetime.now().strftime('%Y%m%d')}.csv")
        if path:
            self.db.export_csv(self.current_room, path)
            messagebox.showinfo("Dışa Aktarıldı", path)

    # ════════════════════════════════════════════════════════
    #  KULLANICI LİSTESİ GÜNCELLEME
    # ════════════════════════════════════════════════════════
    def _refresh_user_list(self):
        if not self.user_listbox: return
        self.user_listbox.delete(0,"end")
        prefix = "👑" if self.is_admin else "🟢"
        self.user_listbox.insert("end", f"{prefix} {self.nickname}")
        for conn,(nick,ip) in list(self.server_clients.items()):
            st = self.user_statuses.get(nick,"")
            icon = "🔇" if ip in self.banned_ips else ("🔴" if "Rahatsız" in st else "🔵")
            self.user_listbox.insert("end", f"{icon} {nick}")
        count = 1 + len(self.server_clients)
        self.online_count_var.set(f"{count} çevrimiçi")

    # ════════════════════════════════════════════════════════
    #  ÇIKIŞ
    # ════════════════════════════════════════════════════════
    def _on_disconnect(self):
        self.is_connected = False
        if not self._alive: return
        self.status_var.set("Bağlantı kesildi")
        self._sys_label("⚠ Sunucuyla bağlantı kesildi.")
        try: self.client and self.client.close()
        except Exception: pass

    def _on_close(self):
        if self.is_connected:
            if not messagebox.askyesno("Çıkış","Çıkmak istiyor musunuz?"): return
        self._alive       = False
        self.is_connected = False
        for s in [self.client, self.server_sock]:
            try: s and s.close()
            except Exception: pass
        self.db.close()
        self.root.destroy()

    # ════════════════════════════════════════════════════════
    #  YARDIMCI FACTORY
    # ════════════════════════════════════════════════════════
    def _btn(self, parent, text, cmd, bg=None, fg=None, font=None, width=None):
        bg = bg or t("BG_PANEL"); fg = fg or t("CLR_TEXT")
        kw = dict(text=text, command=cmd, bg=bg, fg=fg, activebackground=bg,
                  activeforeground=fg, relief="flat", cursor="hand2", bd=0,
                  font=font or self.font_body, padx=8, pady=4)
        if width: kw["width"]=width
        return tk.Button(parent, **kw)

    # ChatDB'de upsert_user yoksa ekle
    def _ensure_upsert(self):
        if not hasattr(self.db,"upsert_user"):
            self.db.upsert_user = self.db.guest_login

# ─────────────────────────────────────────────────────────────
#  ChatDB'ye upsert_user ekle (uyumluluk)
# ─────────────────────────────────────────────────────────────
def _upsert_user(self, name):
    self.guest_login(name)
ChatDB.upsert_user = _upsert_user

# ─────────────────────────────────────────────────────────────
#  BAŞLATICI
# ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    root = tk.Tk()
    app  = WebbIPro(root)
    root.mainloop()
