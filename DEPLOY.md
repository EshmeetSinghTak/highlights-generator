# Deploying (free)

This app needs the **ffmpeg system binary** plus the Python deps. Both free hosts below install ffmpeg from `packages.txt` automatically. Pick one.

| | Hugging Face Spaces | Streamlit Community Cloud |
|---|---|---|
| Free RAM | **~16 GB** | ~1 GB |
| Free disk | ~50 GB | small |
| Best for | **whole-match videos** | short clips / demos |
| Config | `README.md` YAML front matter | none needed |

> For large/long videos, **Hugging Face Spaces** is the recommended free target — the extra RAM is what makes a full match survivable. Streamlit Cloud is fine for short clips.

Both read the same three files already in the repo:
- `requirements.txt` — Python deps (incl. `yt-dlp` for URL input)
- `packages.txt` — system packages (`ffmpeg`)
- `.streamlit/config.toml` — raises the upload size limit

---

## Option A — Hugging Face Spaces (recommended)

1. Create a free account at <https://huggingface.co/join>.
2. Go to <https://huggingface.co/new-space>:
   - **Owner**: you
   - **Space name**: `highlights-generator`
   - **License**: your choice (e.g. `mit`)
   - **SDK**: **Docker** (this repo ships a `Dockerfile` that installs ffmpeg and runs Streamlit)
   - **Hardware**: **CPU basic** (free)
   - Visibility: Public or Private
3. The Space gives you a git URL. Push this repo to it:

   ```bash
   git remote add space https://huggingface.co/spaces/<your-username>/highlights-generator
   git push space master
   ```

   (If your local branch is `master` but the Space expects `main`, push with
   `git push space master:main`.)

   You'll be prompted for a username + an **access token** (create one at
   <https://huggingface.co/settings/tokens> with *write* scope — use it as the
   password).

4. The Space builds automatically (installs ffmpeg + pip deps) and serves the
   app at `https://huggingface.co/spaces/<your-username>/highlights-generator`.

The `README.md` YAML header (`sdk: docker`, `app_port: 7860`, …) is what tells
the Space how to run it — keep it at the very top of the file. The `Dockerfile`
installs ffmpeg and launches Streamlit on port 7860.

---

## Option B — Streamlit Community Cloud

1. Push this repo to a **public GitHub repo**:

   ```bash
   git remote add origin https://github.com/<your-username>/highlights-generator.git
   git push -u origin master
   ```

2. Go to <https://share.streamlit.io> → sign in with GitHub → **New app**.
3. Pick the repo, branch `master`, main file `app.py` → **Deploy**.
4. You get a public `https://<app>.streamlit.app` URL.

> Free tier RAM (~1 GB) means long/large videos may crash the analysis step.
> Prefer the **From URL** input or short clips here, or use Hugging Face Spaces.

---

## Notes

- **URL input**: users can paste a video link instead of uploading. The server
  downloads it with `yt-dlp` (which uses ffmpeg to merge streams). This avoids
  pushing multi-GB files through the browser. Only public, supported links work.
- **Updating a deployment**: commit your changes and `git push space master`
  (or `origin master`) again — both hosts rebuild on push.
- **Private/age-restricted sources** are not supported by the URL input (no
  cookies/login are configured), by design.
