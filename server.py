from __future__ import annotations

import base64
import csv
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
import io
import json
import os
from pathlib import Path
from typing import Any
import urllib.request
import uuid

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("DATA_DIR", str(BASE_DIR / "data")))
CONFIG_PATH = Path(os.environ.get("CONFIG_PATH", str(BASE_DIR / "config.json")))
DEFAULT_CONFIG_PATH = BASE_DIR / "config.example.json"


def load_config() -> dict[str, Any]:
    for path in (CONFIG_PATH, DEFAULT_CONFIG_PATH):
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    return {
        "business_name": "Apex Dental & Wellness",
        "booking_url": "https://cal.com/your-business/15min",
        "google_review_url": "https://g.page/r/your-place-id/review",
        "services": {"consultation": "$49", "whitening": "$199", "checkup": "$89"},
        "hours": "Mon-Sat 9:00 AM - 7:00 PM",
        "llm": {"enabled": False, "api_base": "https://api.openai.com/v1", "model": "gpt-4o-mini"},
    }


def save_config(cfg: dict[str, Any]) -> dict[str, Any]:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    return cfg


def classify_intent(message: str) -> str:
    text = message.lower()
    if any(w in text for w in ["book", "appointment", "schedule", "slot", "visit", "call", "today", "tomorrow"]):
        return "booking"
    if any(w in text for w in ["price", "cost", "fee", "charge", "how much", "rate", "package"]):
        return "pricing"
    if any(w in text for w in ["open", "hours", "timing", "time", "close", "weekend"]):
        return "hours"
    return "general"


def build_llm_reply(cfg: dict[str, Any], message: str, intent: str) -> str | None:
    llm_cfg = cfg.get("llm", {})
    api_key = os.environ.get("OPENAI_API_KEY")
    if not llm_cfg.get("enabled") or not api_key:
        return None
    prompt = (
        f"You are the 24/7 AI receptionist for {cfg['business_name']}. "
        f"Intent detected: {intent}. Hours: {cfg.get('hours')}. "
        f"Services: {json.dumps(cfg.get('services', {}))}. "
        f"Booking link: {cfg['booking_url']}. "
        "Reply in 2 short, friendly sentences and include the booking link."
    )
    payload = json.dumps(
        {
            "model": llm_cfg.get("model", "gpt-4o-mini"),
            "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": message}],
            "max_tokens": 140,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{llm_cfg.get('api_base', 'https://api.openai.com/v1').rstrip('/')}/chat/completions",
        data=payload,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"].strip()


def generate_reply(cfg: dict[str, Any], sender: str, message: str) -> tuple[str, str]:
    intent = classify_intent(message)
    llm_reply = None
    try:
        llm_reply = build_llm_reply(cfg, message, intent)
    except Exception:
        llm_reply = None

    if llm_reply:
        return intent, llm_reply

    name = sender.split()[0] if sender.strip() else "there"
    biz = cfg["business_name"]
    book = cfg["booking_url"]

    if intent == "booking":
        reply = (
            f"Hi {name}! Thanks for reaching out to {biz}. "
            f"You can lock in your preferred time in 30 seconds here: {book}"
        )
    elif intent == "pricing":
        services = cfg.get("services", {})
        summary = ", ".join(f"{k}: {v}" for k, v in list(services.items())[:3]) or "custom packages"
        reply = (
            f"Hi {name}! At {biz}, our options include {summary}. "
            f"Want to pick a quick slot to get started? Book here: {book}"
        )
    elif intent == "hours":
        reply = (
            f"Hi {name}! {biz} is open {cfg.get('hours', 'Mon-Sat 9 AM - 6 PM')}. "
            f"You can grab an instant appointment anytime at {book}"
        )
    else:
        reply = (
            f"Hi {name}, welcome to {biz}! How can we help today? "
            f"If you'd like to book a visit or quick call, use this link: {book}"
        )
    return intent, reply


def _leads_json_path() -> Path:
    return DATA_DIR / "leads.json"


