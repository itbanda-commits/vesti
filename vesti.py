#!/usr/bin/env python3
"""Sajt sa vestima. Pokretanje: python vesti.py  ->  http://localhost:8000"""
import html, os, re, sys, threading, time, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

def google(sajt):  # rezerva kad portal nema ispravan RSS
    return f"https://news.google.com/rss/search?q=site:{sajt}+when:1d&hl=sr&gl=RS&ceid=RS:sr"


# Ovde dodajete ili brišete portale (naziv: adrese koje se probaju redom)
IZVORI = {
    "Danas": ["https://www.danas.rs/feed/", google("danas.rs")],
    "N1": ["https://n1info.rs/feed/", google("n1info.rs")],
    "Nova": ["https://nova.rs/feed/", google("nova.rs")],
    "Blic": ["https://www.blic.rs/rss/danasnje-vesti", google("blic.rs")],
    "Radar": ["https://radar.nova.rs/feed/", google("radar.nova.rs")],
    "Kurir": ["https://www.kurir.rs/rss/najnovije-vesti", google("kurir.rs")],
    "Jutarnji": ["https://www.jutarnji.hr/feed", google("jutarnji.hr")],
    "Euronews": ["https://www.euronews.rs/rss", google("euronews.rs")],
}
INTERVAL = 30 * 60  # sekunde
PORT = 8000

vesti = {}  # link -> vest
greske = []
poslednja_provera = None
prva_provera = True


def slika(stavka):
    for el in stavka:
        oznaka = el.tag.split("}")[-1]
        url = el.get("url", "")
        vrsta = el.get("type", "") + el.get("medium", "")
        if url.startswith("http") and (oznaka == "thumbnail" or (oznaka in ("enclosure", "content")
                and ("image" in vrsta or re.search(r"\.(jpe?g|png|webp)", url, re.I)))):
            return url
    for el in stavka:
        m = re.search(r"""<img[^>]+src=["'](https?://[^"']+)""", el.text or "")
        if m:
            return html.unescape(m.group(1))
    return ""


def preuzmi(naziv, url):
    zahtev = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (vesti)"})
    with urllib.request.urlopen(zahtev, timeout=20) as odgovor:
        koren = ET.fromstring(odgovor.read().strip())
    for stavka in koren.iter("item"):
        naslov = (stavka.findtext("title") or "").strip()
        link = (stavka.findtext("link") or "").strip()
        if not naslov or not link.startswith("http"):
            continue
        try:
            vreme = parsedate_to_datetime(stavka.findtext("pubDate"))
            if vreme.tzinfo is None:
                vreme = vreme.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            vreme = datetime.now(timezone.utc)
        opis = html.unescape(re.sub(r"<[^>]+>", "", stavka.findtext("description") or ""))
        yield {"naslov": html.unescape(naslov), "link": link, "izvor": naziv,
               "vreme": vreme, "opis": opis.strip()[:200], "slika": slika(stavka)}


def proveri():
    global vesti, greske, poslednja_provera, prva_provera
    sve = dict(vesti)
    nove_greske = []
    for v in sve.values():
        v["nova"] = False
    for naziv, adrese in IZVORI.items():
        for url in adrese:
            try:
                stavke = list(preuzmi(naziv, url))
            except Exception as e:
                print(f"Greška ({naziv}, {url}): {e}")
                continue
            if stavke:
                for v in stavke:
                    if v["link"] not in sve:
                        v["nova"] = not prva_provera
                        sve[v["link"]] = v
                break
        else:
            nove_greske.append(naziv)
    najnovije = sorted(sve.values(), key=lambda v: v["vreme"], reverse=True)[:400]
    vesti = {v["link"]: v for v in najnovije}
    greske = nove_greske
    poslednja_provera = datetime.now()
    if vesti:
        prva_provera = False


def petlja():
    while True:
        proveri()
        time.sleep(INTERVAL)


