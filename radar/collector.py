import gzip, hashlib, json, os, re, statistics, sys, time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlparse
import xml.etree.ElementTree as ET
import requests

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
STATE_PATH = ROOT / "data" / "state.json"
PUBLIC_DATA = ROOT / "site" / "data"
HEADERS = {"User-Agent": "RadarBugsMobile/1.0 (public-feed-reader; contact: user-configured)"}
PRICE_RE = re.compile(r'(?<!\w)(?:R\$\s*)?(\d{1,3}(?:\.\d{3})*,\d{2}|\d+(?:,\d{2})?)(?!\w)', re.I)

def now():
    return datetime.now(timezone.utc)

def iso(dt=None):
    return (dt or now()).isoformat(timespec="seconds")

def money(v):
    if isinstance(v, (int, float)):
        return float(v)
    if v is None:
        return None
    raw = str(v).replace("\u00a0", " ").strip().replace("R$", "").strip()
    if re.fullmatch(r"\d+\.\d{2}", raw):
        try:
            return float(raw)
        except ValueError:
            return None
    m = PRICE_RE.search(raw)
    if not m:
        return None
    s = m.group(1).replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None

def first(d, keys):
    if not isinstance(d, dict):
        return None
    for k in keys:
        if d.get(k) not in (None, ""):
            return d[k]
    return None

def offer_from(item, source, discovery=False):
    if not isinstance(item, dict):
        return None
    prod = item.get("product") if isinstance(item.get("product"), dict) else {}
    store_obj = item.get("store") if isinstance(item.get("store"), dict) else {}
    title = first(item, ["title", "name", "product_name", "headline"]) or first(prod, ["title", "name"])
    url = first(item, ["product_url", "url", "link", "canonical_url"]) or first(prod, ["url", "link"])
    if not title or not url:
        return None
    parsed_url = urlparse(str(url))
    if parsed_url.scheme not in ("http", "https") or not parsed_url.netloc:
        return None
    price_raw = first(item, ["price", "current_price", "sale_price", "price_brl", "amount"])
    if price_raw is None:
        price_raw = first(prod, ["price", "current_price", "sale_price", "price_brl", "amount"])
    if price_raw is None:
        offers = item.get("offers") or prod.get("offers")
        if isinstance(offers, list) and offers:
            price_raw = first(offers[0], ["price", "current_price"])
    price = money(price_raw)
    currency = first(item, ["currency"]) or first(prod, ["currency"]) or "BRL"
    if currency not in ("BRL", "brl", "R$"):
        return None
    key = hashlib.sha256((str(title).lower().strip()+"|"+str(url).lower().strip()).encode()).hexdigest()[:24]
    return {
        "id": key, "title": str(title)[:300], "url": str(url),
        "store": str(first(store_obj, ["name", "title"]) or first(item, ["store", "merchant", "retailer"]) or ""),
        "seller": str(first(item, ["seller", "merchant_name"]) or ""),
        "price": price, "source": source, "discovery_only": discovery,
        "last_seen": iso(), "published_at": first(item, ["published_at", "created_at", "date", "updated_at"])
    }

def parse_json(content, source, discovery=False):
    data = json.loads(content.decode("utf-8-sig"))
    if isinstance(data, list):
        items = data
    elif isinstance(data, dict):
        items = data.get("offers") or data.get("products") or data.get("items") or data.get("data") or []
        if isinstance(items, dict):
            items = list(items.values())
    else:
        items = []
    return [x for x in (offer_from(i, source, discovery) for i in items) if x]

def parse_jsonl_gzip(content, source):
    raw = gzip.decompress(content).decode("utf-8-sig")
    out = []
    for line in raw.splitlines():
        if not line.strip():
            continue
        try:
            item = json.loads(line)
            n = offer_from(item, source, False)
            if n:
                out.append(n)
        except Exception:
            continue
    return out

def parse_rss(content, source):
    root = ET.fromstring(content)
    out = []
    for node in root.iter():
        if node.tag.split("}")[-1].lower() not in ("item", "entry"):
            continue
        vals = {}
        for child in list(node):
            k = child.tag.split("}")[-1].lower()
            vals[k] = child.attrib.get("href") if k == "link" and child.attrib.get("href") else "".join(child.itertext()).strip()
        title = vals.get("title")
        link = vals.get("link") or vals.get("guid")
        if not title or not link:
            continue
        parsed_link = urlparse(str(link))
        if parsed_link.scheme not in ("http", "https") or not parsed_link.netloc:
            continue
        out.append({
            "id": hashlib.sha256((title.lower()+"|"+link.lower()).encode()).hexdigest()[:24],
            "title": title[:300], "url": link, "store": "", "seller": "",
            "price": None, "source": source, "discovery_only": True,
            "last_seen": iso(), "published_at": vals.get("pubdate") or vals.get("published")
        })
    return out

def load_state():
    if STATE_PATH.exists():
        try:
            return json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"offers": {}, "alerts": [], "sources": {}, "last_run": None}

