import { db } from './accounts.js';
const name = process.argv[2]?.toLowerCase();
if (!db || !name) throw new Error('Run inside the gateway with a registered username.');
const result = await db.query('UPDATE shoppers SET admin=true WHERE username=$1', [name]);
await db.end();
if (!result.rowCount) throw new Error('No such account');
console.log('Administrator enabled for', name);
