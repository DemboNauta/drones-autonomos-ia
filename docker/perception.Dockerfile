# Ubuntu 24.04 y no python:slim: los bindings de Gazebo solo se publican como paquetes de Ubuntu.
FROM ubuntu:24.04@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09

ADD https://packages.osrfoundation.org/gazebo.gpg /usr/share/keyrings/gazebo.gpg
RUN chmod 644 /usr/share/keyrings/gazebo.gpg \
 && apt-get update -qq && apt-get install -y -qq --no-install-recommends ca-certificates \
 && echo "deb [arch=amd64 signed-by=/usr/share/keyrings/gazebo.gpg] http://packages.osrfoundation.org/gazebo/ubuntu-stable noble main" > /etc/apt/sources.list.d/gazebo.list \
 && apt-get update -qq \
 && apt-get install -y -qq --no-install-recommends python3-venv python3-gz-transport13 python3-gz-msgs10 libgl1 libglib2.0-0t64 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY docker/perception-requirements.txt .
# --system-site-packages deja ver los bindings de Gazebo instalados con apt.
RUN python3 -m venv --system-site-packages /venv \
 && /venv/bin/pip install --no-cache-dir -r perception-requirements.txt

# Capa aparte: cambiarla no obliga a volver a descargar PyTorch.
RUN /venv/bin/pip install --no-cache-dir pytest==8.4.2

ENV PATH=/venv/bin:$PATH PYTHONPATH=/app/src PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    YOLO_OFFLINE=true YOLO_CONFIG_DIR=/tmp
ENTRYPOINT ["python", "-m"]
CMD ["drone_lab.perception.watch"]
