"""
Lead intake Lambda — normalises leads from multiple sources and upserts
them into the CRM database (companies → contacts → deals).

Supported sources (auto-detected):
  - Generic JSON  : { first_name, last_name, email, company, phone, source }
  - Meta Lead Ads : { entry: [{ changes: [{ value: { field_data: [...] } }] }] }
  - Google Ads    : { google_key, lead_data: { user_column_data: [...] } }
  - Batch import  : { leads: [ ...list of generic JSON objects... ] }
"""

import json
import os
import ssl
import boto3
import pg8000.native
from datetime import datetime

_conn = None
_secret = None


def _get_secret():
    global _secret
    if _secret:
        return _secret
    client = boto3.client('secretsmanager')
    resp = client.get_secret_value(SecretId=os.environ['DB_SECRET_ARN'])
    _secret = json.loads(resp['SecretString'])
    return _secret


def _get_conn():
    global _conn
    if _conn:
        try:
            _conn.run("SELECT 1")
            return _conn
        except Exception:
            _conn = None
    s = _get_secret()
    ctx = ssl.create_default_context()
    _conn = pg8000.native.Connection(
        user=s['username'],
        password=s['password'],
        host=os.environ['DB_HOST'],
        port=int(os.environ.get('DB_PORT', '5432')),
        database=os.environ.get('DB_NAME', 'crm'),
        ssl_context=ctx,
    )
    return _conn


def _resp(status, body):
    return {
        'statusCode': status,
        'headers': {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': '*',
        },
        'body': json.dumps(body),
    }


def lambda_handler(event, context):
    method = (event.get('requestContext', {}).get('http', {}).get('method') or 'POST').upper()
    if method == 'OPTIONS':
        return _resp(200, {})

    raw = event.get('body', '{}') or '{}'
    try:
        payload = json.loads(raw)
    except Exception:
        return _resp(400, {'error': 'Invalid JSON'})

    try:
        db = _get_conn()
        leads = _extract_leads(payload)
        results = [_ingest(db, lead) for lead in leads]
        inserted = sum(1 for r in results if r.get('created'))
        updated = len(results) - inserted
        return _resp(200, {'processed': len(results), 'inserted': inserted, 'updated': updated})
    except Exception as exc:
        global _conn
        _conn = None
        return _resp(500, {'error': str(exc)})


def _extract_leads(payload):
    # Batch import
    if 'leads' in payload:
        return payload['leads']

    # Meta Lead Ads
    if 'entry' in payload:
        leads = []
        for entry in payload.get('entry', []):
            for change in entry.get('changes', []):
                value = change.get('value', {})
                field_data = {f['name']: f['values'][0] for f in value.get('field_data', []) if f.get('values')}
                name = field_data.get('full_name', '')
                parts = name.split(' ', 1)
                leads.append({
                    'first_name': parts[0],
                    'last_name': parts[1] if len(parts) > 1 else '',
                    'email': field_data.get('email', ''),
                    'phone': field_data.get('phone_number', ''),
                    'company': field_data.get('company_name', ''),
                    'source': 'Meta Ads',
                })
        return leads

    # Google Ads
    if 'google_key' in payload:
        cols = {c['column_name']: c.get('string_value', '')
                for c in payload.get('lead_data', {}).get('user_column_data', [])}
        name = cols.get('Full Name', '')
        parts = name.split(' ', 1)
        return [{
            'first_name': parts[0],
            'last_name': parts[1] if len(parts) > 1 else '',
            'email': cols.get('Email', ''),
            'phone': cols.get('Phone Number', ''),
            'company': cols.get('Business Name', ''),
            'source': 'Google Ads',
        }]

    # Generic single JSON lead
    return [payload]


def _ingest(db, lead):
    email = (lead.get('email') or '').strip().lower()
    if not email:
        raise ValueError('email is required')

    first_name = (lead.get('first_name') or '').strip()
    last_name = (lead.get('last_name') or '').strip()
    company_name = (lead.get('company') or lead.get('company_name') or '').strip()
    phone = lead.get('phone', '')
    source = lead.get('source', 'Inbound')

    # Upsert company
    company_id = None
    if company_name:
        rows = db.run(
            """
            INSERT INTO companies (name, lead_source)
            VALUES (:name, :source)
            ON CONFLICT DO NOTHING
            RETURNING id
            """,
            name=company_name,
            source=_map_source(source),
        )
        if rows:
            company_id = rows[0][0]
        else:
            rows = db.run('SELECT id FROM companies WHERE name = :name', name=company_name)
            if rows:
                company_id = rows[0][0]

    # Upsert contact
    rows = db.run(
        """
        INSERT INTO contacts (company_id, first_name, last_name, email, phone)
        VALUES (:company_id, :first, :last, :email, :phone)
        ON CONFLICT (email) DO UPDATE SET
          first_name = EXCLUDED.first_name,
          last_name  = EXCLUDED.last_name,
          phone      = COALESCE(EXCLUDED.phone, contacts.phone),
          company_id = COALESCE(EXCLUDED.company_id, contacts.company_id)
        RETURNING id, (xmax = 0) AS is_insert
        """,
        company_id=company_id,
        first=first_name or email.split('@')[0],
        last=last_name or None,
        email=email,
        phone=phone or None,
    )
    contact_id = rows[0][0]
    is_new_contact = rows[0][1]

    # Create deal only if no open deal exists for this company/contact
    open_stages = ('Not Contacted', 'Active Outreach', 'Engaged',
                   'Meeting Scheduled', 'Meeting Completed – Qualified', 'Proposal Sent')
    existing = db.run(
        "SELECT id FROM deals WHERE primary_contact_id = :cid AND stage = ANY(:stages) LIMIT 1",
        cid=contact_id,
        stages=list(open_stages),
    )
    deal_created = False
    if not existing:
        company_label = company_name or email.split('@')[1].split('.')[0].title()
        db.run(
            """
            INSERT INTO deals
              (company_id, primary_contact_id, deal_name, stage, source)
            VALUES
              (:company_id, :contact_id, :deal_name, 'Not Contacted', :source)
            """,
            company_id=company_id,
            contact_id=contact_id,
            deal_name=f'Business Cloud Workspace for {company_label}',
            source=source,
        )
        deal_created = True

    return {'email': email, 'created': is_new_contact or deal_created}


def _map_source(raw):
    mapping = {
        'Meta Ads': 'Meta Ads',
        'Google Ads': 'Google Ads',
        'Website': 'Website',
        'Data Axle': 'Data Axle',
        'Referral': 'Referral',
        'LI': 'LI',
        'Cold email': 'Cold email',
    }
    return mapping.get(raw, 'Inbound')
