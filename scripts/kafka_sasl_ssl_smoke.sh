#!/usr/bin/env bash
set -euo pipefail
cat >/tmp/client.properties <<EOF
security.protocol=SASL_SSL
ssl.truststore.location=/etc/kafka/secrets/kafka.truststore.p12
ssl.truststore.password=${KAFKA_TLS_STORE_PASSWORD}
ssl.truststore.type=PKCS12
ssl.endpoint.identification.algorithm=https
sasl.mechanism=PLAIN
sasl.jaas.config=org.apache.kafka.common.security.plain.PlainLoginModule required username="airquality" password="${KAFKA_SASL_PASSWORD}";
EOF
echo "AUTH_TOPIC_LIST_BEGIN"
/opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:29092 --command-config /tmp/client.properties --list
echo "AUTH_TOPIC_LIST_PASS"
echo "RETENTION_CONFIG_BEGIN"
/opt/kafka/bin/kafka-configs.sh --bootstrap-server kafka:29092 --command-config /tmp/client.properties --entity-type topics --entity-name silver-batch-notifications --describe
topic="platform-audit-smoke-20261206"
cleanup() { /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:29092 --command-config /tmp/client.properties --delete --topic "$topic" >/dev/null 2>&1 || true; }
trap cleanup EXIT
/opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:29092 --command-config /tmp/client.properties --create --if-not-exists --topic "$topic" --partitions 1 --replication-factor 1
printf 'eg-air-quality-sasl-ssl-smoke\n' | /opt/kafka/bin/kafka-console-producer.sh --bootstrap-server kafka:29092 --producer.config /tmp/client.properties --topic "$topic"
/opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server kafka:29092 --consumer.config /tmp/client.properties --topic "$topic" --from-beginning --max-messages 1 --timeout-ms 15000
echo "KAFKA_SASL_SSL_PRODUCER_CONSUMER_PASS"