def fetch_source(src):
    r = requests.get(src["url"], headers=HEADERS, timeout=25)
    r.raise_for_status()
    typ = src["type"]
    if typ == "json":
        return parse_json(r.content, src["name"], src.get("discovery_only", False))
    if typ == "jsonl_gzip":
        return parse_jsonl_gzip(r.content, src["name"])
    if typ == "rss":
        return parse_rss(r.content, src["name"])
    raise ValueError("Tipo de feed desconhecido: "+typ)

def add_observation(record, price):
    day = now().date().isoformat()
    history = record.setdefault("history", [])
    if not history or history[-1].get("day") != day:
        history.append({"day": day, "price": price, "observed_at": iso()})
    elif history[-1].get("price") != price:
        history[-1] = {"day": day, "price": price, "observed_at": iso()}
    record["history"] = history[-45:]

def analyze(state):
    budget = float(CONFIG.get("budget_brl", 500))
    threshold = float(CONFIG.get("min_drop_vs_median_pct", 65))
    min_days = int(CONFIG.get("min_history_days", 5))
    max_age = int(CONFIG.get("max_age_hours", 48))
    cutoff = now() - timedelta(hours=max_age)
    candidates = []
    for key, item in state["offers"].items():
        price = item.get("price")
        if item.get("discovery_only") or price is None or price <= 0 or price > budget:
            continue
        try:
            last = datetime.fromisoformat(item["last_seen"].replace("Z", "+00:00"))
            if last < cutoff:
                continue
        except Exception:
            continue
        hist = [h["price"] for h in item.get("history", [])[:-1] if h.get("price") and h["price"] > 0]
        hist_days = len(item.get("history", [])) - 1
        if hist_days < min_days:
            continue
        baseline = statistics.median(hist)
        if baseline <= price:
            continue
        drop = (1 - price / baseline) * 100
        if drop < threshold:
            continue
        alert_key = key + ":" + f"{price:.2f}"
        candidates.append({
            "alert_key": alert_key, "id": key, "title": item["title"],
            "price": price, "baseline": round(baseline, 2),
            "drop_pct": round(drop, 1), "url": item["url"],
            "store": item.get("store", ""), "seller": item.get("seller", ""),
            "source": item.get("source", ""), "observed_at": item.get("last_seen"),
            "history_days": hist_days,
            "status": "CANDIDATO — validar estoque, vendedor, frete e checkout"
        })
    candidates.sort(key=lambda x: (-x["drop_pct"], x["price"]))
    return candidates

def main():
    (ROOT / "data").mkdir(exist_ok=True)
    PUBLIC_DATA.mkdir(parents=True, exist_ok=True)
    state = load_state()
    source_status = []
    new_alerts = []
    for src in CONFIG["sources"]:
        if not src.get("enabled"):
            continue
        try:
            offers = fetch_source(src)
            accepted = 0
            for offer in offers:
                rec = state["offers"].get(offer["id"], {})
                rec.update({k: v for k, v in offer.items() if k != "price"})
                if offer.get("price") is not None and offer.get("price") > 0 and not offer.get("discovery_only"):
                    rec["price"] = offer["price"]
                    add_observation(rec, offer["price"])
                state["offers"][offer["id"]] = rec
                accepted += 1
            source_status.append({"name": src["name"], "status": "ok", "items": accepted, "checked_at": iso()})
        except Exception as e:
            source_status.append({"name": src["name"], "status": "error", "error": str(e)[:220], "checked_at": iso()})
    state["last_run"] = iso()
    state["sources"] = source_status
    candidates = analyze(state)
    seen = set(state.get("alerts", []))
    for c in candidates:
        if c["alert_key"] not in seen:
            new_alerts.append(c)
            seen.add(c["alert_key"])
    state["alerts"] = sorted(seen)[-2000:]
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    payload = {
        "updated_at": state["last_run"],
        "budget_brl": CONFIG.get("budget_brl", 500),
        "candidate_count": len(candidates),
        "sources": source_status,
        "candidates": candidates[:100],
        "discovery": [
            {"title": x["title"], "url": x["url"], "source": x.get("source"), "last_seen": x.get("last_seen")}
            for x in state["offers"].values() if x.get("discovery_only")
        ][-50:]
    }
    (PUBLIC_DATA / "latest.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    if new_alerts:
        (PUBLIC_DATA / "new-alerts.json").write_text(json.dumps(new_alerts, ensure_ascii=False, indent=2), encoding="utf-8")
        topic = os.environ.get("NTFY_TOPIC", "").strip()
        if topic:
            for a in new_alerts:
                msg = f"R$ {a['price']:.2f} | queda de {a['drop_pct']}% vs. histórico | {a['title']}"
                try:
                    requests.post("https://ntfy.sh/"+topic, data=msg.encode("utf-8"),
                                  headers={"Title": "Radar de possível erro de preço", "Priority": "urgent",
                                           "Tags": "rotating_light,moneybag"}, timeout=15).raise_for_status()
                except Exception as e:
                    print("Falha no alerta ntfy:", str(e)[:160])
    else:
        (PUBLIC_DATA / "new-alerts.json").write_text("[]", encoding="utf-8")
    print(json.dumps({"sources": source_status, "candidates": len(candidates), "new_alerts": len(new_alerts)}, ensure_ascii=False))

if __name__ == "__main__":
    main()
