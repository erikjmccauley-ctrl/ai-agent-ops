import json
import os
import ssl
import boto3
import pg8000.native
from datetime import date, datetime

_conn = None
_secret = None
_schema_ready = False

DEAL_COLS = [
    'id', 'company_id', 'primary_contact_id', 'deal_name', 'stage',
    'implementation_fee', 'monthly_fee', 'probability', 'lead_score',
    'primary_pain', 'urgency', 'attempt_count', 'last_activity_at',
    'next_action', 'next_action_date', 'expected_close_date',
    'closed_date', 'closed_reason', 'source', 'created_at',
]

COMPANY_COLS = [
    'id', 'name', 'domain', 'vertical', 'geo_city', 'geo_state',
    'employee_band', 'tech_stack_notes', 'icp_fit', 'lead_source',
    'owner', 'created_at',
]

CONTACT_COLS = [
    'id', 'company_id', 'first_name', 'last_name', 'title', 'email',
    'phone', 'linkedin_url', 'relationship_status', 'created_at',
]

ACTIVITY_COLS = [
    'id', 'company_id', 'contact_id', 'deal_id', 'type', 'direction',
    'timestamp', 'summary', 'outcome',
]


def _get_secret():
    global _secret
    if _secret:
        return _secret
    client = boto3.client('secretsmanager')
    resp = client.get_secret_value(SecretId=os.environ['DB_SECRET_ARN'])
    _secret = json.loads(resp['SecretString'])
    return _secret


def _get_conn():
    global _conn, _schema_ready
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
    if not _schema_ready:
        _init_schema(_conn)
        _schema_ready = True
    return _conn


def _init_schema(db):
    db.run("CREATE EXTENSION IF NOT EXISTS pgcrypto")
    db.run("""
        CREATE TABLE IF NOT EXISTS companies (
          id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          name           TEXT NOT NULL,
          domain         TEXT,
          vertical       TEXT,
          geo_city       TEXT,
          geo_state      TEXT,
          employee_band  TEXT,
          tech_stack_notes TEXT,
          icp_fit        TEXT,
          lead_source    TEXT,
          owner          TEXT NOT NULL DEFAULT 'erik',
          created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
    """)
    db.run("""
        CREATE TABLE IF NOT EXISTS contacts (
          id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          company_id          UUID REFERENCES companies(id),
          first_name          TEXT NOT NULL,
          last_name           TEXT,
          title               TEXT,
          email               TEXT UNIQUE NOT NULL,
          phone               TEXT,
          linkedin_url        TEXT,
          relationship_status TEXT NOT NULL DEFAULT 'New',
          created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
    """)
    db.run("""
        CREATE TABLE IF NOT EXISTS deals (
          id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          company_id           UUID REFERENCES companies(id),
          primary_contact_id   UUID REFERENCES contacts(id),
          deal_name            TEXT NOT NULL,
          stage                TEXT NOT NULL DEFAULT 'Not Contacted',
          implementation_fee   NUMERIC(10,2),
          monthly_fee          NUMERIC(10,2),
          probability          NUMERIC(3,2),
          lead_score           INT,
          primary_pain         TEXT,
          urgency              TEXT,
          attempt_count        INT NOT NULL DEFAULT 0,
          last_activity_at     TIMESTAMPTZ,
          next_action          TEXT,
          next_action_date     DATE,
          expected_close_date  DATE,
          closed_date          DATE,
          closed_reason        TEXT,
          source               TEXT,
          created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
    """)
    db.run("""
        CREATE TABLE IF NOT EXISTS activities (
          id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          company_id  UUID REFERENCES companies(id),
          contact_id  UUID REFERENCES contacts(id),
          deal_id     UUID REFERENCES deals(id),
          type        TEXT,
          direction   TEXT,
          timestamp   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          summary     TEXT,
          outcome     TEXT
        )
    """)
    db.run("CREATE INDEX IF NOT EXISTS idx_deals_stage ON deals(stage)")
    db.run("CREATE INDEX IF NOT EXISTS idx_deals_next_action_date ON deals(next_action_date)")
    db.run("CREATE INDEX IF NOT EXISTS idx_deals_lead_score ON deals(lead_score)")
    db.run("CREATE INDEX IF NOT EXISTS idx_contacts_email ON contacts(email)")
    db.run("CREATE INDEX IF NOT EXISTS idx_activities_deal_id ON activities(deal_id)")


