import 'dotenv/config';
import { configure } from './trace.js';
import { initialize } from './accounts.js';
import { app } from './app.js';

const port = process.env.PORT || 5000;
await configure();
await initialize();
const server = app.listen(port, () => console.log(`Facet gateway listening on port ${port}`));
// Finish in-flight requests before exiting so a deploy does not cut off searches.
process.once('SIGTERM', () => {
  server.close(() => process.exit(0));
  setTimeout(() => process.exit(1), 10000).unref();
});
