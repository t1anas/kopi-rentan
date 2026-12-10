FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir flask
COPY . .
RUN rm -rf solusi data/*.db
ENV HOST=0.0.0.0 PORT=3000
EXPOSE 3000
CMD ["python", "app.py", "--reset"]
