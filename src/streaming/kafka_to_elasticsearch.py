"""Consume anonymized Odoo rendez-vous aggregates into Elasticsearch."""

import argparse
import hashlib
import json
import os
import re
from datetime import date, datetime, timezone
from pathlib import Path

from elasticsearch import Elasticsearch
from kafka import KafkaConsumer


EXPECTED_FIELDS = {
    'date', 'centre_id', 'delegation_code', 'service', 'statut',
    'type_evenement', 'nombre',
}
CENTRE_ID_PATTERN = re.compile(r'^CSB-\d{3,}$')
ALLOWED_STATUS = {'en_attente', 'confirme', 'annule'}


def load_centres(reference_path):
    """Return the authoritative centre_id -> delegation_code mapping."""
    centres = {}
    with Path(reference_path).open(encoding='utf-8-sig', newline='') as source:
        import csv
        for row in csv.DictReader(source):
            centres[row['centre_id']] = int(row['delegation_code'])
    return centres


def validate_payload(payload, centres):
    """Return (is_valid, reason); reject all extra fields to protect privacy."""
    if not isinstance(payload, dict):
        return False, 'payload_not_object'
    if set(payload) != EXPECTED_FIELDS:
        return False, 'unexpected_or_missing_fields'
    if not isinstance(payload['date'], str):
        return False, 'date_not_string'
    try:
        date.fromisoformat(payload['date'])
    except ValueError:
        return False, 'invalid_date'
    if not isinstance(payload['centre_id'], str) or not CENTRE_ID_PATTERN.fullmatch(payload['centre_id']):
        return False, 'invalid_centre_id'
    if payload['centre_id'] not in centres:
        return False, 'unknown_centre_id'
    if isinstance(payload['delegation_code'], bool) or not isinstance(payload['delegation_code'], int):
        return False, 'invalid_delegation_code'
    if payload['delegation_code'] != centres[payload['centre_id']]:
        return False, 'incoherent_delegation_code'
    if not isinstance(payload['service'], str) or not payload['service']:
        return False, 'invalid_service'
    if payload['statut'] not in ALLOWED_STATUS:
        return False, 'invalid_statut'
    if payload['type_evenement'] != 'rendezvous':
        return False, 'invalid_type_evenement'
    if isinstance(payload['nombre'], bool) or not isinstance(payload['nombre'], int) or payload['nombre'] < 0:
        return False, 'invalid_nombre'
    return True, None


def message_id(payload):
    return '{date}|{centre_id}|{service}|{statut}'.format(**payload)


def reject(error_path, raw_message, reason):
    """Persist a non-identifying rejection record; never persist payload contents."""
    error_path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        'received_at': datetime.now(timezone.utc).isoformat(),
        'reason': reason,
        'payload_sha256': hashlib.sha256(raw_message).hexdigest(),
    }
    with error_path.open('a', encoding='utf-8') as destination:
        destination.write(json.dumps(record, sort_keys=True) + '\n')


def ensure_index(client, index):
    mapping = {
        'dynamic': 'strict',
        'properties': {
            'date': {'type': 'date'},
            'centre_id': {'type': 'keyword'},
            'delegation_code': {'type': 'integer'},
            'service': {'type': 'keyword'},
            'statut': {'type': 'keyword'},
            'type_evenement': {'type': 'keyword'},
            'nombre': {'type': 'integer'},
        },
    }
    if not client.indices.exists(index=index):
        client.indices.create(index=index, mappings=mapping)


def consume(args):
    centres = load_centres(args.reference_file)
    client = Elasticsearch(args.elasticsearch_url)
    client.info()
    ensure_index(client, args.index)
    consumer = KafkaConsumer(
        args.topic,
        bootstrap_servers=args.kafka_bootstrap_servers.split(','),
        group_id=args.group_id,
        auto_offset_reset='earliest',
        enable_auto_commit=False,
        value_deserializer=lambda value: value,
    )
    accepted = rejected = processed = 0
    try:
        for message in consumer:
            raw = message.value
            try:
                payload = json.loads(raw.decode('utf-8'))
            except (UnicodeDecodeError, json.JSONDecodeError):
                reject(args.error_file, raw, 'invalid_json')
                rejected += 1
            else:
                valid, reason = validate_payload(payload, centres)
                if not valid:
                    reject(args.error_file, raw, reason)
                    rejected += 1
                else:
                    client.index(index=args.index, id=message_id(payload), document=payload, refresh='wait_for')
                    accepted += 1
            consumer.commit()
            processed += 1
            if args.max_messages and processed >= args.max_messages:
                break
    finally:
        consumer.close()
    print(json.dumps({'accepted': accepted, 'rejected': rejected, 'processed': processed}, sort_keys=True))


def arguments():
    project_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--topic', default=os.getenv('KAFKA_TOPIC', 'sante.rendezvous.agreges'))
    parser.add_argument('--group-id', default=os.getenv('KAFKA_GROUP_ID', 'accessflow-rdv-elasticsearch-v1'))
    parser.add_argument('--kafka-bootstrap-servers', default=os.getenv('KAFKA_BOOTSTRAP_SERVERS', '127.0.0.1:9092'))
    parser.add_argument('--elasticsearch-url', default=os.getenv('ELASTICSEARCH_URL', 'http://127.0.0.1:9201'))
    parser.add_argument('--index', default=os.getenv('ELASTICSEARCH_INDEX', 'accessflow-activite-rdv-v1'))
    parser.add_argument('--reference-file', type=Path, default=project_root / 'results' / 'geographie' / 'centres_reference.csv')
    parser.add_argument('--error-file', type=Path, default=project_root / 'results' / 'streaming' / 'kafka_to_elasticsearch_errors.ndjson')
    parser.add_argument('--max-messages', type=int, default=0, help='0 means consume continuously.')
    return parser.parse_args()


if __name__ == '__main__':
    consume(arguments())
