# AI Receptionist & Lead CRM (White-Label SaaS)

A zero-dependency, self-hosted **AI Receptionist, Lead CRM Dashboard, Website Chat Widget & Google Review Engine** built for agencies and freelancers to sell to local service businesses ($499–$999 setup + $199/mo retainer) or as a $29–$49 MIT-licensed starter template.

## Features
- **Password-Protected CRM Dashboard (`GET /`):** Live KPIs, interactive AI simulator, lead pipeline status (`replied` → `booked`), 1-click Google Review message generator, and CSV export (`GET /leads.csv`).
- **Embeddable Chat Widget (`GET /widget.js`):** Public 1-line `<script src="https://your-domain/widget.js"></script>` embed for any client website.
- **White-Label Settings (`GET/POST /config`):** Rebrand Business Name, Booking Link, Google Review Link, and Hours in 30 seconds from the UI.
- **Instant Speed-to-Lead Webhook (`POST /webhook/lead`):** Public webhook that classifies intent (`booking`, `pricing`, `hours`, `general`), replies in <100ms (with optional `OPENAI_API_KEY` LLM mode), and logs leads to `data/leads.json` and `data/leads.csv`.
- **Google Review Follow-Up (`POST /webhook/review`):** Generates personalized post-visit review requests.

## Quickstart
```bash
export ADMIN_PASSWORD="your-strong-password"
python3 server.py
# Open http://localhost:8080 (username: anything, password: your-strong-password)
```

## Deploy to Render / Railway / Fly.io
- **Render:** Connect this repo—`render.yaml` auto-configures the service and generates `ADMIN_PASSWORD`.
- **Docker / Fly.io / Railway:** Uses the included `Dockerfile` or `Procfile`.

## Run Tests
```bash
python3 -m unittest test_engine.py -v
```

## License
MIT License — see [LICENSE](LICENSE).
