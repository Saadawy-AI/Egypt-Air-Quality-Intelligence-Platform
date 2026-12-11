# Transport Security

Shared Kafka TLS/SASL and Azure Event Hubs authentication configuration is implemented in [kafka_security.py](./kafka_security.py). Credentials remain in ignored environment files or managed identity. Spark-specific options remain in [Spark shared components](../../04_Big_Data_Processing/Shared_Components/spark/kafka_security.py).
