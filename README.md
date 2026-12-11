# AI Receptionist & Lead CRM (White-Label SaaS)

A zero-dependency, self-hosted **AI Receptionist, Lead CRM Dashboard, Website Chat Widget & Google Review Engine** built for agencies and freelancers to sell to local service businesses ($499–$999 setup + $199/mo retainer) or as a $29–$49 starter template.

## Features
- **Web CRM Dashboard (`GET /`):** Live KPIs, interactive AI simulator, lead pipeline status (`replied` → `booked`), 1-click Google Review message generator, and CSV export.
- **Embeddable Chat Widget (`GET /widget.js`):** Drop `<script src="https://your-domain/widget.js"></script>` onto any client website for an instant 24/7 AI chat bubble.
- **White-Label Settings (`GET/POST /config`):** Rebrand Business Name, Booking Link, Google Review Link, and Hours in 30 seconds from the UI.
- **Instant Speed-to-Lead Webhook (`POST /webhook/lead`):** Classifies intent (`booking`, `pricing`, `hours`, `general`), replies in <100ms (with optional `OPENAI_API_KEY` LLM mode), and logs leads to `data/leads.json` and `data/leads.csv`.
- **Google Review Follow-Up (`POST /webhook/review`):** Generates personalized post-visit review requests.

## Quickstart
```bash
python3 server.py
# Open http://localhost:8080
```

## Run Tests
```bash
python3 -m unittest test_engine.py -v
```
