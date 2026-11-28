#!/bin/bash
# Executado automaticamente pelo LocalStack após o boot.
# Cria os recursos AWS necessários para desenvolvimento local.

set -euo pipefail

REGION="us-east-1"
ENDPOINT="http://localhost:4566"
PROJECT="toy-data-project"
TOPIC_NAME="${PROJECT}-temperature"
QUEUE_NAME="${PROJECT}-temperature-queue"
DLQ_NAME="${PROJECT}-temperature-dlq"
BUCKET="${PROJECT}-data-lake"
HOT_QUEUE_NAME="${PROJECT}-hot-path-queue"
HOT_TABLE="${PROJECT}-readings-hot"

echo ">>> Creating S3 bucket: ${BUCKET}"
awslocal s3 mb "s3://${BUCKET}" --region "${REGION}"

echo ">>> Creating SQS DLQ: ${DLQ_NAME}"
DLQ_URL=$(awslocal sqs create-queue \
  --queue-name "${DLQ_NAME}" \
  --attributes MessageRetentionPeriod=1209600 \
  --query QueueUrl --output text)

DLQ_ARN=$(awslocal sqs get-queue-attributes \
  --queue-url "${DLQ_URL}" \
  --attribute-names QueueArn \
  --query Attributes.QueueArn --output text)

echo ">>> Creating SQS Queue: ${QUEUE_NAME}"
QUEUE_URL=$(awslocal sqs create-queue \
  --queue-name "${QUEUE_NAME}" \
  --attributes \
    VisibilityTimeout=360 \
    MessageRetentionPeriod=604800 \
    RedrivePolicy="{\"deadLetterTargetArn\":\"${DLQ_ARN}\",\"maxReceiveCount\":\"3\"}" \
  --query QueueUrl --output text)

QUEUE_ARN=$(awslocal sqs get-queue-attributes \
  --queue-url "${QUEUE_URL}" \
  --attribute-names QueueArn \
  --query Attributes.QueueArn --output text)

echo ">>> Creating SNS Topic: ${TOPIC_NAME}"
TOPIC_ARN=$(awslocal sns create-topic \
  --name "${TOPIC_NAME}" \
  --query TopicArn --output text)

echo ">>> Subscribing SQS to SNS (raw delivery)"
awslocal sns subscribe \
  --topic-arn "${TOPIC_ARN}" \
  --protocol sqs \
  --notification-endpoint "${QUEUE_ARN}" \
  --attributes RawMessageDelivery=true

echo ">>> Creating hot path SQS queue: ${HOT_QUEUE_NAME}"
HOT_QUEUE_URL=$(awslocal sqs create-queue \
  --queue-name "${HOT_QUEUE_NAME}" \
  --attributes VisibilityTimeout=180,MessageRetentionPeriod=86400 \
  --query QueueUrl --output text)

HOT_QUEUE_ARN=$(awslocal sqs get-queue-attributes \
  --queue-url "${HOT_QUEUE_URL}" \
  --attribute-names QueueArn \
  --query Attributes.QueueArn --output text)

awslocal sns subscribe \
  --topic-arn "${TOPIC_ARN}" \
  --protocol sqs \
  --notification-endpoint "${HOT_QUEUE_ARN}" \
  --attributes RawMessageDelivery=true

echo ">>> Creating DynamoDB hot table: ${HOT_TABLE}"
awslocal dynamodb create-table \
  --table-name "${HOT_TABLE}" \
  --attribute-definitions AttributeName=sensor_id,AttributeType=S AttributeName=ts,AttributeType=N \
  --key-schema AttributeName=sensor_id,KeyType=HASH AttributeName=ts,KeyType=RANGE \
  --billing-mode PAY_PER_REQUEST > /dev/null

awslocal dynamodb update-time-to-live \
  --table-name "${HOT_TABLE}" \
  --time-to-live-specification Enabled=true,AttributeName=expires_at > /dev/null

echo ""
echo "✓ LocalStack resources ready"
echo "  SNS Topic ARN : ${TOPIC_ARN}"
echo "  SQS Queue URL : ${QUEUE_URL}"
echo "  SQS DLQ URL   : ${DLQ_URL}"
echo "  S3 Bucket     : s3://${BUCKET}"
echo "  Hot queue URL : ${HOT_QUEUE_URL}"
echo "  Hot table     : ${HOT_TABLE}"
