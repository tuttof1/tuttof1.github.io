"""News F1 (D57): raccoglie notizie, classifiche, calendario e video e scrive i file PUBBLICI del sito.

Uscita (cartella --uscita, poi pubblicata in tuttof1.github.io/news-pubblico/):
  feed.json    tutto quello che legge la sezione News del sito
  piazza.json  versione corta e stabile per il punto info della piazza (documentata in documenti/news/)
Regole: solo titolo, testata, link e data (mai testi copiati); notizie degli ultimi 30 giorni; se una fonte non risponde si
tiene l'ultimo dato con la sua data; le classifiche si pubblicano solo se tornano con il sito (--sito), altrimenti restano le
vecchie e si scrive un avviso in feed.json["avvisi"]. Nessuna password: tutti i dati sono pubblici.
Uso: python3 script/news/news_aggiorna_v3.py --uscita /tmp/news_pubblico [--sito /tmp/arch10_sorgente/archivio]
"""
import unicodedata, argparse, datetime as dt, email.utils, html, json, re, sys, urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

sys.dont_write_bytecode = True
R = Path(__file__).resolve().parent.parent.parent
D = R / "dati/news"
UA = "Mozilla/5.0 (compatible; TuttoF1-news/1.0; uso privato non commerciale)"
ADESSO = dt.datetime.now(dt.timezone.utc)

# alias -> pagina del sito (pilota con pagina: piloti/<slug>.html; senza pagina: elenco piloti, D40)
PILOTI = {"antonelli": ["antonelli", "kimi"], "russell": ["russell"], "hamilton": ["hamilton"], "leclerc": ["leclerc"],
          "verstappen": ["verstappen"], "norris": ["norris"], "piastri": ["piastri"], "alonso": ["alonso"], "perez": ["perez", "pérez", "checo"],
          "bottas": ["bottas"], "hadjar": ["hadjar"], "lawson": ["lawson"], "gasly": ["gasly"], "colapinto": ["colapinto"], "sainz": ["sainz"],
          "albon": ["albon"], "hulkenberg": ["hulkenberg", "hülkenberg"], "bortoleto": ["bortoleto"], "ocon": ["ocon"], "bearman": ["bearman"],
          "stroll": ["stroll"], "lindblad": ["lindblad"]}
CON_PAGINA = {"antonelli", "russell", "hamilton", "leclerc", "verstappen", "norris", "piastri", "alonso", "perez", "bottas"}
SQUADRE = {"ferrari": ["ferrari"], "mercedes": ["mercedes"], "red-bull": ["red bull"], "mclaren-team": ["mclaren"], "alpine": ["alpine"],
           "williams": ["williams"], "haas": ["haas"], "audi": ["audi"], "cadillac": ["cadillac"], "aston-martin": ["aston martin"],
           "racing-bulls": ["racing bulls", "visa cash app rb"]}
SQ_CON_PAGINA = {"ferrari", "mercedes", "red-bull", "mclaren-team", "alpine", "williams"}


def scarica(url, t=25):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=t).read()


def pulisci(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s or ""))).strip()


def leggi_rss(dati):
    radice = ET.fromstring(dati)
    for it in radice.iter("item"):
        v = lambda n: (it.findtext(n) or "")
        try:
            d = email.utils.parsedate_to_datetime(v("pubDate"))
            d = d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)
        except Exception:
            d = None  # il feed non dà la data: si usa quella della prima volta che l'abbiamo visto
        yield pulisci(v("title")), v("link").strip(), d, pulisci(v("description"))


def pulisci_link(l):
    return re.sub(r"[?&]utm_[^&]*", "", l).rstrip("?&")


def tag(testo):
    t = " " + testo.lower() + " "
    return ([k for k, al in PILOTI.items() if any(re.search(r"\b" + re.escape(a) + r"\b", t) for a in al)],
            [k for k, al in SQUADRE.items() if any(a in t for a in al)])


STOP = set("il lo la i gli le un uno una di a da in con su per tra fra e ed o ma che chi cosa come perche non si al allo alla ai agli alle del dello della dei degli delle nel nello nella sul sulla the of to and for in on at is are with from by as its a an f1 formula 1 gp gran premio".split())


