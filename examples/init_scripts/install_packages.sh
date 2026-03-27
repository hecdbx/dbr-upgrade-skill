#!/bin/bash
# Init script for DBR 12.2 cluster — installs custom packages

pip install pyodbc==4.0.35
pip install great-expectations==0.15.50
pip install azure-storage-blob==12.14.0

# System-level dependencies
apt-get update && apt-get install -y libodbc1 unixodbc-dev

# Custom JAR installation
cp /dbfs/jars/custom-udf.jar /databricks/jars/
cp /dbfs/jars/kafka-connector.jar /databricks/jars/

# Environment setup
export JAVA_HOME=/usr/lib/jvm/java-8-openjdk-amd64
export CUSTOM_LIB_PATH=/dbfs/mnt/libs/
