import 'dotenv/config';
import { configure } from './trace.js';
import { initialize } from './accounts.js';
import { app } from './app.js';

const port = process.env.PORT || 5000;
await configure();
await initialize();
app.listen(port, () => console.log(`Catalog gateway listening on port ${port}`));
