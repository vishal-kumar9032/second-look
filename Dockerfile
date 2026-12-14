FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV SECONDLOOK_DATA=/tmp/secondlook_data
# Hugging Face Spaces expects 7860; Render passes $PORT.
EXPOSE 7860
CMD ["sh", "-c", "streamlit run app.py --server.port ${PORT:-7860} --server.address 0.0.0.0 --server.headless true"]
