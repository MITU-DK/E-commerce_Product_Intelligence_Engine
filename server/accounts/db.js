import pg from 'pg';

export const db = process.env.ACCOUNTS_URL
  ? new pg.Pool({
      connectionString: process.env.ACCOUNTS_URL,
      connectionTimeoutMillis: 3000,
      statement_timeout: 5000,
    })
  : null;
db?.on('error', () => console.warn('Idle database connection lost'));

export async function initialize() {
  if (!db) return;
  await db.query(`
    CREATE TABLE IF NOT EXISTS shoppers (
      id uuid PRIMARY KEY, username text UNIQUE NOT NULL, salt text NOT NULL, password_hash bytea NOT NULL,
      admin boolean NOT NULL DEFAULT false, bucket text NOT NULL
    );
    CREATE TABLE IF NOT EXISTS sessions (
      digest text PRIMARY KEY, shopper uuid REFERENCES shoppers ON DELETE CASCADE, expires timestamptz NOT NULL
    );
    CREATE TABLE IF NOT EXISTS saved (
      shopper uuid REFERENCES shoppers ON DELETE CASCADE, product uuid NOT NULL, created timestamptz DEFAULT now(),
      PRIMARY KEY(shopper,product)
    );
    CREATE TABLE IF NOT EXISTS impressions (
      id uuid PRIMARY KEY, shopper uuid REFERENCES shoppers ON DELETE CASCADE, bucket text NOT NULL,
      products uuid[] NOT NULL, clicked uuid, created timestamptz DEFAULT now()
    );
    CREATE INDEX IF NOT EXISTS impression_time ON impressions(created);
    CREATE INDEX IF NOT EXISTS impression_user ON impressions(shopper,created);
    DELETE FROM impressions WHERE created < now()-interval '30 days';
  `);
}
