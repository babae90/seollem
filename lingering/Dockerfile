# Streamlit Community Cloud 가 아닌 곳(Google Cloud Run, Render, 내 서버 등)에 올릴 때 쓰는 설정.
# 팀원 공유는 docker-compose.yml 을 쓴다 (docker compose up --build: PostgreSQL + init.sql + 앱).
# 비밀 설정은 이미지에 넣지 말고, 실행할 때 /app/.streamlit/secrets.toml 로 마운트하거나
# 환경 변수 DATABASE_URL 로 넘깁니다 (README '다른 서버에 올리기' 참고).
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8080
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# 와인 데이터가 이미지에 들어 있어야 한다 (wine_spike 폴더에서 python lingering\tools\prepare_deploy.py 먼저 실행)
RUN test -f deploy_data/spike/meta/items_meta.csv || \
    (echo "deploy_data 가 없어요. wine_spike 폴더에서 python lingering/tools/prepare_deploy.py 를 먼저 실행하세요." && exit 1)
EXPOSE 8080
CMD ["sh", "-c", "streamlit run app.py --server.port=${PORT} --server.address=0.0.0.0 --server.headless=true"]