def _ok(body, status=200):
    return {
        'statusCode': status,
        'headers': {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': '*',
            'Access-Control-Allow-Headers': 'Content-Type',
            'Access-Control-Allow-Methods': 'GET,POST,PATCH,OPTIONS',
        },
        'body': json.dumps(body, default=_serial),
    }


def _err(status, msg):
    return {
        'statusCode': status,
        'headers': {'Access-Control-Allow-Origin': '*'},
        'body': json.dumps({'error': msg}),
    }


def _serial(obj):
    if isinstance(obj, (date, datetime)):
        return obj.isoformat()
    raise TypeError(f'Not serializable: {type(obj)}')


def lambda_handler(event, context):
    method = (event.get('requestContext', {}).get('http', {}).get('method') or 'GET').upper()
    path = event.get('rawPath', '/')
    qs = event.get('queryStringParameters') or {}

    if method == 'OPTIONS':
        return _ok({})

    body = {}
    if event.get('body'):
        try:
            body = json.loads(event['body'])
        except Exception:
            return _err(400, 'Invalid JSON body')

    try:
        db = _get_conn()
        return _route(db, method, path, qs, body)
    except Exception as exc:
        global _conn
        _conn = None
        return _err(500, str(exc))


def _route(db, method, path, qs, body):
    parts = [p for p in path.strip('/').split('/') if p]

    if parts == ['deals'] and method == 'GET':
        return _ok(_get_deals(db, qs))
    if parts == ['deals'] and method == 'POST':
        return _ok(_create_deal(db, body), 201)
    if len(parts) == 2 and parts[0] == 'deals' and method == 'GET':
        return _ok(_get_deal(db, parts[1]))
    if len(parts) == 2 and parts[0] == 'deals' and method == 'PATCH':
        return _ok(_update_deal(db, parts[1], body))

    if parts == ['companies'] and method == 'POST':
        return _ok(_create_company(db, body), 201)
    if len(parts) == 2 and parts[0] == 'companies' and method == 'GET':
        return _ok(_get_company(db, parts[1]))
    if len(parts) == 2 and parts[0] == 'companies' and method == 'PATCH':
        return _ok(_update_company(db, parts[1], body))

    if parts == ['contacts'] and method == 'POST':
        return _ok(_create_contact(db, body), 201)
    if len(parts) == 2 and parts[0] == 'contacts' and method == 'GET':
        return _ok(_get_contact(db, parts[1]))
    if len(parts) == 2 and parts[0] == 'contacts' and method == 'PATCH':
        return _ok(_update_contact(db, parts[1], body))

    if parts == ['activities'] and method == 'POST':
        return _ok(_create_activity(db, body), 201)
    if parts == ['activities'] and method == 'GET':
        return _ok(_get_activities(db, qs))

    return _err(404, 'Not found')


# ── Deals ──────────────────────────────────────────────────────────────────────

def _get_deals(db, qs):
    where = '1=1'
    params = {}
    if qs.get('today') == 'true':
        where = "d.next_action_date <= CURRENT_DATE AND d.stage NOT IN ('Closed Won', 'Closed Lost')"
    elif qs.get('hot') == 'true':
        where = "d.stage IN ('Meeting Scheduled', 'Meeting Completed – Qualified', 'Proposal Sent') AND d.lead_score >= 4"
    elif qs.get('stage'):
        where = 'd.stage = :stage'
        params['stage'] = qs['stage']

    rows = db.run(
        f"""
        SELECT
          d.id, d.deal_name, d.stage, d.implementation_fee, d.monthly_fee,
          d.lead_score, d.primary_pain, d.urgency, d.attempt_count,
          d.last_activity_at, d.next_action, d.next_action_date,
          d.expected_close_date, d.source, d.created_at,
          co.name  AS company_name,
          co.vertical AS company_vertical,
          co.icp_fit,
          co.geo_city,
          co.geo_state,
          c.first_name || ' ' || COALESCE(c.last_name, '') AS contact_name,
          c.title AS contact_title,
          c.email AS contact_email
        FROM deals d
        LEFT JOIN companies co ON co.id = d.company_id
        LEFT JOIN contacts  c  ON c.id  = d.primary_contact_id
        WHERE {where}
        ORDER BY d.next_action_date ASC NULLS LAST, d.lead_score DESC NULLS LAST
        """,
        **params,
    )
    cols = [
        'id', 'deal_name', 'stage', 'implementation_fee', 'monthly_fee',
        'lead_score', 'primary_pain', 'urgency', 'attempt_count',
        'last_activity_at', 'next_action', 'next_action_date',
        'expected_close_date', 'source', 'created_at',
        'company_name', 'company_vertical', 'icp_fit', 'geo_city', 'geo_state',
        'contact_name', 'contact_title', 'contact_email',
    ]
    return [dict(zip(cols, r)) for r in rows]


