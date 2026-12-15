FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py refcycle.py validation.py sensitivity.py version.py sobol_convergence_45C.csv sobol_metadata_45C.json ./
COPY makhnatch_2017_r134a.csv cabello_2015_r134a_sem_ihx.csv ./
EXPOSE 8501
CMD ["sh", "-c", "streamlit run app.py --server.port=${PORT:-8501} --server.address=0.0.0.0 --server.headless=true"]
