# Doxa Recruitment Platform — TC XIII MVP

Digitizes Doxa's 9-step recruitment process (need → HR review → posting → strategy → applications →
pre-screening → evaluation → summary → dual final decision) with 6 role spaces and an AI assistant.

**Démo en ligne :** https://doxa-recruitment.vercel.app (mot de passe `demo` pour tous les comptes).

## Télécharger et lancer le projet (guide en français)

### 1. Prérequis
- **Python 3.11 ou plus récent** : à télécharger sur https://www.python.org/downloads/.
  Sous Windows, cochez **« Add python.exe to PATH »** pendant l'installation.
  Vérifiez dans un terminal : `python --version` (ou `py --version` sous Windows, `python3 --version` sous macOS/Linux).
- **Git** (facultatif, seulement pour l'option A) : https://git-scm.com/downloads.

### 2. Télécharger le code
**Option A, avec Git :**
```
git clone https://github.com/arabiabdou453-cpu/doxa-requirement.git
cd doxa-requirement
```
**Option B, en ZIP (sans Git) :**
1. Ouvrez https://github.com/arabiabdou453-cpu/doxa-requirement.
2. Cliquez sur le bouton vert **Code**, puis **Download ZIP**.
3. Décompressez le fichier, puis ouvrez un terminal dans le dossier `doxa-requirement-main`
   (Windows : clic droit dans le dossier → **Ouvrir dans le terminal**).

### 3. Installer les dépendances
Windows (PowerShell) :
```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```
macOS / Linux :
```
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```
L'environnement `.venv` garde les bibliothèques du projet à part, sans toucher au reste de votre ordinateur.

### 4. (Facultatif) Activer l'IA Claude
Copiez `.env.example` en `.env` (`copy .env.example .env` sous Windows, `cp .env.example .env` sous macOS/Linux),
puis remplissez `ANTHROPIC_API_KEY=` avec votre clé. Ne publiez jamais le fichier `.env` : il est déjà ignoré par Git.
Sans clé, tout fonctionne quand même : l'assistant utilise un mode hors ligne avec les mêmes outils et la même étape de confirmation.

### 5. Lancer l'application
Windows :
```
.venv\Scripts\python -m uvicorn backend.main:app --reload
```
macOS / Linux :
```
.venv/bin/python -m uvicorn backend.main:app --reload
```
Ouvrez ensuite **http://127.0.0.1:8000** dans votre navigateur (documentation de l'API : http://127.0.0.1:8000/docs).
La base de données est créée et remplie avec les données de démo au premier lancement. Pour arrêter : `Ctrl+C`.

### 6. Se connecter
Choisissez un compte dans la liste de l'écran de connexion. Le mot de passe est **`demo`** pour tous
(voir le tableau « Demo accounts » plus bas). Le bouton **Reset demo data** remet le scénario de démo à zéro.
Le script de démonstration de 5 minutes se trouve dans [DEMO.md](DEMO.md).

### 7. Tests et problèmes fréquents
- Lancer les tests : `.venv\Scripts\python -m pytest -q` (Windows) ou `.venv/bin/python -m pytest -q` (macOS/Linux).
- **« python n'est pas reconnu »** : réinstallez Python en cochant « Add python.exe to PATH », ou utilisez `py` à la place de `python`.
- **Port 8000 déjà utilisé** : ajoutez `--port 8001` à la commande de lancement et ouvrez http://127.0.0.1:8001.
- **Données bizarres après des essais** : cliquez sur **Reset demo data** sur l'écran de connexion.

## Run (one process, one port)
```
python -m venv .venv && .venv\Scripts\activate      # Windows  (source .venv/bin/activate on macOS/Linux)
pip install -r requirements.txt
copy .env.example .env                                # optional: add ANTHROPIC_API_KEY
uvicorn backend.main:app --reload
```
Open **http://127.0.0.1:8000** (UI) — API docs at **/docs**.
The database is created and seeded on first start. Reset any time with the **Reset demo data** button on the
login screen (or `POST /api/dev/reset`, or `python -m backend.seed`).

Tests: `python -m pytest -q`

Without `ANTHROPIC_API_KEY` everything still works: resume search uses a deterministic judge and the assistant
uses an offline planner that calls the same tools and produces the same confirmable proposals. With a key,
the LLM drives tool use and judges resumes (quotes are verified verbatim against the resume before display).

## Public demo (Vercel)
Live at **https://doxa-recruitment.vercel.app**. Deploy with `npx vercel deploy --prod` from this folder:
`app.py` exposes the FastAPI app, `vercel.json` selects the FastAPI preset, `.vercelignore` keeps `.env*`,
`app.db`, tests and uploads out of the upload. On Vercel (`VERCEL` env var set) the SQLite DB and uploads live in
`/tmp` and each server instance seeds its own demo data on cold start, so changes reset when an instance is
recycled. Set `JWT_SECRET` (and optionally `ANTHROPIC_API_KEY`) as Vercel environment variables, never in files.

## Demo accounts (password: `demo`, all data is fictional)
| Role | Email | Space |
|---|---|---|
| hr | samira@doxa.dz | Inbox, requests, postings, strategies, decisions, audit log |
| manager | nassim@doxa.dz | My requests, new request, candidates (opinion + decision) |
| recruiter | ines@doxa.dz | Postings (versions, strategy, AI search), applications |
| internal_evaluator | karim@doxa.dz | Scheduling, all interviews (AI orchestration) |
| external_evaluator | mehdi@doxa.dz, amel@doxa.dz | My interviews, rubric, withdraw |
| candidate | sarah@doxa.dz, yacine@doxa.dz, lina@doxa.dz | My applications, interviews |

## Layout
- `backend/workflow.py` — the state machine (single source of truth; every status change goes through `advance`)
- `backend/auth.py` — JWT, `require_role`, per-entity access rules
- `backend/routers/` — REST API · `backend/ai/` — RAG, tools, agent, prompts · `backend/seed.py` — demo data
- `frontend/` — vanilla JS SPA (hash router, Tailwind CDN), `components/` reusable, `views/<role>/`
- `DEMO.md` 5-minute script · `HANDOFF.md` decisions & assumptions · `AGENTS.md` rules
