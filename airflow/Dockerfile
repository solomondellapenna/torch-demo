FROM apache/airflow:2.10.4-python3.12
USER root
COPY airflow/requirements.txt /requirements.txt
RUN chown airflow:root /requirements.txt
USER airflow
RUN pip install --no-cache-dir -r /requirements.txt