def parole_chiave(t):
    t = unicodedata.normalize("NFKD", t.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return {w for w in re.findall(r"[a-z0-9]+", t) if w not in STOP and len(w) > 2}


def simili(a, b_e_data, data_a, data_b):
    b = b_e_data
    if not a or not b:
        return False
    if abs((dt.datetime.fromisoformat(data_a) - dt.datetime.fromisoformat(data_b)).total_seconds()) > 3 * 86400:
        return False
    inter = len(a & b)
    return inter >= 3 and inter / min(len(a), len(b)) >= 0.6 and inter / len(a | b) >= 0.4


def notizie(avvisi, vecchie):
    cfg = json.loads((D / "fonti_v2.json").read_text("utf-8"))
    trad = json.loads((D / "traduzioni_titoli_v1.json").read_text("utf-8"))["titoli"] if (D / "traduzioni_titoli_v1.json").exists() else {}
    tutte, stato = [], {}
    for f in cfg["notizie"]:
        try:
            righe = list(leggi_rss(scarica(f["url"])))
            stato[f["id"]] = ADESSO.isoformat(timespec="minutes")
        except Exception as e:
            avvisi.append("fonte non raggiunta: %s (%s): resta l'ultimo dato" % (f["testata"], type(e).__name__))
            stato[f["id"]] = (vecchie.get("fonti", {}) or {}).get(f["id"])
            tutte += [n for n in vecchie.get("notizie", []) if n["fonte"] == f["id"]]
            continue
        viste = {n["link"]: n["data"] for n in vecchie.get("notizie", [])}
        for titolo, link, d, desc in righe:
            if not titolo or not link:
                continue
            if "parole" in f:  # fonte generale: contano solo le parole nel titolo
                bassa = titolo.lower()
                if not any(p in bassa for p in f["parole"]):
                    continue
            else:
                bassa = (titolo + " " + desc).lower()
                if f["filtro"] and not any(p in bassa for p in cfg["parole_f1"]):
                    continue
            incerta = d is None
            if d is None:
                d = dt.datetime.fromisoformat(viste.get(pulisci_link(link), ADESSO.isoformat()))
            if any(p in bassa.split() or (" " + p + " ") in (" " + bassa + " ") for p in cfg["parole_escluse"]) and not any(p in bassa for p in ("formula 1", "f1", "gran premio")):
                continue
            it = f["lingua"] == "it"
            ita = titolo if it else trad.get(titolo)
            p, s = tag(titolo + " " + (ita or ""))
            tutte.append({"titolo": re.sub(r"^F1\s*\|\s*", "", ita or titolo), "originale": None if it or not ita else titolo, "inglese": (not it) and not ita,
                          "fonte": f["id"], "testata": f["testata"], "link": pulisci_link(link), "data": d.astimezone(dt.timezone.utc).isoformat(timespec="minutes"),
                          "piloti": p, "squadre": s, "data_incerta": incerta})
    rec = D / "record_novita_v1.json"  # notizie dai record (script/news/news_record_v1.py): primi tre posti cambiati dopo una gara
    if rec.exists():
        tutte += json.loads(rec.read_text("utf-8"))
    limite = (ADESSO - dt.timedelta(days=30)).isoformat()
    ordine = {f["id"]: i for i, f in enumerate(cfg["notizie"])}
    visti, out, parole_out = set(), [], []
    # prima le fonti piu' in alto nell'elenco (a parita' di storia vince la fonte scelta per prima), poi le piu' recenti
    for n in sorted(tutte, key=lambda x: (ordine.get(x["fonte"], 99), x["data"]), reverse=False):
        if n["data"] < limite or n["link"] in visti or n["titolo"].lower() in visti:
            continue
        w = parole_chiave(n["titolo"])
        if any(simili(w, o, n["data"], d2) for o, d2 in parole_out):
            continue  # stessa storia gia' presente, anche con titolo diverso o di un altro giornale
        visti.add(n["link"]); visti.add(n["titolo"].lower()); out.append(n); parole_out.append((w, n["data"]))
    out.sort(key=lambda x: x["data"], reverse=True)
    return out[:120], stato


def classifiche(avvisi, vecchie, sito):
    try:
        base = "https://api.jolpi.ca/ergast/f1/%d/" % ADESSO.year
        anno = ADESSO.year
        d = json.loads(scarica(base + "driverStandings.json?limit=60"))["MRData"]["StandingsTable"]["StandingsLists"]
        if not d:  # inizio d'anno: ancora nessuna gara, si tiene l'ultima stagione
            anno = ADESSO.year - 1
            base = "https://api.jolpi.ca/ergast/f1/%d/" % anno
            d = json.loads(scarica(base + "driverStandings.json?limit=60"))["MRData"]["StandingsTable"]["StandingsLists"]
        c = json.loads(scarica(base + "constructorStandings.json?limit=40"))["MRData"]["StandingsTable"]["StandingsLists"][0]
        piloti = [{"pos": int(r["position"]), "nome": r["Driver"]["givenName"] + " " + r["Driver"]["familyName"], "slug": r["Driver"]["familyName"].lower(),
                   "squadra": r["Constructors"][-1]["name"], "punti": float(r["points"]), "vittorie": int(r["wins"])} for r in d[0]["DriverStandings"]]
        for p in piloti:
            p["punti"] = int(p["punti"]) if p["punti"] == int(p["punti"]) else p["punti"]
            p["slug"] = p["slug"] if p["slug"] in CON_PAGINA else None
        costr = [{"pos": int(r["position"]), "nome": r["Constructor"]["name"], "punti": int(float(r["points"]))} for r in c["ConstructorStandings"]]
        nuova = {"stagione": anno, "dopo_gara": int(d[0]["round"]), "piloti": piloti, "costruttori": costr,
                 "fonte": "Jolpica-F1 (CC BY-NC-SA 4.0)", "aggiornata": ADESSO.isoformat(timespec="minutes")}
    except Exception as e:
        avvisi.append("classifiche non raggiunte (%s): resta l'ultimo dato" % type(e).__name__)
        return vecchie.get("classifica")
    if sito:  # controllo incrociato col nostro sito: se non torna NON si pubblica
        p = Path(sito) / ("gare/%d/stagione.html" % anno)
        if p.exists():
            t = p.read_text("utf-8")
            tab = re.findall(r'<table class="tab".*?</table>', t, re.S)[0]
            righe = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", r))) for r in re.findall(r"<tr.*?</tr>", tab, re.S)]
            for r in piloti[:8]:
                if not any(r["nome"].split()[-1] in x and re.search(r"(?<![\d.])%d(?![\d.])" % r["punti"], x) for x in righe):
                    avvisi.append("classifiche NON pubblicate: %s non torna col sito (%s punti)" % (r["nome"], r["punti"]))
                    return vecchie.get("classifica")
    return nuova


def calendario(avvisi):
    cal = json.loads((D / "calendario_2027_v1.json").read_text("utf-8"))
    try:  # quando la F1 pubblica gli orari, Jolpica li ha: si aggiungono (UTC) senza inventare nulla
        j = json.loads(scarica("https://api.jolpi.ca/ergast/f1/%d.json" % cal["stagione"]))["MRData"]["RaceTable"]["Races"]
        per = {int(r["round"]): r for r in j}
        for g in cal["gare"]:
            r = per.get(g["round"])
            if not r:
                continue
            ses = {}
            for k, n in (("FirstPractice", "Prove libere 1"), ("SecondPractice", "Prove libere 2"), ("ThirdPractice", "Prove libere 3"),
                         ("SprintQualifying", "Qualifica sprint"), ("Sprint", "Sprint"), ("Qualifying", "Qualifica")):
                if k in r:
                    ses[n] = r[k]["date"] + "T" + r[k].get("time", "00:00:00Z")
            ses["Gara"] = r["date"] + "T" + r.get("time", "00:00:00Z")
            if r.get("time"):
                g["sessioni"] = ses
    except Exception:
        pass
    return cal


def video(avvisi, vecchie):
    cfg = json.loads((D / "fonti_v2.json").read_text("utf-8"))["video"]
    out = []
    ns = {"a": "http://www.w3.org/2005/Atom", "y": "http://www.youtube.com/xml/schemas/2015"}
    for c in cfg:
        try:
            r = ET.fromstring(scarica("https://www.youtube.com/feeds/videos.xml?channel_id=" + c["channel_id"]))
            for e in r.findall("a:entry", ns)[:8]:
                vid = e.findtext("y:videoId", namespaces=ns)
                out.append({"id": vid, "titolo": pulisci(e.findtext("a:title", namespaces=ns)), "canale": c["canale"],
                            "data": e.findtext("a:published", namespaces=ns)[:19] + "Z",
                            "link": "https://www.youtube.com/watch?v=" + vid, "immagine": "https://i.ytimg.com/vi/%s/hqdefault.jpg" % vid})
        except Exception as e:
            avvisi.append("video non raggiunti: %s: restano i vecchi" % c["canale"])
            out += [v for v in vecchie.get("video", []) if v["canale"] == c["canale"]]
    limite = (ADESSO - dt.timedelta(days=60)).isoformat()  # i primi 2 mesi (D57)
    out = sorted({v["id"]: v for v in out}.values(), key=lambda x: x["data"], reverse=True)
    cont, res = {}, []
    for v in out:  # al massimo 6 per canale, così un canale solo non riempie tutto
        cont[v["canale"]] = cont.get(v["canale"], 0) + 1
        if v["data"] >= limite and cont[v["canale"]] <= 6:
            res.append(v)
    return res


def prossimo(cal):
    oggi = ADESSO.date().isoformat()
    for g in cal["gare"]:
        if g["data_gara"] >= oggi:
            return g
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--uscita", required=True)
    ap.add_argument("--sito", default=None)
    ap.add_argument("--tieni-classifiche", action="store_true", help="senza --sito: non toccare le classifiche (restano le ultime controllate)")
    a = ap.parse_args()
    out = Path(a.uscita); out.mkdir(parents=True, exist_ok=True)
    vecchie = json.loads((out / "feed.json").read_text("utf-8")) if (out / "feed.json").exists() else {}
    avvisi = []
    n, stato = notizie(avvisi, vecchie)
    cal = calendario(avvisi)
    feed = {"versione": 1, "aggiornato": ADESSO.isoformat(timespec="minutes"), "fonti": stato, "avvisi": avvisi, "notizie": n,
            "classifica": (vecchie.get("classifica") if (a.tieni_classifiche and not a.sito) else classifiche(avvisi, vecchie, a.sito)), "calendario": cal, "video": video(avvisi, vecchie),
            "biglietti": json.loads((D / "biglietti_eventi_v1.json").read_text("utf-8"))["voci"]}
    feed["prossimo_gp"] = prossimo(cal)
    (out / "feed.json").write_text(json.dumps(feed, ensure_ascii=False, separators=(",", ":")), "utf-8")
    # programmazione del cinema dell'Open world: canali ufficiali scelti (per ora Formula 1 e Motorsport), ~2 mesi di programmazione
    cin = []
    for v in feed["video"]:
        if v["canale"] in ("Formula 1", "Motorsport.com Italia"):
            ini = dt.datetime.fromisoformat(v["data"].replace("Z", "+00:00"))
            cin.append({"video_id": v["id"], "titolo": v["titolo"], "canale": v["canale"], "link": v["link"], "miniatura": v["immagine"],
                        "inizio": ini.date().isoformat(), "fine": (ini + dt.timedelta(days=60)).date().isoformat()})
    cin = [c for c in cin if c["fine"] >= ADESSO.date().isoformat()]
    cin.sort(key=lambda c: c["inizio"], reverse=True)
    for i, c in enumerate(cin, 1):
        c["ordine"] = i
    (out / "cinema_programmazione.json").write_text(json.dumps({"versione": 1, "aggiornato": feed["aggiornato"], "nota": "Titolo, canale e link dei video sono dei rispettivi canali; la miniatura è l'indirizzo ufficiale YouTube (non è una copia).", "voci": cin[:10]}, ensure_ascii=False, indent=1), "utf-8")
    cl = feed["classifica"] or {}
    piazza = {"versione": 1, "aggiornato": feed["aggiornato"], "sezione_news": "https://tuttof1.github.io/archivio/news/",
              "ultime_notizie": [{"titolo": x["titolo"], "testata": x["testata"], "link": x["link"], "data": x["data"]} for x in n[:6]],
              "prossimo_gp": feed["prossimo_gp"] and {k: feed["prossimo_gp"][k] for k in ("round", "gp", "citta", "data_gara")},
              "classifica_piloti_top3": [{"pos": p["pos"], "nome": p["nome"], "punti": p["punti"]} for p in cl.get("piloti", [])[:3]],
              "classifica_costruttori_top3": [{"pos": p["pos"], "nome": p["nome"], "punti": p["punti"]} for p in cl.get("costruttori", [])[:3]],
              "classifica_stagione": cl.get("stagione")}
    (out / "piazza.json").write_text(json.dumps(piazza, ensure_ascii=False, indent=1), "utf-8")
    print("notizie:", len(n), "· video:", len(feed["video"]), "· avvisi:", avvisi)


if __name__ == "__main__":
    main()