def _get_deal(db, deal_id):
    rows = db.run(
        f"SELECT {', '.join(DEAL_COLS)} FROM deals WHERE id = :id",
        id=deal_id,
    )
    if not rows:
        raise ValueError('Deal not found')
    return dict(zip(DEAL_COLS, rows[0]))


def _create_deal(db, body):
    rows = db.run(
        """
        INSERT INTO deals
          (company_id, primary_contact_id, deal_name, stage,
           implementation_fee, monthly_fee, lead_score,
           primary_pain, urgency, next_action, next_action_date, source)
        VALUES
          (:company_id, :contact_id, :deal_name, :stage,
           :impl_fee, :monthly_fee, :lead_score,
           :pain, :urgency, :next_action, :next_action_date, :source)
        RETURNING id, deal_name, stage, created_at
        """,
        company_id=body.get('company_id'),
        contact_id=body.get('primary_contact_id'),
        deal_name=body['deal_name'],
        stage=body.get('stage', 'Not Contacted'),
        impl_fee=body.get('implementation_fee'),
        monthly_fee=body.get('monthly_fee'),
        lead_score=body.get('lead_score'),
        pain=body.get('primary_pain'),
        urgency=body.get('urgency'),
        next_action=body.get('next_action'),
        next_action_date=body.get('next_action_date'),
        source=body.get('source'),
    )
    return dict(zip(['id', 'deal_name', 'stage', 'created_at'], rows[0]))


def _update_deal(db, deal_id, body):
    allowed = {
        'stage', 'implementation_fee', 'monthly_fee', 'lead_score',
        'primary_pain', 'urgency', 'next_action', 'next_action_date',
        'attempt_count', 'closed_reason', 'expected_close_date',
        'closed_date', 'primary_contact_id',
    }
    updates = {k: v for k, v in body.items() if k in allowed}
    if not updates:
        raise ValueError('No valid fields to update')

    set_clause = ', '.join(f'{k} = :{k}' for k in updates)
    if updates.get('stage') in ('Closed Won', 'Closed Lost'):
        set_clause += ', closed_date = CURRENT_DATE'

    rows = db.run(
        f'UPDATE deals SET {set_clause}, last_activity_at = NOW() WHERE id = :_id RETURNING id, stage',
        _id=deal_id,
        **updates,
    )
    if not rows:
        raise ValueError('Deal not found')
    return {'id': rows[0][0], 'stage': rows[0][1]}


# ── Companies ──────────────────────────────────────────────────────────────────

def _create_company(db, body):
    rows = db.run(
        """
        INSERT INTO companies
          (name, domain, vertical, geo_city, geo_state,
           employee_band, tech_stack_notes, icp_fit, lead_source, owner)
        VALUES
          (:name, :domain, :vertical, :city, :state,
           :band, :tech, :icp, :source, :owner)
        ON CONFLICT DO NOTHING
        RETURNING id, name
        """,
        name=body['name'],
        domain=body.get('domain'),
        vertical=body.get('vertical'),
        city=body.get('geo_city'),
        state=body.get('geo_state'),
        band=body.get('employee_band'),
        tech=body.get('tech_stack_notes'),
        icp=body.get('icp_fit'),
        source=body.get('lead_source'),
        owner=body.get('owner', 'erik'),
    )
    if rows:
        return {'id': rows[0][0], 'name': rows[0][1]}
    # ON CONFLICT hit — look up existing
    rows = db.run('SELECT id, name FROM companies WHERE name = :name', name=body['name'])
    return {'id': rows[0][0], 'name': rows[0][1]}


def _get_company(db, company_id):
    rows = db.run(
        f"SELECT {', '.join(COMPANY_COLS)} FROM companies WHERE id = :id",
        id=company_id,
    )
    if not rows:
        raise ValueError('Company not found')
    return dict(zip(COMPANY_COLS, rows[0]))


