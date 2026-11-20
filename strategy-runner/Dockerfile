FROM gcc:14-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends python3 && rm -rf /var/lib/apt/lists/*
COPY runner.py /opt/eventline/runner.py
USER 65534:65534
WORKDIR /tmp
ENTRYPOINT ["python3", "-u", "/opt/eventline/runner.py"]
