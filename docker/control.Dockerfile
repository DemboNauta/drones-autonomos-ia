FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2

WORKDIR /app
COPY docker/control-requirements.txt .
RUN pip install --no-cache-dir --root-user-action=ignore -r control-requirements.txt

# El código se monta como volumen: editarlo no obliga a reconstruir la imagen.
ENV PYTHONPATH=/app/src PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["python", "-m"]
CMD ["drone_lab.control.hover"]
