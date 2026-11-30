FROM python:3.11-slim

ENV APP_ENV=production PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/binh-an

RUN apt-get update \
    && apt-get install -y --no-install-recommends util-linux \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 binhan \
    && useradd --uid 10001 --gid binhan --create-home --shell /bin/sh binhan \
    && install -d -o binhan -g binhan -m 0750 /data \
    && chown binhan:binhan /srv/binh-an

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app/ app/
COPY data/ data/
COPY seed_data.py seed_extra.py set_admin_password.py ./
RUN install -d -o binhan -g binhan -m 0750 app/static/uploads

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=90s \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.getenv('PORT', '8000') + '/health', timeout=3).close()"

# Some hosts mount an empty /data owned by root. Fix the mount point, then run the app as binhan.
ENTRYPOINT ["sh", "-ec", "if [ \"$(id -u)\" = 0 ]; then chown 10001:10001 /data; export HOME=/home/binhan; exec setpriv --reuid=10001 --regid=10001 --clear-groups --no-new-privs -- \"$@\"; fi; exec \"$@\"", "--"]
CMD ["sh", "-ec", "exec uvicorn app.main:app --host 0.0.0.0 --port \"${PORT:-8000}\" --proxy-headers --forwarded-allow-ips=\"*\""]
