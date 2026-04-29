"""
The Ordinary — Guess my Skin Type
HCI Experience Kiosk | Team: Chris & Sharo
1080 × 1920  |  9:16 portrait  |  Full HD
"""

import os, time, math, random, threading, json, io
import pygame
import numpy as np
import cv2
import qrcode

# ─────────────────────────────────────────────────────────
#  RESOLUTION  — Full HD portrait
# ─────────────────────────────────────────────────────────
W, H              = 1080, 1920
FPS               = 60
SCAN_SECS         = 5
NUM_READINGS      = 4
RESULT_SECS       = 30
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
IMG_DIR           = os.path.join(os.path.dirname(__file__), "images", "products")

# ─────────────────────────────────────────────────────────
#  COLOUR SYSTEM  — exact theordinary.com palette
# ─────────────────────────────────────────────────────────
WHITE   = (255, 255, 255)
BLACK   = (10,  10,  10)
GREY    = (102, 102, 102)
LGREY   = (180, 180, 180)
Xlgrey  = (220, 218, 215)
RULE    = (230, 228, 226)
BG      = (255, 255, 255)
PILL_BG = (240, 238, 235)
RED     = (200, 30,  30)
BTN_BG  = (10,  10,  10)
BTN_TXT = (255, 255, 255)

# ─────────────────────────────────────────────────────────
#  TYPOGRAPHY SCALE
# ─────────────────────────────────────────────────────────
def font(size, bold=False):
    for name in ["Helvetica Neue","Helvetica","Arial","Inter","Gill Sans","Verdana"]:
        try:
            f = pygame.font.SysFont(name, size, bold=bold)
            if f: return f
        except Exception:
            pass
    return pygame.font.SysFont("Arial", size, bold=bold)

# Pre-built scale (loaded after pygame.init)
F = {}

def init_fonts():
    global F
    F = {
        "xs":    font(28),
        "sm":    font(32),
        "base":  font(38),
        "md":    font(44),
        "lg":    font(54, bold=True),
        "xl":    font(72, bold=True),
        "xxl":   font(96, bold=True),
        "logo":  font(34, bold=True),
        "price": font(40, bold=True),
        "btn":   font(42, bold=True),
        "tag":   font(26),
    }

# ─────────────────────────────────────────────────────────
#  DRAW HELPERS
# ─────────────────────────────────────────────────────────
def txt(screen, fnt, text, x, y, color=BLACK, alpha=255, max_width=None):
    """Render antialiased text. Returns (w, h)."""
    if max_width:
        words = text.split()
        lines = []; cur = ""
        for w in words:
            test = (cur + " " + w).strip()
            if fnt.size(test)[0] > max_width:
                if cur: lines.append(cur)
                cur = w
            else:
                cur = test
        if cur: lines.append(cur)
        lh = fnt.get_linesize()
        for i, line in enumerate(lines):
            s = fnt.render(line, True, color)
            s.set_alpha(alpha)
            screen.blit(s, (x, y + i * lh))
        return max_width, len(lines) * lh
    s = fnt.render(text, True, color)
    s.set_alpha(alpha)
    screen.blit(s, (x, y))
    return s.get_width(), s.get_height()

