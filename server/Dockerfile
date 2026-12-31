FROM python:3.12-slim
# Keep this the same as the Archipelago the Frapelago app creates games with, or newer.
ARG ARCHIPELAGO=0.6.8
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
# Only the game server is needed: finished games carry their own data, so no game add-on is installed here.
RUN git clone -q --depth 1 --branch "$ARCHIPELAGO" https://github.com/ArchipelagoMW/Archipelago /archipelago \
    && cd /archipelago && rm -rf .git \
    && find worlds -mindepth 1 -maxdepth 1 -type d ! -name generic -exec rm -rf {} + \
    && grep -viE '^(kivy|kivymd|pymem|pyshortcuts)' requirements.txt > /tmp/requirements.txt \
    && pip install --no-cache-dir -r /tmp/requirements.txt \
    && mkdir -p Players  # it looks for this one, and it can't make it itself here
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py game.py ./
COPY site site
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOME=/data FRAPELAGO_DATA=/data ARCHIPELAGO_DIR=/archipelago
CMD ["python", "app.py"]
