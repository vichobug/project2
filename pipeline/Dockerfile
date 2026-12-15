# One image for every pipeline step: Python + Java (for Spark) + the jars Spark
# needs to talk to S3 (hadoop-aws) and to write Iceberg tables.
FROM python:3.11-slim-bookworm

RUN apt-get update \
 && apt-get install -y --no-install-recommends openjdk-17-jre-headless curl ca-certificates procps \
 && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

# Spark 3.5.3 ships Hadoop 3.3.4, so hadoop-aws must be 3.3.4 with its matching AWS SDK.
ARG MAVEN=https://repo1.maven.org/maven2
RUN mkdir -p /opt/spark-jars && cd /opt/spark-jars \
 && curl -fsSLO $MAVEN/org/apache/iceberg/iceberg-spark-runtime-3.5_2.12/1.6.1/iceberg-spark-runtime-3.5_2.12-1.6.1.jar \
 && curl -fsSLO $MAVEN/org/apache/iceberg/iceberg-aws-bundle/1.6.1/iceberg-aws-bundle-1.6.1.jar \
 && curl -fsSLO $MAVEN/org/apache/hadoop/hadoop-aws/3.3.4/hadoop-aws-3.3.4.jar \
 && curl -fsSLO $MAVEN/com/amazonaws/aws-java-sdk-bundle/1.12.262/aws-java-sdk-bundle-1.12.262.jar

ENV SPARK_EXTRA_JARS=/opt/spark-jars/iceberg-spark-runtime-3.5_2.12-1.6.1.jar,/opt/spark-jars/iceberg-aws-bundle-1.6.1.jar,/opt/spark-jars/hadoop-aws-3.3.4.jar,/opt/spark-jars/aws-java-sdk-bundle-1.12.262.jar \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/pipeline

WORKDIR /app