def _update_company(db, company_id, body):
    allowed = {'name', 'domain', 'vertical', 'geo_city', 'geo_state',
               'employee_band', 'tech_stack_notes', 'icp_fit', 'lead_source'}
    updates = {k: v for k, v in body.items() if k in allowed}
    if not updates:
        raise ValueError('No valid fields to update')
    set_clause = ', '.join(f'{k} = :{k}' for k in updates)
    rows = db.run(
        f'UPDATE companies SET {set_clause} WHERE id = :_id RETURNING id',
        _id=company_id,
        **updates,
    )
    if not rows:
        raise ValueError('Company not found')
    return {'id': rows[0][0]}


# ── Contacts ───────────────────────────────────────────────────────────────────

def _create_contact(db, body):
    rows = db.run(
        """
        INSERT INTO contacts
          (company_id, first_name, last_name, title, email,
           phone, linkedin_url, relationship_status)
        VALUES
          (:company_id, :first, :last, :title, :email,
           :phone, :li, :status)
        ON CONFLICT (email) DO UPDATE SET
          first_name = EXCLUDED.first_name,
          last_name  = EXCLUDED.last_name,
          title      = EXCLUDED.title,
          company_id = COALESCE(EXCLUDED.company_id, contacts.company_id)
        RETURNING id, email
        """,
        company_id=body.get('company_id'),
        first=body['first_name'],
        last=body.get('last_name'),
        title=body.get('title'),
        email=body['email'],
        phone=body.get('phone'),
        li=body.get('linkedin_url'),
        status=body.get('relationship_status', 'New'),
    )
    return {'id': rows[0][0], 'email': rows[0][1]}


def _get_contact(db, contact_id):
    rows = db.run(
        f"SELECT {', '.join(CONTACT_COLS)} FROM contacts WHERE id = :id",
        id=contact_id,
    )
    if not rows:
        raise ValueError('Contact not found')
    return dict(zip(CONTACT_COLS, rows[0]))


def _update_contact(db, contact_id, body):
    allowed = {'relationship_status', 'title', 'phone', 'linkedin_url', 'company_id'}
    updates = {k: v for k, v in body.items() if k in allowed}
    if not updates:
        raise ValueError('No valid fields to update')
    set_clause = ', '.join(f'{k} = :{k}' for k in updates)
    rows = db.run(
        f'UPDATE contacts SET {set_clause} WHERE id = :_id RETURNING id',
        _id=contact_id,
        **updates,
    )
    if not rows:
        raise ValueError('Contact not found')
    return {'id': rows[0][0]}


# ── Activities ─────────────────────────────────────────────────────────────────

def _create_activity(db, body):
    rows = db.run(
        """
        INSERT INTO activities
          (company_id, contact_id, deal_id, type,
           direction, summary, outcome)
        VALUES
          (:company_id, :contact_id, :deal_id, :type,
           :direction, :summary, :outcome)
        RETURNING id
        """,
        company_id=body.get('company_id'),
        contact_id=body.get('contact_id'),
        deal_id=body.get('deal_id'),
        type=body['type'],
        direction=body.get('direction', 'Outbound'),
        summary=body.get('summary'),
        outcome=body.get('outcome'),
    )
    if body.get('deal_id'):
        db.run(
            'UPDATE deals SET last_activity_at = NOW(), attempt_count = attempt_count + 1 WHERE id = :id',
            id=body['deal_id'],
        )
    return {'id': rows[0][0]}


def _get_activities(db, qs):
    if qs.get('deal_id'):
        rows = db.run(
            f"SELECT {', '.join(ACTIVITY_COLS)} FROM activities WHERE deal_id = :id ORDER BY timestamp DESC LIMIT 50",
            id=qs['deal_id'],
        )
    elif qs.get('company_id'):
        rows = db.run(
            f"SELECT {', '.join(ACTIVITY_COLS)} FROM activities WHERE company_id = :id ORDER BY timestamp DESC LIMIT 50",
            id=qs['company_id'],
        )
    else:
        rows = db.run(
            f"SELECT {', '.join(ACTIVITY_COLS)} FROM activities ORDER BY timestamp DESC LIMIT 50",
        )
    return [dict(zip(ACTIVITY_COLS, r)) for r in rows]
