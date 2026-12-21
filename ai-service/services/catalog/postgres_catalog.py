"""Versioned catalog and transactional publication queue for one Qdrant alias."""
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

from services.search.ranking import digest, identity


class CatalogConflict(Exception):
    pass


def postgres_catalog():
    """The catalog store named by CATALOG_DATABASE_URL."""
    import config
    if not config.CATALOG_DATABASE_URL:
        raise CatalogConflict("Set CATALOG_DATABASE_URL to a PostgreSQL database.")
    return Catalog(config.CATALOG_DATABASE_URL, config.COLLECTION_NAME + "_active")


class Catalog:
    def __init__(self, url, namespace):
        self.url, self.namespace = url, namespace

    def connect(self):
        return psycopg.connect(self.url, autocommit=True, connect_timeout=5)

    def initialize(self):
        with self.connect() as db, db.transaction():
            db.execute(Path(__file__).with_name("catalog.sql").read_text())
            db.execute("INSERT INTO catalog_heads(namespace) VALUES (%s) ON CONFLICT DO NOTHING",
                       (self.namespace,))

    @staticmethod
    def load(db, revision):
        meta = db.execute("SELECT members, product_count FROM catalog_versions WHERE revision=%s",
                          (revision,)).fetchone()
        if not meta:
            raise CatalogConflict("Unknown catalog revision.")
        members, count = meta
        rows = db.execute("""
            WITH RECURSIVE lineage AS (
                SELECT revision, parent_revision, depth FROM catalog_versions WHERE revision=%s
                UNION ALL
                SELECT v.revision, v.parent_revision, v.depth
                FROM catalog_versions v JOIN lineage l ON v.revision=l.parent_revision AND v.depth<l.depth
            )
            SELECT p.supplier_id, p.product FROM lineage l JOIN catalog_products p USING (revision)
            ORDER BY l.depth, p.position
        """, (revision,))
        latest = dict(rows)
        products = [latest[key] for key in members] if members is not None else list(latest.values())
        if len(products) != count or digest(products) != revision:
            raise ValueError("Stored catalog does not match staged revision")
        return products

    def stage(self, products):
        revision = digest(products)
        items = {identity(row): row for row in products}
        if not items or len(items) != len(products):
            raise ValueError("A catalog requires nonempty, unique supplier IDs")
        with self.connect() as db, db.transaction():
            head = db.execute("SELECT staged FROM catalog_heads WHERE namespace=%s FOR UPDATE",
                              (self.namespace,)).fetchone()
            if not head:
                raise CatalogConflict("Initialize the catalog database before uploading.")
            parent = head[0]
            if revision == parent:
                return revision
            changed, depth = items, 0
            if parent:
                previous_depth, = db.execute("SELECT depth FROM catalog_versions WHERE revision=%s",
                                             (parent,)).fetchone()
                if previous_depth < 8:
                    old = {identity(row): row for row in self.load(db, parent)}
                    delta = {key: row for key, row in items.items()
                             if key not in old or digest(old[key]) != digest(row)}
                    if len(delta) * 2 < len(items):
                        changed, depth = delta, previous_depth + 1
            created = db.execute("""INSERT INTO catalog_versions
                                    (revision, product_count, parent_revision, members, depth)
                                    VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING revision""",
                                 (revision, len(products), parent if depth else None,
                                  list(items) if depth else None, depth)).fetchone()
            if created and changed:
                with db.cursor().copy("COPY catalog_products(revision, supplier_id, position, product) FROM STDIN") as cp:
                    for position, (key, item) in enumerate(changed.items()):
                        cp.write_row((revision, key, position, Jsonb(item)))
            db.execute("UPDATE catalog_heads SET staged=%s WHERE namespace=%s", (revision, self.namespace))
        return revision

    @contextmanager
    def publisher(self):
        # Session lock spans the external write, but no SQL transaction stays open during inference.
        with self.connect() as db:
            locked, = db.execute("SELECT pg_try_advisory_lock(hashtextextended(%s, 0))",
                                 (self.namespace,)).fetchone()
            if not locked:
                raise CatalogConflict("Another publisher is running. Retry after it finishes.")
            yield db

    def enqueue(self, db, revision, rollback):
        with db.transaction():
            head = db.execute("SELECT staged FROM catalog_heads WHERE namespace=%s FOR UPDATE",
                              (self.namespace,)).fetchone()
            if not head or not head[0]:
                raise CatalogConflict("Upload a catalog before indexing.")
            if rollback:
                exists = db.execute("""SELECT 1 FROM catalog_jobs WHERE namespace=%s AND revision=%s
                                       AND state='done'""", (self.namespace, revision)).fetchone()
                if not exists:
                    raise CatalogConflict("Choose a previously published revision.")
                db.execute("UPDATE catalog_heads SET staged=%s WHERE namespace=%s", (revision, self.namespace))
            elif revision and revision != head[0]:
                raise CatalogConflict("Another upload replaced this catalog. Upload your file again.")
            revision = revision or head[0]
            db.execute("""UPDATE catalog_jobs SET state='superseded'
                          WHERE namespace=%s AND state='pending' AND revision<>%s""",
                       (self.namespace, revision))
            return db.execute("""INSERT INTO catalog_jobs(namespace, revision, state) VALUES (%s,%s,'pending')
                          ON CONFLICT (namespace) WHERE state='pending' DO UPDATE SET available_at=now() RETURNING id""",
                       (self.namespace, revision)).fetchone()[0]

    def submit(self, revision, rollback=False):
        with self.publisher() as db:
            return self.enqueue(db, revision, rollback)

    def jobs(self, job_id=None):
        with self.connect() as db:
            db.row_factory = psycopg.rows.dict_row
            return db.execute("""SELECT j.id,j.revision,j.state,j.attempts,j.created_at,j.completed_at,
                                   j.error_type,j.report,h.active=j.revision AS active
                                   FROM catalog_jobs j JOIN catalog_heads h USING(namespace)
                                   WHERE j.namespace=%s AND (%s::bigint IS NULL OR j.id=%s)
                                   ORDER BY j.id DESC LIMIT 20""", (self.namespace, job_id, job_id)).fetchall()

    def process(self, publish, revision=None, *, retry=False, rollback=False):
        with self.publisher() as db:
            if not retry:
                self.enqueue(db, revision, rollback)
            job = db.execute("""UPDATE catalog_jobs SET attempts=attempts+1
                                WHERE namespace=%s AND state='pending' AND available_at<=now()
                                RETURNING id, revision, attempts""", (self.namespace,)).fetchone()
            if not job:
                return None
            job_id, revision, attempts = job
            try:
                products = self.load(db, revision)
                report = publish(products)
                with db.transaction():
                    db.execute("""UPDATE catalog_heads SET active=%s, collection=%s WHERE namespace=%s""",
                               (revision, report["collection"], self.namespace))
                    db.execute("""UPDATE catalog_jobs SET state='done', completed_at=now(), error_type=NULL, report=%s
                                  WHERE id=%s""", (Jsonb(report),job_id))
                return dict(report, revision=revision, job_id=job_id)
            except Exception as exc:
                db.execute("""UPDATE catalog_jobs SET state=%s, error_type=%s,
                              available_at=now() + %s * interval '1 second' WHERE id=%s AND state='pending'""",
                           ("failed" if attempts >= 5 else "pending", type(exc).__name__,
                            min(60, 2 ** min(attempts, 6)), job_id))
                raise

    def status(self):
        with self.connect() as db:
            db.row_factory = psycopg.rows.dict_row
            return db.execute("""SELECT h.*, j.state, j.attempts, j.error_type, j.revision AS requested
                                 FROM catalog_heads h LEFT JOIN LATERAL (
                                     SELECT * FROM catalog_jobs WHERE namespace=h.namespace ORDER BY id DESC LIMIT 1
                                 ) j ON true WHERE h.namespace=%s""", (self.namespace,)).fetchone()