STIL = """
:root{color-scheme:light dark;--bg:#f3f5f7;--tekst:#15202b;--sivo:#5b6773;--linija:#cfd6dd;--akcenat:#0b5fa5}
@media(prefers-color-scheme:dark){:root{--bg:#121820;--tekst:#e6ebf0;--sivo:#9aa7b4;--linija:#2c3743;--akcenat:#6db7f2}}
body{background:var(--bg);color:var(--tekst);font:17px/1.5 system-ui,sans-serif;max-width:44rem;margin:auto;padding:1rem}
h1{font:700 2.4rem Georgia,serif;margin:.5rem 0}
h2{font:700 1.15rem/1.35 Georgia,serif;margin:.2rem 0}
a{color:inherit;text-decoration:none}a:hover{color:var(--akcenat);text-decoration:underline}
article{border-top:1px solid var(--linija);padding:.9rem 0}
img{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:6px}
nav{display:flex;flex-wrap:wrap;gap:.4rem;margin:.8rem 0}
button,input{font:inherit;color:inherit;background:transparent;border:1px solid var(--linija);border-radius:6px;padding:.3rem .7rem}
button[aria-pressed=true]{background:var(--akcenat);color:var(--bg)}
input{width:100%;box-sizing:border-box}
small,p{color:var(--sivo);margin:.2rem 0}b{color:var(--akcenat)}
"""


SKRIPTA = """<script>
const q=document.getElementById("q");
let portal=decodeURIComponent(location.hash.slice(1))||"Sve";
function filtriraj(){
  const t=q.value.toLowerCase();
  document.querySelectorAll("article").forEach(a=>a.hidden=
    (portal!=="Sve"&&a.dataset.p!==portal)||!a.textContent.toLowerCase().includes(t));
  document.querySelectorAll("button").forEach(b=>b.setAttribute("aria-pressed",b.dataset.p===portal));
}
document.querySelectorAll("button").forEach(b=>b.onclick=()=>{portal=b.dataset.p;location.hash=portal;filtriraj()});
q.oninput=filtriraj;
filtriraj();
setInterval(()=>{if(!q.value)location.reload()},300000);
</script>"""


def stranica():
    e = html.escape
    provera = poslednja_provera.strftime("%H:%M") if poslednja_provera else "u toku"
    delovi = [f'<!doctype html><html lang="sr"><meta charset="utf-8">'
              f'<meta name="viewport" content="width=device-width,initial-scale=1">'
              f'<title>Vesti</title><style>{STIL}</style>'
              f'<h1>Vesti</h1><p>Poslednja provera: {provera}</p>']
    if greske:
        delovi.append(f'<p>Trenutno nedostupno: {e(", ".join(greske))}</p>')
    dugmad = "".join(f'<button data-p="{e(n)}">{e(n)}</button>' for n in ["Sve", *IZVORI])
    delovi.append(f'<input id="q" type="search" placeholder="Pretraži vesti" aria-label="Pretraži vesti"><nav>{dugmad}</nav>')
    if not vesti:
        delovi.append("<p>Još nema vesti. Osvežite stranicu za nekoliko sekundi.</p>")
    for v in vesti.values():
        nova = "<b>Novo</b> " if v.get("nova") else ""
        vreme = v["vreme"].astimezone().strftime("%d.%m. %H:%M")
        img = (f'<img src="{e(v["slika"])}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()">'
               if v.get("slika") else "")
        delovi.append(f'<article data-p="{e(v["izvor"])}">{img}<small>{nova}{e(v["izvor"])}, {vreme}</small>'
                      f'<h2><a href="{e(v["link"])}" target="_blank" rel="noopener">{e(v["naslov"])}</a></h2>'
                      f'<p>{e(v["opis"])}</p></article>')
    delovi.append(SKRIPTA)
    return "".join(delovi)


class Server(BaseHTTPRequestHandler):
    def do_GET(self):
        sadrzaj = stranica().encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(sadrzaj)))
        self.end_headers()
        self.wfile.write(sadrzaj)


def napravi():  # za GitHub: jedna provera, pa upis stranice u folder "sajt"
    os.environ["TZ"] = "Europe/Belgrade"
    if hasattr(time, "tzset"):
        time.tzset()
    proveri()
    if not vesti:
        sys.exit("Nijedna vest nije preuzeta, ostaje stara stranica.")
    for v in vesti.values():
        v["nova"] = (datetime.now(timezone.utc) - v["vreme"]).total_seconds() < INTERVAL
    os.makedirs("sajt", exist_ok=True)
    with open("sajt/index.html", "w", encoding="utf-8") as f:
        f.write(stranica())


if __name__ == "__main__":
    if "--napravi" in sys.argv:
        napravi()
        sys.exit()
    threading.Thread(target=petlja, daemon=True).start()
    print(f"Otvorite http://localhost:{PORT}")
    ThreadingHTTPServer(("", PORT), Server).serve_forever()