def load_leads() -> list[dict[str, Any]]:
    path = _leads_json_path()
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return []


def write_leads(leads: list[dict[str, Any]]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    _leads_json_path().write_text(json.dumps(leads, indent=2), encoding="utf-8")
    csv_path = DATA_DIR / "leads.csv"
    fieldnames = ["id", "timestamp", "channel", "sender", "intent", "status", "message", "reply"]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in leads:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def save_lead(record: dict[str, Any]) -> None:
    leads = load_leads()
    leads.append(record)
    write_leads(leads)


def update_lead_status(lead_id: str, new_status: str) -> dict[str, Any] | None:
    leads = load_leads()
    for lead in leads:
        if lead.get("id") == lead_id:
            lead["status"] = new_status
            write_leads(leads)
            return lead
    return None


def build_csv_bytes(leads: list[dict[str, Any]]) -> bytes:
    buf = io.StringIO()
    fieldnames = ["id", "timestamp", "channel", "sender", "intent", "status", "message", "reply"]
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    for row in leads:
        writer.writerow({k: row.get(k, "") for k in fieldnames})
    return buf.getvalue().encode("utf-8")


DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>AI Receptionist &amp; Lead CRM</title>
  <style>
    :root { --bg:#0b0f19; --card:#121827; --border:#1f2937; --text:#f8fafc; --muted:#94a3b8; --accent:#22d3ee; --green:#10b981; --purple:#a855f7; }
    * { box-sizing:border-box; font-family:system-ui,-apple-system,sans-serif; }
    body { margin:0; background:var(--bg); color:var(--text); padding:24px; }
    .wrap { max-width:1180px; margin:0 auto; }
    header { display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px; margin-bottom:24px; }
    h1 { margin:0; font-size:1.6rem; }
    .badge { background:#164e63; color:var(--accent); padding:6px 12px; border-radius:999px; font-size:.85rem; font-weight:600; }
    .grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(200px,1fr)); gap:16px; margin-bottom:24px; }
    .card { background:var(--card); border:1px solid var(--border); border-radius:14px; padding:18px; }
    .kpi-label { color:var(--muted); font-size:.85rem; }
    .kpi-val { font-size:1.8rem; font-weight:700; margin-top:6px; }
    .cols { display:grid; grid-template-columns:1fr 1fr; gap:20px; margin-bottom:24px; }
    @media (max-width:860px){ .cols{ grid-template-columns:1fr; } }
    label { display:block; font-size:.85rem; color:var(--muted); margin:10px 0 4px; }
    input, select, textarea { width:100%; padding:10px 12px; border-radius:8px; border:1px solid var(--border); background:#0f172a; color:var(--text); }
    button { margin-top:12px; padding:10px 16px; border:none; border-radius:8px; background:var(--accent); color:#082f49; font-weight:700; cursor:pointer; }
    button.secondary { background:#1e293b; color:var(--text); border:1px solid var(--border); }
    .reply-box { margin-top:14px; padding:12px; border-radius:8px; background:#0f172a; border-left:4px solid var(--green); font-size:.92rem; display:none; }
    table { width:100%; border-collapse:collapse; font-size:.9rem; }
    th, td { text-align:left; padding:10px 8px; border-bottom:1px solid var(--border); vertical-align:top; }
    th { color:var(--muted); font-weight:600; }
    .pill { display:inline-block; padding:3px 8px; border-radius:6px; font-size:.78rem; background:#1e293b; color:var(--accent); }
    .actions { display:flex; gap:6px; flex-wrap:wrap; }
    .actions button { margin-top:0; padding:5px 9px; font-size:.78rem; }
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div>
        <h1 id="bizTitle">AI Receptionist &amp; Lead CRM</h1>
        <div style="color:var(--muted);font-size:.9rem;margin-top:4px;">24/7 Speed-to-Lead, Auto-Booking &amp; Google Review Engine</div>
      </div>
      <div style="display:flex;gap:10px;align-items:center;">
        <span class="badge">LIVE SYSTEM</span>
        <a href="/leads.csv" style="color:var(--accent);text-decoration:none;font-weight:600;">Export CSV</a>
      </div>
    </header>

    <div class="grid">
      <div class="card"><div class="kpi-label">Total Leads</div><div class="kpi-val" id="kpiTotal">0</div></div>
      <div class="card"><div class="kpi-label">Booking Intent</div><div class="kpi-val" id="kpiBooking">0</div></div>
      <div class="card"><div class="kpi-label">Booked / Won</div><div class="kpi-val" id="kpiWon">0</div></div>
      <div class="card"><div class="kpi-label">Avg Response</div><div class="kpi-val">&lt; 50ms</div></div>
    </div>

    <div class="cols">
      <div class="card">
        <h3 style="margin-top:0;">Live AI Simulator (Test Demo)</h3>
        <label>Channel</label>
        <select id="simChannel">
          <option value="whatsapp">WhatsApp</option>
          <option value="instagram">Instagram DM</option>
          <option value="web">Website Chat Widget</option>
        </select>
        <label>Prospect Name</label>
        <input id="simSender" value="Rahul Sharma" />
        <label>Incoming Message</label>
        <textarea id="simMsg" rows="3">Hi, how much is teeth whitening and can I book tomorrow?</textarea>
        <button onclick="sendSim()">Send Test Lead</button>
        <div id="simReply" class="reply-box"></div>
      </div>

      <div class="card">
        <h3 style="margin-top:0;">White-Label Business Settings</h3>
        <label>Business Name</label>
        <input id="cfgBiz" />
        <label>Booking Link</label>
        <input id="cfgBook" />
        <label>Google Review Link</label>
        <input id="cfgReview" />
        <label>Business Hours</label>
        <input id="cfgHours" />
        <button onclick="saveCfg()">Save Settings</button>
        <div id="cfgSaved" style="color:var(--green);font-size:.85rem;margin-top:8px;"></div>
      </div>
    </div>

    <div class="card">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
        <h3 style="margin:0;">Captured Leads CRM</h3>
        <button class="secondary" style="margin:0;" onclick="refreshAll()">Refresh</button>
      </div>
      <table>
        <thead><tr><th>Sender</th><th>Channel</th><th>Intent</th><th>Message &amp; AI Reply</th><th>Status</th><th>Actions</th></tr></thead>
        <tbody id="leadsBody"></tbody>
      </table>
    </div>
  </div>

<script>
async function refreshAll() {
  const [cfgRes, leadsRes] = await Promise.all([fetch('/config'), fetch('/leads')]);
  const cfg = await cfgRes.json();
  const data = await leadsRes.json();
  document.getElementById('bizTitle').textContent = cfg.business_name + ' — AI CRM';
  document.getElementById('cfgBiz').value = cfg.business_name || '';
  document.getElementById('cfgBook').value = cfg.booking_url || '';
  document.getElementById('cfgReview').value = cfg.google_review_url || '';
  document.getElementById('cfgHours').value = cfg.hours || '';

  const leads = data.leads || [];
  document.getElementById('kpiTotal').textContent = leads.length;
  document.getElementById('kpiBooking').textContent = leads.filter(l => l.intent === 'booking').length;
  document.getElementById('kpiWon').textContent = leads.filter(l => l.status === 'booked').length;

  const tbody = document.getElementById('leadsBody');
  tbody.innerHTML = leads.slice().reverse().map(l => `
    <tr>
      <td><strong>${l.sender}</strong></td>
      <td><span class="pill">${l.channel}</span></td>
      <td><span class="pill">${l.intent}</span></td>
      <td><div>${l.message}</div><div style="color:#94a3b8;font-size:.82rem;margin-top:4px;">AI: ${l.reply}</div></td>
      <td><span class="pill">${l.status || 'replied'}</span></td>
      <td class="actions">
        <button onclick="setStatus('${l.id}','booked')">Mark Booked</button>
        <button class="secondary" onclick="sendReview('${l.sender}')">Review Msg</button>
      </td>
    </tr>
  `).join('');
}

async function sendSim() {
  const res = await fetch('/webhook/lead', {
    method: 'POST',
    headers: {'Content-Type':'application/json'},
    body: JSON.stringify({
      channel: document.getElementById('simChannel').value,
      sender: document.getElementById('simSender').value,
      message: document.getElementById('simMsg').value
    })
  });
  const data = await res.json();
  const box = document.getElementById('simReply');
  box.style.display = 'block';
  box.innerHTML = `<strong>Intent:</strong> ${data.intent}<br><strong>Instant Reply:</strong> ${data.reply}`;
  refreshAll();
}

async function saveCfg() {
  await fetch('/config', {
    method: 'POST',
    headers: {'Content-Type':'application/json'},
    body: JSON.stringify({
      business_name: document.getElementById('cfgBiz').value,
      booking_url: document.getElementById('cfgBook').value,
      google_review_url: document.getElementById('cfgReview').value,
      hours: document.getElementById('cfgHours').value
    })
  });
  document.getElementById('cfgSaved').textContent = 'Settings saved!';
  refreshAll();
}

async function setStatus(id, status) {
  await fetch('/leads/status', {
    method: 'POST',
    headers: {'Content-Type':'application/json'},
    body: JSON.stringify({id, status})
  });
  refreshAll();
}

async function sendReview(customer) {
  const res = await fetch('/webhook/review', {
    method: 'POST',
    headers: {'Content-Type':'application/json'},
    body: JSON.stringify({customer})
  });
  const data = await res.json();
  alert(data.message);
}

refreshAll();
</script>
</body>
</html>
"""

WIDGET_JS = """(function(){
  const host = document.currentScript ? new URL(document.currentScript.src).origin : '';
  const btn = document.createElement('button');
  btn.textContent = 'Chat With Us';
  Object.assign(btn.style,{position:'fixed',bottom:'20px',right:'20px',zIndex:99999,padding:'12px 18px',borderRadius:'999px',border:'none',background:'#22d3ee',color:'#082f49',fontWeight:'700',cursor:'pointer',boxShadow:'0 8px 24px rgba(0,0,0,.3)'});
  const box = document.createElement('div');
  Object.assign(box.style,{position:'fixed',bottom:'76px',right:'20px',width:'320px',background:'#121827',color:'#f8fafc',border:'1px solid #1f2937',borderRadius:'14px',padding:'14px',display:'none',zIndex:99999,fontFamily:'system-ui,sans-serif'});
  box.innerHTML = '<div style="font-weight:700;margin-bottom:8px;">24/7 AI Assistant</div><input id="_ai_name" placeholder="Your name" style="width:100%;margin-bottom:6px;padding:8px;border-radius:6px;border:1px solid #334155;background:#0f172a;color:#fff"/><textarea id="_ai_msg" rows="2" placeholder="Ask a question or book..." style="width:100%;padding:8px;border-radius:6px;border:1px solid #334155;background:#0f172a;color:#fff"></textarea><button id="_ai_send" style="margin-top:8px;width:100%;padding:8px;border:none;border-radius:6px;background:#22d3ee;color:#082f49;font-weight:700;cursor:pointer">Send</button><div id="_ai_out" style="margin-top:8px;font-size:13px;color:#cbd5e1"></div>';
  document.body.appendChild(btn); document.body.appendChild(box);
  btn.onclick = () => { box.style.display = box.style.display === 'none' ? 'block' : 'none'; };
  box.querySelector('#_ai_send').onclick = async () => {
    const res = await fetch(host + '/webhook/lead', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({channel:'web',sender:box.querySelector('#_ai_name').value||'Visitor',message:box.querySelector('#_ai_msg').value})});
    const d = await res.json();
    box.querySelector('#_ai_out').textContent = d.reply || d.error;
  };
})();
"""


class LeadEngineHandler(BaseHTTPRequestHandler):
    def _send_bytes(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        self._send_bytes(status, json.dumps(payload, indent=2).encode("utf-8"), "application/json")

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def _is_authorized(self) -> bool:
        expected = os.environ.get("ADMIN_PASSWORD", "")
        if not expected:
            return True
        auth_header = self.headers.get("Authorization", "")
        if not auth_header.startswith("Basic "):
            return False
        try:
            decoded = base64.b64decode(auth_header[6:].strip()).decode("utf-8")
            _, password = decoded.split(":", 1)
        except Exception:
            return False
        return hmac.compare_digest(password, expected)

    def _require_admin(self) -> bool:
        if self._is_authorized():
            return True
        body = json.dumps({"error": "Authentication required"}).encode("utf-8")
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="AI Receptionist CRM"')
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        return False

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/widget.js":
            self._send_bytes(200, WIDGET_JS.encode("utf-8"), "application/javascript; charset=utf-8")
            return
        if self.path == "/health":
            self._send_json(200, {"status": "ok"})
            return
        if not self._require_admin():
            return
        if self.path == "/":
            self._send_bytes(200, DASHBOARD_HTML.encode("utf-8"), "text/html; charset=utf-8")
            return
        if self.path == "/config":
            self._send_json(200, load_config())
            return
        if self.path == "/leads":
            leads = load_leads()
            self._send_json(200, {"count": len(leads), "leads": leads})
            return
        if self.path == "/leads.csv":
            self._send_bytes(200, build_csv_bytes(load_leads()), "text/csv; charset=utf-8")
            return
        self._send_json(404, {"error": "Not found"})

    def do_POST(self) -> None:  # noqa: N802
        try:
            body = self._read_json()
        except json.JSONDecodeError:
            self._send_json(400, {"error": "Invalid JSON"})
            return

        cfg = load_config()
        if self.path == "/webhook/lead":
            message = str(body.get("message", "")).strip()
            if not message:
                self._send_json(400, {"error": "'message' is required"})
                return
            sender = str(body.get("sender", "Guest")).strip()
            channel = str(body.get("channel", "web")).strip()
            intent, reply = generate_reply(cfg, sender, message)
            record = {
                "id": uuid.uuid4().hex[:10],
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "channel": channel,
                "sender": sender,
                "intent": intent,
                "status": "replied",
                "message": message,
                "reply": reply,
            }
            save_lead(record)
            self._send_json(200, {"status": "replied", **record})
            return

        if not self._require_admin():
            return

        if self.path == "/config":
            for key in ("business_name", "booking_url", "google_review_url", "hours", "services"):
                if key in body and body[key] is not None:
                    cfg[key] = body[key]
            save_config(cfg)
            self._send_json(200, cfg)
            return

        if self.path == "/leads/status":
            lead_id = str(body.get("id", "")).strip()
            new_status = str(body.get("status", "")).strip()
            updated = update_lead_status(lead_id, new_status)
            if not updated:
                self._send_json(404, {"error": "Lead not found"})
                return
            self._send_json(200, updated)
            return

        if self.path == "/webhook/review":
            customer = str(body.get("customer", "there")).strip()
            biz = cfg["business_name"]
            review_url = cfg["google_review_url"]
            msg = (
                f"Hi {customer}! Thank you for visiting {biz} today. "
                f"If you had a great experience, a quick 10-second Google review helps us a lot: {review_url}"
            )
            self._send_json(200, {"status": "ready", "customer": customer, "message": msg})
            return

        self._send_json(404, {"error": "Not found"})


def run_server(host: str = "0.0.0.0", port: int = 8080) -> None:
    server = ThreadingHTTPServer((host, port), LeadEngineHandler)
    print(f"AI Receptionist & CRM listening on http://{host}:{port}")
    server.serve_forever()


if __name__ == "__main__":
    run_server(port=int(os.environ.get("PORT", "8080")))
