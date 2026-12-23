"""Lancia il motore delle News in una cartella di prova e copia in news-pubblico SOLO se è cambiato qualcosa di vero
(notizie, classifica, calendario, video, biglietti): il solo orario «aggiornato» non basta. Uso: python3 aggiorna_se_cambia.py"""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path
RAD = Path(__file__).resolve().parent.parent
PUB = RAD / "news-pubblico"
CHIAVI = ("notizie", "classifica", "calendario", "video", "biglietti", "prossimo_gp")
with tempfile.TemporaryDirectory() as t:
    tmp = Path(t) / "out"
    shutil.copytree(PUB, tmp)  # il motore legge da qui le notizie vecchie
    r = subprocess.run([sys.executable, str(RAD / "news-motore/script/news/news_aggiorna_v3.py"), "--uscita", str(tmp), "--tieni-classifiche"])
    if r.returncode != 0:
        sys.exit("motore fallito: non si pubblica niente")
    vecchio = json.loads((PUB / "feed.json").read_text("utf-8"))
    nuovo = json.loads((tmp / "feed.json").read_text("utf-8"))
    if len(nuovo.get("notizie", [])) < 20:
        sys.exit("troppo poche notizie (%d): non si pubblica" % len(nuovo.get("notizie", [])))
    if all(vecchio.get(k) == nuovo.get(k) for k in CHIAVI):
        print("nessun cambiamento: niente da pubblicare")
        sys.exit(0)
    for nome in ("feed.json", "piazza.json", "cinema_programmazione.json"):
        shutil.copy(tmp / nome, PUB / nome)
    print("cambiamenti trovati: file aggiornati")
