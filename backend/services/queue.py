import json
import logging
from typing import Any, Callable, Dict

logger = logging.getLogger(__name__)

_connection = None
_channel = None


def _get_channel():
    global _connection, _channel
    if _channel is not None:
        return _channel
    try:
        import pika
        from backend.config.settings import get_settings

        settings = get_settings()
        params = pika.URLParameters(settings.RABBITMQ_URL)
        _connection = pika.BlockingConnection(params)
        _channel = _connection.channel()
        _channel.queue_declare(queue="ingestion", durable=True)
        _channel.queue_declare(queue="embedding", durable=True)
        return _channel
    except Exception as e:
        logger.warning(f"RabbitMQ unavailable: {e}")
        return None


def publish_task(queue: str, payload: Dict[str, Any]) -> bool:
    channel = _get_channel()
    if not channel:
        logger.info("RabbitMQ unavailable, processing synchronously")
        return False
    try:
        import pika

        channel.basic_publish(
            exchange="",
            routing_key=queue,
            body=json.dumps(payload),
            properties=pika.BasicProperties(delivery_mode=2),
        )
        logger.info(f"Published task to {queue}")
        return True
    except Exception as e:
        logger.error(f"Failed to publish: {e}")
        return False


def consume_tasks(queue: str, callback: Callable) -> None:
    channel = _get_channel()
    if not channel:
        logger.error("Cannot consume: RabbitMQ unavailable")
        return

    def _on_message(ch, method, properties, body):
        try:
            payload = json.loads(body)
            callback(payload)
            ch.basic_ack(delivery_tag=method.delivery_tag)
        except Exception as e:
            logger.error(f"Task processing error: {e}")
            ch.basic_nack(delivery_tag=method.delivery_tag, requeue=True)

    channel.basic_qos(prefetch_count=1)
    channel.basic_consume(queue=queue, on_message_callback=_on_message)
    logger.info(f"Consuming from {queue}")
    channel.start_consuming()
