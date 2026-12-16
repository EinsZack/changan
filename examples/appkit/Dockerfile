FROM python:3.12-slim-bookworm
WORKDIR /opt/app
COPY . /opt/app/
RUN python -m pip install --no-cache-dir --no-compile -r /opt/app/requirements.txt
RUN useradd --uid 10001 --create-home --shell /usr/sbin/nologin appuser
USER 10001:10001
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOME=/work TMPDIR=/tmp
ENTRYPOINT ["python3", "-u", "/opt/app/runner.py"]