def ctxt(screen, fnt, text, cy, color=BLACK, alpha=255):
    """Centered text."""
    s = fnt.render(text, True, color)
    s.set_alpha(alpha)
    screen.blit(s, (W // 2 - s.get_width() // 2, cy))
    return s.get_width(), s.get_height()

def rule(screen, y, x1=60, x2=None, color=RULE, t=1):
    pygame.draw.line(screen, color, (x1, y), (x2 or W - 60, y), t)

def fill_rect(screen, rect, color, radius=0):
    pygame.draw.rect(screen, color, rect, border_radius=radius)

def stroke_rect(screen, rect, color, t=1, radius=0):
    pygame.draw.rect(screen, color, rect, t, border_radius=radius)

def button(screen, fnt, label, cx, cy, w, h, bg=BTN_BG, fg=BTN_TXT, radius=4):
    r = pygame.Rect(cx - w // 2, cy - h // 2, w, h)
    fill_rect(screen, r, bg, radius=radius)
    s = fnt.render(label, True, fg)
    screen.blit(s, (r.x + (w - s.get_width()) // 2, r.y + (h - s.get_height()) // 2))
    return r

def top_bar(screen, subtitle=""):
    """The Ordinary brand bar — exactly like the website header."""
    fill_rect(screen, pygame.Rect(0, 0, W, 100), BLACK)
    rule(screen, 100, x1=0, x2=W, color=(30, 30, 30))
    ctxt(screen, F["logo"], "THE ORDINARY", 30, color=WHITE)
    if subtitle:
        ctxt(screen, F["xs"], subtitle, 70, color=LGREY)

def progress_dots(screen, current, total, y):
    """Dot indicators for multi-step flows."""
    dot_r = 8
    gap   = 28
    total_w = total * dot_r * 2 + (total - 1) * gap
    sx = W // 2 - total_w // 2
    for i in range(total):
        cx = sx + i * (dot_r * 2 + gap) + dot_r
        color = BLACK if i == current else Xlgrey
        pygame.draw.circle(screen, color, (cx, y), dot_r)

# ─────────────────────────────────────────────────────────
#  IMAGE + QR CACHE
# ─────────────────────────────────────────────────────────
_img_cache = {}
_qr_cache  = {}

def load_img(filename, w, h):
    key = (filename, w, h)
    if key in _img_cache:
        return _img_cache[key]
    path = os.path.join(IMG_DIR, filename)
    try:
        raw  = pygame.image.load(path).convert()
        sw, sh = raw.get_size()
        sq   = min(sw, sh)
        crop = pygame.Surface((sq, sq))
        crop.blit(raw, (-(sw - sq) // 2, -(sh - sq) // 2))
        # Use smoothscale for high quality
        scaled = pygame.transform.smoothscale(crop, (w, h))
        _img_cache[key] = scaled
        return scaled
    except Exception as e:
        print(f"[img] {filename}: {e}")
        ph = pygame.Surface((w, h))
        ph.fill(Xlgrey)
        _img_cache[key] = ph
        return ph

def make_qr(url, size=320):
    if url in _qr_cache:
        return _qr_cache[url]
    qr = qrcode.QRCode(version=2, box_size=8, border=3,
                       error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    surf = pygame.image.load(buf).convert()
    surf = pygame.transform.smoothscale(surf, (size, size))
    _qr_cache[url] = surf
    return surf

# ─────────────────────────────────────────────────────────
#  PRODUCT CATALOGUE
# ─────────────────────────────────────────────────────────
PRODUCTS = {
    "niacinamide": {
        "name":    "Niacinamide 10% + Zinc 1%",
        "price":   "$6.00", "size": "30ml",
        "tagline": "Minimises pores & controls oil",
        "desc":    "A water-based serum that reduces blemishes, minimises pore appearance, and controls excess sebum.",
        "key_ing": "Niacinamide (Vit B3) + Zinc PCA",
        "how":     "Apply morning and evening after cleansing.",
        "url":     "https://theordinary.com/en-us/niacinamide-10-zinc-1-100436.html",
        "img":     "niacinamide.jpg",
    },
    "hyaluronic": {
        "name":    "Hyaluronic Acid 2% + B5",
        "price":   "$9.90", "size": "30ml",
        "tagline": "Deep hydration & plumping",
        "desc":    "Multi-depth hydration using hyaluronic acid of varying molecular weights, supported by Vitamin B5.",
        "key_ing": "Multi-weight HA + Vitamin B5",
        "how":     "Apply morning and evening before moisturiser.",
        "url":     "https://theordinary.com/en-us/hyaluronic-acid-2-b5-100412.html",
        "img":     "hyaluronic.jpg",
    },
    "glycolic": {
        "name":    "Glycolic Acid 7% Toning Solution",
        "price":   "$9.90", "size": "240ml",
        "tagline": "Brightens & smooths skin texture",
        "desc":    "A daily-use toning solution that exfoliates the surface of the skin to improve radiance and texture.",
        "key_ing": "Glycolic Acid 7% + Tasmanian Pepperberry",
        "how":     "Apply evenings with a cotton pad after cleansing.",
        "url":     "https://theordinary.com/en-us/glycolic-acid-7-exfoliating-toner-100439.html",
        "img":     "glycolic.jpg",
    },
    "aha_bha": {
        "name":    "AHA 30% + BHA 2% Peeling Solution",
        "price":   "$7.90", "size": "30ml",
        "tagline": "Advanced exfoliation & clarity",
        "desc":    "A high-strength exfoliant combining AHAs and BHA to improve texture, fight blemishes, and unclog pores.",
        "key_ing": "Glycolic, Lactic + Salicylic Acids",
        "how":     "Apply evenings for 10 minutes, maximum twice a week.",
        "url":     "https://theordinary.com/en-us/aha-30-bha-2-peeling-solution-exfoliator-100400.html",
        "img":     "aha_bha.jpg",
    },
    "retinol": {
        "name":    "Retinol 0.5% in Squalane",
        "price":   "$5.50", "size": "30ml",
        "tagline": "Reduces fine lines over time",
        "desc":    "A moderate-strength retinol formulated in a stable squalane base to visibly reduce the signs of ageing.",
        "key_ing": "Stable Retinol 0.5% + Squalane",
        "how":     "Apply evenings only. Start twice a week.",
        "url":     "https://theordinary.com/en-us/retinol-0-5-in-squalane-100380.html",
        "img":     "retinol.jpg",
    },
    "vitamin_c": {
        "name":    "Ascorbyl Glucoside Solution 12%",
        "price":   "$10.90", "size": "30ml",
        "tagline": "Brightens & evens skin tone",
        "desc":    "A brightening formula using a stable Vitamin C derivative to target dark spots and uneven tone.",
        "key_ing": "Stable Vitamin C (Ascorbyl Glucoside)",
        "how":     "Apply morning and evening under SPF in the morning.",
        "url":     "https://theordinary.com/en-us/ascorbyl-glucoside-solution-12-100350.html",
        "img":     "vitamin_c.jpg",
    },
    "nmf": {
        "name":    "Natural Moisturising Factors + HA",
        "price":   "$6.90", "size": "30ml",
        "tagline": "Restores & protects skin barrier",
        "desc":    "A lightweight moisturiser that supports the skin's natural barrier using amino acids, fatty acids, and HA.",
        "key_ing": "Amino Acids, Fatty Acids + HA",
        "how":     "Apply morning and evening as a moisturiser.",
        "url":     "https://theordinary.com/en-us/natural-moisturizing-factors-ha-100424.html",
        "img":     "nmf.jpg",
    },
    "caffeine": {
        "name":    "Caffeine Solution 5% + EGCG",
        "price":   "$7.90", "size": "30ml",
        "tagline": "Depuffs & reduces dark circles",
        "desc":    "A targeted eye serum that reduces puffiness and the appearance of dark circles using caffeine and green tea.",
        "key_ing": "Caffeine 5% + Epigallocatechin Gallate",
        "how":     "Apply morning and evening around the eye area.",
        "url":     "https://theordinary.com/en-us/caffeine-solution-5-egcg-100439.html",
        "img":     "caffeine.jpg",
    },
    "salicylic": {
        "name":    "Salicylic Acid 2% Solution",
        "price":   "$5.50", "size": "30ml",
        "tagline": "Clears pores & reduces breakouts",
        "desc":    "A targeted blemish solution that penetrates pores to reduce congestion and prevent future breakouts.",
        "key_ing": "Salicylic Acid 2% + Witch Hazel",
        "how":     "Apply evenings to affected areas.",
        "url":     "https://theordinary.com/en-us/salicylic-acid-2-solution-100420.html",
        "img":     "salicylic.jpg",
    },
    "multi_peptide": {
        "name":    "Multi-Peptide + HA Serum",
        "price":   "$14.90", "size": "30ml",
        "tagline": "Firms skin & reduces crow's feet",
        "desc":    "A comprehensive peptide serum targeting multiple signs of ageing including fine lines and loss of firmness.",
        "key_ing": "Multiple Peptide Technologies + HA",
        "how":     "Apply morning and evening after water-based serums.",
        "url":     "https://theordinary.com/en-us/multi-peptide-ha-serum-100438.html",
        "img":     "multi_peptide.jpg",
    },
    "squalane_cleanser": {
        "name":    "Squalane Cleanser",
        "price":   "$8.90", "size": "50ml",
        "tagline": "Gentle cleanse for all skin types",
        "desc":    "A gentle, pH-balanced cleanser that dissolves makeup and impurities without disrupting the skin barrier.",
        "key_ing": "Plant-derived Squalane",
        "how":     "Apply morning and evening as first cleansing step.",
        "url":     "https://theordinary.com/en-us/squalane-cleanser-100454.html",
        "img":     "squalane_cleanser.jpg",
    },
    "buffet": {
        "name":    "Buffet Multi-Peptide Serum",
        "price":   "$14.90", "size": "30ml",
        "tagline": "Comprehensive anti-ageing serum",
        "desc":    "A comprehensive anti-ageing serum combining multiple peptide technologies with amino acids and HA.",
        "key_ing": "Multiple Peptides + HA + Amino Acids",
        "how":     "Apply morning and evening after water-based serums.",
        "url":     "https://theordinary.com/en-us/buffet-100329.html",
        "img":     "buffet.jpg",
    },
}

# ─────────────────────────────────────────────────────────
#  QUESTIONS
# ─────────────────────────────────────────────────────────
QUESTIONS = [
    {
        "q": "How does your skin feel by midday?",
        "options": [
            ("Oily or shiny",               "oily"),
            ("Tight or dry",                "dry"),
            ("T-zone oily, cheeks dry",     "combination"),
            ("Balanced",                    "normal"),
        ]
    },
    {
        "q": "What is your main skin concern?",
        "options": [
            ("Breakouts or blemishes",  "acne"),
            ("Dullness or uneven tone", "dull"),
            ("Fine lines or ageing",    "ageing"),
            ("Redness or sensitivity",  "sensitive"),
        ]
    },
    {
        "q": "What is your skincare goal?",
        "options": [
            ("Control oil & clear pores",  "oilcontrol"),
            ("Boost hydration & glow",     "hydration"),
            ("Fade dark spots & brighten", "brightening"),
            ("Smooth texture & anti-age",  "antiage"),
        ]
    },
]

# ─────────────────────────────────────────────────────────
#  PERMUTATION MAP  64 combinations
# ─────────────────────────────────────────────────────────
ROUTINE_MAP = {
    ("oily","acne","oilcontrol"):   ["niacinamide","salicylic","glycolic","aha_bha"],
    ("oily","acne","hydration"):    ["niacinamide","salicylic","hyaluronic","glycolic"],
    ("oily","acne","brightening"):  ["niacinamide","salicylic","vitamin_c","glycolic"],
    ("oily","acne","antiage"):      ["niacinamide","salicylic","retinol","glycolic"],
    ("oily","dull","oilcontrol"):   ["niacinamide","glycolic","vitamin_c","salicylic"],
    ("oily","dull","hydration"):    ["niacinamide","hyaluronic","glycolic","vitamin_c"],
    ("oily","dull","brightening"):  ["vitamin_c","glycolic","niacinamide","aha_bha"],
    ("oily","dull","antiage"):      ["glycolic","vitamin_c","retinol","niacinamide"],
    ("oily","ageing","oilcontrol"): ["niacinamide","retinol","glycolic","multi_peptide"],
    ("oily","ageing","hydration"):  ["niacinamide","hyaluronic","retinol","buffet"],
    ("oily","ageing","brightening"):["vitamin_c","retinol","niacinamide","glycolic"],
    ("oily","ageing","antiage"):    ["retinol","multi_peptide","niacinamide","buffet"],
    ("oily","sensitive","oilcontrol"):["niacinamide","hyaluronic","nmf","salicylic"],
    ("oily","sensitive","hydration"):["hyaluronic","niacinamide","nmf","squalane_cleanser"],
    ("oily","sensitive","brightening"):["niacinamide","hyaluronic","vitamin_c","nmf"],
    ("oily","sensitive","antiage"): ["niacinamide","hyaluronic","multi_peptide","nmf"],
    ("dry","acne","oilcontrol"):    ["salicylic","hyaluronic","nmf","niacinamide"],
    ("dry","acne","hydration"):     ["hyaluronic","nmf","salicylic","squalane_cleanser"],
    ("dry","acne","brightening"):   ["hyaluronic","vitamin_c","salicylic","nmf"],
    ("dry","acne","antiage"):       ["hyaluronic","retinol","salicylic","nmf"],
    ("dry","dull","oilcontrol"):    ["hyaluronic","glycolic","nmf","vitamin_c"],
    ("dry","dull","hydration"):     ["hyaluronic","nmf","glycolic","squalane_cleanser"],
    ("dry","dull","brightening"):   ["vitamin_c","hyaluronic","glycolic","nmf"],
    ("dry","dull","antiage"):       ["hyaluronic","retinol","vitamin_c","nmf"],
    ("dry","ageing","oilcontrol"):  ["hyaluronic","retinol","nmf","buffet"],
    ("dry","ageing","hydration"):   ["hyaluronic","nmf","buffet","squalane_cleanser"],
    ("dry","ageing","brightening"): ["hyaluronic","vitamin_c","retinol","nmf"],
    ("dry","ageing","antiage"):     ["retinol","multi_peptide","hyaluronic","buffet"],
    ("dry","sensitive","oilcontrol"):["hyaluronic","nmf","squalane_cleanser","caffeine"],
    ("dry","sensitive","hydration"): ["hyaluronic","nmf","squalane_cleanser","buffet"],
    ("dry","sensitive","brightening"):["hyaluronic","vitamin_c","nmf","squalane_cleanser"],
    ("dry","sensitive","antiage"):  ["hyaluronic","multi_peptide","nmf","buffet"],
    ("combination","acne","oilcontrol"):["niacinamide","salicylic","hyaluronic","glycolic"],
    ("combination","acne","hydration"):["hyaluronic","niacinamide","nmf","salicylic"],
    ("combination","acne","brightening"):["niacinamide","vitamin_c","hyaluronic","salicylic"],
    ("combination","acne","antiage"):["niacinamide","hyaluronic","retinol","salicylic"],
    ("combination","dull","oilcontrol"):["niacinamide","glycolic","vitamin_c","hyaluronic"],
    ("combination","dull","hydration"):["hyaluronic","glycolic","niacinamide","nmf"],
    ("combination","dull","brightening"):["vitamin_c","glycolic","niacinamide","hyaluronic"],
    ("combination","dull","antiage"):["glycolic","vitamin_c","hyaluronic","retinol"],
    ("combination","ageing","oilcontrol"):["niacinamide","retinol","glycolic","multi_peptide"],
    ("combination","ageing","hydration"):["hyaluronic","retinol","niacinamide","buffet"],
    ("combination","ageing","brightening"):["vitamin_c","retinol","hyaluronic","glycolic"],
    ("combination","ageing","antiage"):["retinol","multi_peptide","buffet","hyaluronic"],
    ("combination","sensitive","oilcontrol"):["niacinamide","hyaluronic","nmf","squalane_cleanser"],
    ("combination","sensitive","hydration"):["hyaluronic","nmf","niacinamide","squalane_cleanser"],
    ("combination","sensitive","brightening"):["hyaluronic","vitamin_c","nmf","niacinamide"],
    ("combination","sensitive","antiage"):["hyaluronic","multi_peptide","nmf","niacinamide"],
    ("normal","acne","oilcontrol"): ["niacinamide","salicylic","glycolic","aha_bha"],
    ("normal","acne","hydration"):  ["hyaluronic","niacinamide","nmf","salicylic"],
    ("normal","acne","brightening"):["vitamin_c","niacinamide","glycolic","salicylic"],
    ("normal","acne","antiage"):    ["niacinamide","retinol","hyaluronic","salicylic"],
    ("normal","dull","oilcontrol"): ["glycolic","vitamin_c","niacinamide","aha_bha"],
    ("normal","dull","hydration"):  ["hyaluronic","glycolic","nmf","vitamin_c"],
    ("normal","dull","brightening"):["vitamin_c","glycolic","hyaluronic","aha_bha"],
    ("normal","dull","antiage"):    ["vitamin_c","retinol","glycolic","multi_peptide"],
    ("normal","ageing","oilcontrol"):["retinol","glycolic","vitamin_c","multi_peptide"],
    ("normal","ageing","hydration"): ["hyaluronic","retinol","buffet","nmf"],
    ("normal","ageing","brightening"):["vitamin_c","retinol","hyaluronic","multi_peptide"],
    ("normal","ageing","antiage"):  ["retinol","multi_peptide","buffet","vitamin_c"],
    ("normal","sensitive","oilcontrol"):["nmf","hyaluronic","niacinamide","squalane_cleanser"],
    ("normal","sensitive","hydration"):["hyaluronic","nmf","squalane_cleanser","buffet"],
    ("normal","sensitive","brightening"):["vitamin_c","hyaluronic","nmf","glycolic"],
    ("normal","sensitive","antiage"):["multi_peptide","hyaluronic","nmf","buffet"],
}

def get_routine(skin_feel, concern, goal):
    keys = ROUTINE_MAP.get((skin_feel, concern, goal),
           {"oily":["niacinamide","salicylic","glycolic","aha_bha"],
            "dry": ["hyaluronic","nmf","squalane_cleanser","buffet"],
            "combination":["niacinamide","hyaluronic","glycolic","nmf"],
            "normal":["hyaluronic","vitamin_c","nmf","glycolic"]}.get(skin_feel,
            ["hyaluronic","niacinamide","nmf","glycolic"]))
    return keys

# ─────────────────────────────────────────────────────────
#  CAMERA + AI
# ─────────────────────────────────────────────────────────
def analyse_frame(frame):
    try:
        from deepface import DeepFace
        r = DeepFace.analyze(frame, actions=["emotion"],
                             enforce_detection=True, silent=True)
        if isinstance(r, list): r = r[0]
        return r["emotion"]
    except Exception as e:
        print(f"[deepface] {e}"); return None

def skin_proxies(frame):
    try:
        import mediapipe as mp
        mesh = mp.solutions.face_mesh.FaceMesh(
            static_image_mode=True, max_num_faces=1,
            refine_landmarks=True, min_detection_confidence=0.5)
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        res = mesh.process(rgb)
        if not res.multi_face_landmarks: return {}
        lm = res.multi_face_landmarks[0].landmark
        h_, w_ = frame.shape[:2]
        def p(i): return np.array([lm[i].x*w_, lm[i].y*h_])
        fh = abs(p(10)[1]-p(152)[1])+1e-6
        y1,y2 = int(p(10)[1]),int(p(151)[1])
        x1,x2 = int(p(234)[0]),int(p(454)[0])
        bv = 0
        if y2>y1 and x2>x1:
            g = cv2.cvtColor(frame[y1:y2,x1:x2],cv2.COLOR_BGR2GRAY)
            bv = float(np.std(g)) if g.size>0 else 0
        nt=p(4); nr=int(fh*0.04); nx,ny=int(nt[0]),int(nt[1])
        ng=cv2.cvtColor(frame[max(0,ny-nr):ny+nr,max(0,nx-nr):nx+nr],cv2.COLOR_BGR2GRAY)
        nb=float(np.mean(ng)) if ng.size>0 else 128
        gf=cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY)
        return {"fh_var":round(bv,1),"nose_b":round(nb,1),"tone":round(float(np.std(gf)),1)}
    except Exception as e:
        print(f"[mp] {e}"); return {}

def capture():
    cap = cv2.VideoCapture(0)
    if not cap.isOpened(): return None,{},None
    cap.set(cv2.CAP_PROP_FRAME_WIDTH,640); cap.set(cv2.CAP_PROP_FRAME_HEIGHT,480)
    el=[]; ll=[]; last=None; delay=SCAN_SECS/NUM_READINGS
    for i in range(NUM_READINGS):
        for _ in range(5): cap.read()
        ret,frame=cap.read()
        if not ret: time.sleep(delay); continue
        last=frame.copy()
        e=analyse_frame(frame); l=skin_proxies(frame)
        if e: el.append(e)
        if l: ll.append(l)
        print(f"[scan] {i+1}/{NUM_READINGS}"); time.sleep(delay)
    cap.release()
    if not el: return None,{},last
    avg_e={k:sum(r[k] for r in el)/len(el) for k in el[0]}
    avg_l={}
    if ll:
        for k in ll[0]:
            v=[r[k] for r in ll if k in r]
            avg_l[k]=round(sum(v)/len(v),2)
    return avg_e,avg_l,last

def ask_claude(qa, routine_keys, avg_e, avg_l):
    import urllib.request
    qa_b  = "\n".join(f"  {a['q']}: {a['a']} [{a['k']}]" for a in qa)
    em_b  = "\n".join(f"  {e}: {s:.1f}%" for e,s in
                      sorted((avg_e or {}).items(),key=lambda x:x[1],reverse=True)) or "  (unavailable)"
    lm_b  = ""
    if avg_l:
        bv=avg_l.get("fh_var",0); nb=avg_l.get("nose_b",128); tv=avg_l.get("tone",0)
        lm_b=f"  Forehead shine: {bv} ({'oily' if bv>25 else 'matte'})\n  Nose brightness: {nb:.0f}\n  Tone variance: {tv:.0f}"
    else: lm_b="  (unavailable)"
    p3 = routine_keys[:3]
    ps = "\n".join(f"  - {k}: {PRODUCTS[k]['name']}" for k in p3 if k in PRODUCTS)
    prompt=f"""You are a skincare expert for The Ordinary.
QUESTIONNAIRE:\n{qa_b}
FACIAL ANALYSIS:\n{em_b}
SKIN PROXIES:\n{lm_b}
SUGGESTED PRODUCTS:\n{ps}
Write:
1. skin_type (oily/dry/combination/normal/sensitive)
2. A 2-sentence skin_summary for the customer (warm, direct, no jargon)
3. A 1-sentence reason for each product specific to this person
JSON only:
{{"skin_type":"...","skin_summary":"...","products":[{{"key":"{p3[0]}","reason":"..."}},{{"key":"{p3[1] if len(p3)>1 else p3[0]}","reason":"..."}},{{"key":"{p3[2] if len(p3)>2 else p3[0]}","reason":"..."}}]}}"""
    payload=json.dumps({"model":"claude-sonnet-4-20250514","max_tokens":400,
                        "messages":[{"role":"user","content":prompt}]}).encode()
    req=urllib.request.Request("https://api.anthropic.com/v1/messages",data=payload,
        headers={"Content-Type":"application/json","x-api-key":ANTHROPIC_API_KEY,
                 "anthropic-version":"2023-06-01"},method="POST")
    try:
        with urllib.request.urlopen(req,timeout=25) as resp:
            raw=json.loads(resp.read().decode())
            text=raw["content"][0]["text"].strip()
            if text.startswith("```"):
                text=text.split("```")[1]
                if text.startswith("json"): text=text[4:]
            r=json.loads(text.strip()); print(f"[claude] {r['skin_type']}"); return r
    except Exception as e:
        print(f"[claude] {e}"); return None

# ─────────────────────────────────────────────────────────
#  SCREENS
# ─────────────────────────────────────────────────────────

def idle_screen(screen, clock):
    start = time.time()
    while True:
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT: return "quit"
            if ev.type in (pygame.MOUSEBUTTONDOWN, pygame.KEYDOWN): return "start"
        screen.fill(BG)
        top_bar(screen)

        # Large brand statement
        ctxt(screen, F["xxl"], "Guess", 260)
        ctxt(screen, F["xxl"], "my Skin", 380)
        ctxt(screen, F["xxl"], "Type", 500)

        rule(screen, 640, x1=W//2-120, x2=W//2+120, color=BLACK, t=2)

        ctxt(screen, F["md"], "A personalised skin analysis", 670, color=GREY)
        ctxt(screen, F["md"], "powered by AI", 724, color=GREY)

        # CTA button
        t = (time.time()-start) % 3
        a = int(180 + 75*math.sin(t/3*math.tau))
        btn = button(screen, F["btn"], "BEGIN ANALYSIS",
                     W//2, 1650, 560, 100, radius=2)

        ctxt(screen, F["xs"], "theordinary.com", H-60, color=LGREY)

        pygame.display.flip(); clock.tick(FPS)


def question_screen(screen, clock, idx, q_data, total):
    opt_h   = 120
    opt_gap = 20
    opt_x   = 60
    opt_w   = W - 120
    opt_y0  = 560

    opts = [(pygame.Rect(opt_x, opt_y0 + i*(opt_h+opt_gap), opt_w, opt_h), l, k)
            for i,(l,k) in enumerate(q_data["options"])]
    sel  = [None]

    while sel[0] is None:
        mx,my = pygame.mouse.get_pos()
        hover = next((i for i,(r,l,k) in enumerate(opts) if r.collidepoint(mx,my)), None)

        for ev in pygame.event.get():
            if ev.type == pygame.QUIT: return "quit",None,None
            if ev.type == pygame.MOUSEBUTTONDOWN:
                for i,(r,l,k) in enumerate(opts):
                    if r.collidepoint(ev.pos): sel[0]=(l,k)

        screen.fill(BG)
        top_bar(screen)

        # Progress
        progress_dots(screen, idx, total, 160)
        ctxt(screen, F["sm"], f"Question {idx+1} of {total}", 188, color=LGREY)

        # Question
        words=q_data["q"].split(); lines=[]; cur=""
        for w in words:
            if F["lg"].size((cur+" "+w).strip())[0] > W-120: lines.append(cur); cur=w
            else: cur=(cur+" "+w).strip()
        if cur: lines.append(cur)
        for i,ln in enumerate(lines):
            ctxt(screen, F["lg"], ln, 280+i*70)

        rule(screen, 280+len(lines)*70+30)

        # Options
        for i,(r,lbl,key) in enumerate(opts):
            ih = hover==i
            fill_rect(screen, r, BLACK if ih else BG, radius=3)
            stroke_rect(screen, r, BLACK, t=1, radius=3)
            lf = F["md"]
            s  = lf.render(lbl, True, WHITE if ih else BLACK)
            screen.blit(s, (r.x+r.w//2-s.get_width()//2,
                            r.y+r.h//2-s.get_height()//2))

        pygame.display.flip(); clock.tick(FPS)

    l,k = sel[0]; return "ok", l, k


def scan_screen(screen, clock):
    # Instruction
    start=time.time(); waiting=True
    while waiting:
        for ev in pygame.event.get():
            if ev.type==pygame.QUIT: return "quit",None,{}
            if ev.type in (pygame.MOUSEBUTTONDOWN,pygame.KEYDOWN):
                waiting=False; break
        if waiting:
            screen.fill(BG); top_bar(screen)
            t=(time.time()-start)%4; a=int(160+80*math.sin(t/4*math.tau))
            ctxt(screen, F["xl"], "Now let's", 280)
            ctxt(screen, F["xl"], "capture", 380)
            ctxt(screen, F["xl"], "your look", 480)
            rule(screen, 590)
            ctxt(screen, F["md"], "We'll take a quick snapshot", 640, color=GREY)
            ctxt(screen, F["md"], "to personalise your experience", 694, color=GREY)
            ctxt(screen, F["base"], "Make sure you're in good lighting", 760, color=LGREY)
            button(screen, F["btn"], "START SCAN", W//2, 1650, 500, 100, radius=2)
            pygame.display.flip(); clock.tick(FPS)

    # Scanning
    er=[None]; lr=[{}]; scanning=[True]
    def _s():
        e,l,_=capture(); er[0]=e; lr[0]=l or {}; scanning[0]=False
    threading.Thread(target=_s,daemon=True).start()

    pcap=cv2.VideoCapture(0); t0=time.time(); psz=700

    while scanning[0]:
        elapsed=time.time()-t0
        for ev in pygame.event.get():
            if ev.type==pygame.QUIT: scanning[0]=False; pcap.release(); return "quit",None,{}
        screen.fill(BG); top_bar(screen)

        if pcap.isOpened():
            ret,frame=pcap.read()
            if ret:
                frame=cv2.flip(frame,1)
                frame=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB)
                h_,w_=frame.shape[:2]; sq=min(h_,w_)
                frame=frame[(h_-sq)//2:(h_-sq)//2+sq,(w_-sq)//2:(w_-sq)//2+sq]
                frame=cv2.resize(frame,(psz,psz),interpolation=cv2.INTER_LANCZOS4)
                ps=pygame.surfarray.make_surface(np.transpose(frame,(1,0,2)))
                px=W//2-psz//2; py=160
                fill_rect(screen,pygame.Rect(px-4,py-4,psz+8,psz+8),Xlgrey)
                screen.blit(ps,(px,py))
                # corner marks
                cg=40
                for pts in [[(px-4,py-4+cg),(px-4,py-4),(px-4+cg,py-4)],
                             [(px+psz+4-cg,py-4),(px+psz+4,py-4),(px+psz+4,py-4+cg)],
                             [(px-4,py+psz+4-cg),(px-4,py+psz+4),(px-4+cg,py+psz+4)],
                             [(px+psz+4-cg,py+psz+4),(px+psz+4,py+psz+4),(px+psz+4,py+psz+4-cg)]]:
                    pygame.draw.lines(screen,RED,False,pts,4)

        rn=min(int(min(elapsed/SCAN_SECS,1.0)*NUM_READINGS)+1,NUM_READINGS)
        ds="."*(1+int(elapsed*2)%4)
        ctxt(screen,F["lg"],f"Capturing{ds} ({rn}/{NUM_READINGS})",psz+220,color=BLACK)

        prog=min(elapsed/SCAN_SECS,1.0)
        pygame.draw.rect(screen,Xlgrey,(80,H-60,W-160,8),border_radius=4)
        pygame.draw.rect(screen,BLACK,(80,H-60,int((W-160)*prog),8),border_radius=4)

        pygame.display.flip(); clock.tick(FPS)

    pcap.release(); return "done",er[0],lr[0]


def thinking_screen(screen, clock, qa, rkeys, avg_e, avg_l):
    result=[None]; done=[False]

    def _t():
        r = ask_claude(qa, rkeys, avg_e, avg_l)
        if not r:
            # Build a smart fallback from questionnaire alone
            p = rkeys[:3]
            skin_feel = next((a["k"] for a in qa if a["q"] == QUESTIONS[0]["q"]), "normal")
            concern   = next((a["k"] for a in qa if a["q"] == QUESTIONS[1]["q"]), "dull")
            goal      = next((a["k"] for a in qa if a["q"] == QUESTIONS[2]["q"]), "hydration")
            summaries = {
                "oily":        "Your skin produces excess oil, especially in the T-zone. A targeted routine will help balance sebum and keep pores clear.",
                "dry":         "Your skin needs deep hydration and barrier support. The right routine will restore moisture and protect against dryness.",
                "combination": "Your skin is a mix of oily and dry zones. A balanced routine will address both without over-stripping or over-moisturising.",
                "normal":      "Your skin is well-balanced with no major concerns. A simple, effective routine will maintain and enhance your natural glow.",
                "sensitive":   "Your skin reacts easily and needs gentle, soothing care. A calm routine will strengthen your barrier and reduce redness.",
            }
            r = {
                "skin_type": skin_feel,
                "skin_summary": summaries.get(skin_feel, summaries["normal"]),
                "products": [
                    {"key": p[i] if i < len(p) else p[0],
                     "reason": f"Selected based on your {concern} concern and {goal} goal."}
                    for i in range(3)
                ]
            }
        result[0] = r; done[0] = True

    t = threading.Thread(target=_t, daemon=True)
    t.start()

    dots = 0
    start = time.time()
    TIMEOUT = 20  # Give Claude 20 seconds max, then use fallback

    while not done[0]:
        dots += 1
        elapsed = time.time() - start

        # Hard timeout — don't freeze forever
        if elapsed > TIMEOUT:
            print("[thinking] timeout — using fallback")
            done[0] = True
            if result[0] is None:
                p = rkeys[:3]
                result[0] = {
                    "skin_type": "normal",
                    "skin_summary": "Your skin profile has been captured. Here are your personalised recommendations.",
                    "products": [
                        {"key": p[i] if i < len(p) else p[0],
                         "reason": "Recommended based on your questionnaire answers."}
                        for i in range(3)
                    ]
                }
            break

        for ev in pygame.event.get():
            if ev.type == pygame.QUIT: return "quit"

        screen.fill(BG)
        top_bar(screen)
        d = "." * (1 + (dots//20) % 4)
        ctxt(screen, F["xl"], "Building",    360)
        ctxt(screen, F["xl"], "your",        460)
        ctxt(screen, F["xl"], f"routine{d}", 560)
        rule(screen, 680)
        ctxt(screen, F["md"], "Matching your skin profile to", 720, color=GREY)
        ctxt(screen, F["md"], "The Ordinary formulations",     774, color=GREY)

        # Show timeout countdown subtly
        remaining = int(TIMEOUT - elapsed)
        ctxt(screen, F["xs"], f"({remaining}s)", 860, color=Xlgrey)

        pygame.display.flip()
        clock.tick(FPS)

    return result[0]


def summary_screen(screen, clock, result, rkeys):
    """Screen 1 of results — skin type + summary."""
    skin_type = result.get("skin_type","normal")
    summary   = result.get("skin_summary","Your skin has been analysed.")

    while True:
        for ev in pygame.event.get():
            if ev.type==pygame.QUIT: return "quit"
            if ev.type in (pygame.MOUSEBUTTONDOWN,pygame.KEYDOWN): return "next"

        screen.fill(BG)
        top_bar(screen, subtitle="Your Skin Analysis")

        # Big skin type label
        ctxt(screen, F["sm"], "YOUR SKIN TYPE", 180, color=LGREY)
        ctxt(screen, F["xxl"], skin_type.upper(), 240)
        rule(screen, 420, x1=W//2-200, x2=W//2+200, color=BLACK, t=2)

        # Summary text — wrapped
        sy = 470
        words=summary.split(); lines=[]; cur=""
        for w in words:
            test=(cur+" "+w).strip()
            if F["md"].size(test)[0] > W-160: lines.append(cur); cur=w
            else: cur=test
        if cur: lines.append(cur)
        for i,ln in enumerate(lines):
            ctxt(screen,F["md"],ln,sy+i*62,color=GREY)

        # What's next hint
        rule(screen, 900)
        ctxt(screen,F["base"],"Based on your analysis, we recommend",940,color=GREY)
        ctxt(screen,F["base"],"3 products from The Ordinary.",1000,color=GREY)

        # Product name previews
        py = 1080
        for i,k in enumerate(rkeys[:3]):
            p = PRODUCTS.get(k,{})
            if p:
                ctxt(screen,F["sm"],f"0{i+1}  {p['name']}",py+i*72,color=BLACK)

        # CTA
        button(screen,F["btn"],"VIEW MY PRODUCTS →",W//2,1750,660,110,radius=2)

        progress_dots(screen, 0, 3, 1880)

        pygame.display.flip(); clock.tick(FPS)


def products_screen(screen, clock, result, rkeys):
    """Screen 2 — product cards, one at a time with Next."""
    prods   = result.get("products",[])
    current = [0]

    while True:
        idx  = current[0]
        rec  = prods[idx] if idx < len(prods) else {}
        key  = rec.get("key", rkeys[idx] if idx<len(rkeys) else "")
        prod = PRODUCTS.get(key, {})
        reason = rec.get("reason","")

        # Buttons
        next_r = pygame.Rect(W//2-260, H-180, 520, 100)
        back_r = pygame.Rect(W//2-260, H-300, 520, 80) if idx > 0 else None

        for ev in pygame.event.get():
            if ev.type==pygame.QUIT: return "quit"
            if ev.type==pygame.MOUSEBUTTONDOWN:
                if next_r.collidepoint(ev.pos):
                    if idx < 2: current[0]+=1
                    else: return "next"
                if back_r and back_r.collidepoint(ev.pos):
                    current[0]-=1

        screen.fill(BG)
        top_bar(screen, subtitle="Your Recommendations")

        # Step indicator
        progress_dots(screen, 1, 3, 145)
        ctxt(screen,F["sm"],f"Product {idx+1} of 3",172,color=LGREY)

        if prod:
            # Large product image
            img = load_img(prod.get("img",""), 640, 640)
            screen.blit(img, (W//2-320, 210))

            # Product number
            txt(screen, F["tag"], f"0{idx+1}", 60, 222, color=LGREY)

            # Name
            py = 880
            words=prod["name"].split(); lines=[]; cur=""
            for w in words:
                if F["lg"].size((cur+" "+w).strip())[0]>W-120: lines.append(cur); cur=w
                else: cur=(cur+" "+w).strip()
            if cur: lines.append(cur)
            for i,ln in enumerate(lines):
                ctxt(screen,F["lg"],ln,py+i*66)
            py += len(lines)*66 + 10

            # Price + size
            txt(screen,F["price"],prod["price"],60,py,color=BLACK)
            txt(screen,F["base"],prod["size"],60+F["price"].size(prod["price"])[0]+20,
                py+6,color=LGREY)
            py += 58

            rule(screen,py)
            py += 24

            # Tagline
            ctxt(screen,F["base"],prod["tagline"],py,color=GREY)
            py += 52

            rule(screen,py)
            py += 24

            # Why for you
            ctxt(screen,F["sm"],"WHY THIS FOR YOU",py,color=LGREY)
            py += 48
            txt(screen,F["base"],reason,60,py,color=BLACK,max_width=W-120)
            py += 120

            # Key ingredient pill
            pill_txt = f"  {prod['key_ing']}  "
            ps = F["tag"].render(pill_txt,True,GREY)
            pr = pygame.Rect(60, py, ps.get_width()+20, 48)
            fill_rect(screen,pr,PILL_BG,radius=24)
            screen.blit(ps,(pr.x+10,pr.y+8))

        # Nav buttons
        next_label = "SHOP THESE PRODUCTS →" if idx==2 else f"NEXT PRODUCT →"
        fill_rect(screen,next_r,BLACK,radius=3)
        ns=F["btn"].render(next_label,True,WHITE)
        screen.blit(ns,(next_r.x+next_r.w//2-ns.get_width()//2,
                        next_r.y+next_r.h//2-ns.get_height()//2))

        if back_r:
            fill_rect(screen,back_r,BG,radius=3)
            stroke_rect(screen,back_r,BLACK,t=1,radius=3)
            bs=F["btn"].render("← BACK",True,BLACK)
            screen.blit(bs,(back_r.x+back_r.w//2-bs.get_width()//2,
                            back_r.y+back_r.h//2-bs.get_height()//2))

        pygame.display.flip(); clock.tick(FPS)


def shop_screen(screen, clock, rkeys):
    """Screen 3 — single QR code linking to The Ordinary best sellers."""
    shop_url = "https://theordinary.com/en-us/category/best-sellers"
    qr_surf  = make_qr(shop_url, size=500)
    start    = time.time()

    while True:
        elapsed = time.time()-start
        for ev in pygame.event.get():
            if ev.type==pygame.QUIT: return "quit"
            if ev.type in (pygame.MOUSEBUTTONDOWN,pygame.KEYDOWN): return "done"
        if elapsed >= RESULT_SECS: return "done"

        screen.fill(BG)
        top_bar(screen, subtitle="Shop Your Routine")
        progress_dots(screen, 2, 3, 145)

        ctxt(screen,F["xl"],"Shop these",300)
        ctxt(screen,F["xl"],"products",400)
        rule(screen, 530, x1=W//2-160, x2=W//2+160, color=BLACK, t=2)
        ctxt(screen,F["md"],"Scan with your phone to",580,color=GREY)
        ctxt(screen,F["md"],"shop at The Ordinary",634,color=GREY)

        # QR code — centred
        qx = W//2-250; qy = 720
        fill_rect(screen,pygame.Rect(qx-20,qy-20,540,540),Xlgrey,radius=4)
        screen.blit(qr_surf,(qx,qy))

        # URL label
        ctxt(screen,F["sm"],"theordinary.com",qy+540+40,color=LGREY)

        # Product list
        rule(screen,1360)
        ctxt(screen,F["sm"],"YOUR 3 PRODUCTS",1390,color=LGREY)
        for i,k in enumerate(rkeys[:3]):
            p=PRODUCTS.get(k,{})
            if p:
                ctxt(screen,F["base"],f"0{i+1}  {p['name']}  {p['price']}",
                     1440+i*68,color=BLACK)

        # Progress bar
        prog = 1-min(elapsed/RESULT_SECS,1.0)
        pygame.draw.rect(screen,Xlgrey,(60,H-30,W-120,8),border_radius=4)
        pygame.draw.rect(screen,BLACK,(60,H-30,int((W-120)*prog),8),border_radius=4)

        ctxt(screen,F["xs"],"Touch to start over",H-64,color=LGREY)

        pygame.display.flip(); clock.tick(FPS)


def thankyou_screen(screen, clock):
    start=time.time()
    while True:
        elapsed=time.time()-start
        for ev in pygame.event.get():
            if ev.type==pygame.QUIT: return "quit"
        if elapsed>=4: return "done"
        p=elapsed/4
        a=int((p/0.3*255) if p<0.3 else (255 if p<0.7 else (1-(p-0.7)/0.3)*255))
        screen.fill(BG)
        top_bar(screen)
        ctxt(screen,F["xxl"],"Thank",460,color=BLACK,alpha=a)
        ctxt(screen,F["xxl"],"you.",580,color=BLACK,alpha=a)
        rule(screen,720,x1=W//2-100,x2=W//2+100,color=BLACK)
        ctxt(screen,F["lg"],"Your routine is ready.",780,color=GREY,alpha=a)
        pygame.display.flip(); clock.tick(FPS)

# ─────────────────────────────────────────────────────────
#  MAIN
# ─────────────────────────────────────────────────────────
def main():
    if not ANTHROPIC_API_KEY:
        print("⚠️  export ANTHROPIC_API_KEY='sk-...'")

    pygame.init()
    init_fonts()

    # ── TESTING ON MAC ──────────────────────────────────────
    # Change TEST_MODE to False when running on the actual kiosk
    TEST_MODE = True
    if TEST_MODE:
        screen = pygame.display.set_mode((540, 960), pygame.SCALED | pygame.RESIZABLE)
    else:
        screen = pygame.display.set_mode((W, H), pygame.SCALED | pygame.FULLSCREEN)
    # ────────────────────────────────────────────────────────
    pygame.display.set_caption("The Ordinary — Guess my Skin Type")
    clock = pygame.time.Clock()

    while True:
        # 1 — Idle
        if idle_screen(screen, clock) == "quit": break

        # 2 — Questions
        qa = []; answers = {}; qf = False
        for i, q in enumerate(QUESTIONS):
            st, lbl, key = question_screen(screen, clock, i, q, len(QUESTIONS))
            if st == "quit": qf=True; break
            qa.append({"q": q["q"], "a": lbl, "k": key})
            answers[i] = key
        if qf: break

        # 3 — Routine lookup
        rkeys = get_routine(answers.get(0,"normal"),
                            answers.get(1,"dull"),
                            answers.get(2,"hydration"))

        # 4 — Face scan
        st, avg_e, avg_l = scan_screen(screen, clock)
        if st == "quit": break

        # 5 — Claude
        result = thinking_screen(screen, clock, qa, rkeys, avg_e, avg_l)
        if result == "quit": break

        # 6 — Summary
        if summary_screen(screen, clock, result, rkeys) == "quit": break

        # 7 — Product slider
        if products_screen(screen, clock, result, rkeys) == "quit": break

        # 8 — Shop QR
        if shop_screen(screen, clock, rkeys) == "quit": break

        # 9 — Thank you
        if thankyou_screen(screen, clock) == "quit": break

    pygame.quit()


if __name__ == "__main__":
    main()
    