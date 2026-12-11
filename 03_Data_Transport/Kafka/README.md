# Kafka

Runtime producer and consumer clients are implemented in [producer.py](./producer.py) and [consumer.py](./consumer.py). Topic names and schemas remain documented in [topics](./topics/) and [schemas](./schemas/).

The local broker is configured by the repository-root docker-compose.yml; production transport uses Azure Event Hubs through the Kafka protocol.
