# FIN-ONE Deployment

FIN-ONE is served by `api_server.py`. The backend serves the static files from `frontend/` and exposes the `/api/*` endpoints from the same web process.

## 1. Prepare Environment Variables

Create these variables in your hosting platform:

- `HOST=0.0.0.0`
- `OPENROUTER_API_KEY=<your OpenRouter key>`
- `GOOGLE_CLIENT_ID=<your Google OAuth client id>` if Google login is enabled
- `FINONE_MYSQL_HOST`, `FINONE_MYSQL_USER`, `FINONE_MYSQL_PASSWORD`, `FINONE_MYSQL_DATABASE` if you want persistent hosted auth metadata

Most platforms set `PORT` automatically. Locally, `.env.example` shows the defaults.

## 2. Push to GitHub

From `bank-chatbot`:

```powershell
git init
git add .
git commit -m "Prepare FIN-ONE for deployment"
git branch -M main
git remote add origin <your-github-repo-url>
git push -u origin main
```

## 3. Deploy on Render

1. Open Render and create a new Web Service from the GitHub repo.
2. Use these settings:
   - Runtime: Python
   - Build command: `pip install -r requirements.txt`
   - Start command: `python api_server.py`
3. Add the environment variables from step 1.
4. Deploy.

The included `render.yaml` can also be used as a blueprint.

## 4. Verify

After deployment, open:

- `/` for the FIN-ONE web app
- `/api/status` for a backend health check

## Persistence Note

Uploads, cleaned statements, ChromaDB files, and SQLite data are local files. On a cloud host without persistent disk, those files may reset after redeploys or restarts. For production, use MySQL for auth metadata and a persistent disk or external storage for uploaded statements.
