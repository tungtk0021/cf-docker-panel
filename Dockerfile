# Only the runtime: the code is mounted from the project folder.
FROM python:3.13-alpine
RUN apk add --no-cache docker-cli docker-cli-buildx docker-cli-compose openssl tzdata
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
CMD ["python", "-m", "panel.server"]
