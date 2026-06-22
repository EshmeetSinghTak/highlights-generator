# Hugging Face Space (Docker SDK). Installs the ffmpeg system binary and runs
# the Streamlit app on port 7860 (HF's default routed port).
FROM python:3.11-slim

# ffmpeg is required for audio extraction, the analysis proxy, and reel cutting.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# HF Spaces run containers as a non-root user (UID 1000); set one up so the
# app can write temp files / Streamlit's config without permission errors.
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

WORKDIR $HOME/app

COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

COPY --chown=user . .

EXPOSE 7860
CMD ["streamlit", "run", "app.py", \
     "--server.port=7860", "--server.address=0.0.0.0"]
