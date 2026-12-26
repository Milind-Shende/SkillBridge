# SkillBridge

Mobile-first apprenticeship platform for ITI graduates (demo: Fitter and Electrician roles in Peenya, Bengaluru).
Three roles: **candidate**, **employer**, **moderator**. All people and companies are fictional.

| Layer | Tech |
|---|---|
| Website (UI) | **Streamlit** |
| API + business rules + role permissions | **FastAPI** (Python) |
| Data storage | **GitHub** (one JSON file, one commit per change) |
| Hosting | **Streamlit Community Cloud** |

```
Browser -> Streamlit app --(HTTP, localhost)--> FastAPI --(GitHub Contents API)--> data repo: data/db.json
```
The FastAPI backend starts inside the Streamlit process, so you deploy **one** app.
Every permission check lives in FastAPI; the UI only hides buttons.

## Run locally
```bash
pip install -r requirements.txt
streamlit run streamlit_app.py        # data goes to ./data/db.json (no GitHub needed)
pytest                                # 27 tests
```
Demo accounts (password `demo1234`): `candidate1..6@demo.skillbridge.in`, `employer1..2@...`, `moderator@...`

## Deploy (free) - 4 steps
**1. Make two GitHub repos**
- `skillbridge` (this code), and
- `skillbridge-data` (**private**, empty - just tick "Add a README"). The app creates `data/db.json` itself.

> Keep data in a *separate repo* (or branch). Streamlit redeploys whenever the app's branch changes, so
> storing data in the same branch would restart the app after every click.

**2. Create a token**: GitHub > Settings > Developer settings > Fine-grained tokens >
repository access = *only* `skillbridge-data`, permission **Contents: Read and write**.

**3. Deploy**: share.streamlit.io > New app > repo `skillbridge`, branch `main`, file `streamlit_app.py`.
In **Advanced settings > Secrets** paste (see `.streamlit/secrets.toml.example`):
```toml
GITHUB_TOKEN  = "github_pat_..."
GITHUB_REPO   = "your-username/skillbridge-data"
SECRET_KEY    = "<python -c 'import secrets;print(secrets.token_hex(32))'>"
```
**4. Share**: open the app > Share. Free accounts can restrict an app to invited viewers (the "private demo URL"
your scope asks for) or leave it public.

## Know the limits of GitHub-as-database
- Each write is a commit (~1 s) and each read is an API call (cached 5 s). Fine for a demo / role-play; **not** for real traffic.
- Rate limit: 5,000 API calls/hour per token.
- The Contents API handles files up to ~1 MB; the seeded dataset is about 20 KB.
- Simultaneous edits are safe: writes use the file `sha` as an optimistic lock and retry on conflict.
- Streamlit Cloud's own disk is wiped on restart, which is exactly why data lives in GitHub, not on disk.
- Free apps sleep after inactivity; the first visit wakes them (about 30 s).
- Demo passwords are public by design. Do not put real personal data in this app.
- Past the demo, swap `GitHubStore` for a real database (e.g. Supabase/Postgres) - only `backend/storage.py` changes.

## Reset the demo data
Moderator > "Demo data" tab > Reset, or `python scripts/reset_demo.py`.

## Layout
```
streamlit_app.py      UI for all three roles
frontend/             API client + in-process backend launcher
backend/main.py       FastAPI endpoints and permission checks
backend/rules.py      eligibility, duplicate detection, availability rules
backend/storage.py    GitHub + local storage, optimistic-locking transactions
backend/seed.py       fictional demo data (C-001.., E-001.., L-001..)
tests/                API, GitHub-store and UI smoke tests
docs/TEST_SCENARIOS.md  scenarios + 5-minute demo script
```
API docs (Swagger) when running the backend alone: `uvicorn backend.main:app` then open `/docs`.
