FROM python:3.12-slim
WORKDIR /usr/src/app

COPY pyproject.toml README.md ./
COPY lifelines_transform lifelines_transform
COPY meta meta
RUN pip install --no-cache-dir .

ENTRYPOINT ["python", "-m", "lifelines_transform.main"]
