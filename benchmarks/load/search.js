// k6 load test for POST /search. Usage:
//   k6 run -e BASE=http://127.0.0.1:8000 -e VUS=8 -e DURATION=40s -e OUT=benchmarks/load-latest.json \
//          -e MODE=unique benchmarks/load/search.js
// MODE=unique varies every query so the Redis result cache cannot answer; MODE=mixed repeats a
// small set of queries the way real traffic does. QUERIES=/path/list.json replays real queries from a JSON
// array of strings, each at most once per run while they last. Sends X-Facet so it also works through the gateway.
import http from 'k6/http';
import { check } from 'k6';
import exec from 'k6/execution';
import { SharedArray } from 'k6/data';

const BASE = __ENV.BASE || 'http://127.0.0.1:8000';
const MODE = __ENV.MODE || 'unique';
const PATH = __ENV.PATH_PREFIX || '';
const BRANDS = ['HP', 'Dell', 'Lenovo', 'Asus', 'Acer'];
const CPUS = ['Intel i5', 'Intel i7', 'Ryzen 7', 'Ryzen 5', 'Intel i3'];
const RAMS = ['8GB', '16GB', '32GB'];
const PANELS = ['OLED', 'IPS', 'touch', 'matte'];

export const options = {
  scenarios: {
    load: { executor: 'constant-vus', vus: Number(__ENV.VUS || 8), duration: __ENV.DURATION || '40s' },
  },
  thresholds: { http_req_failed: ['rate<0.01'] },
  summaryTrendStats: ['avg', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
};

const REAL = __ENV.QUERIES ? new SharedArray('queries', () => JSON.parse(open(__ENV.QUERIES))) : null;

const pick = (list) => list[Math.floor(Math.random() * list.length)];

function unique() {
  const price = 30 + Math.floor(Math.random() * 90);
  switch (Math.floor(Math.random() * 6)) {
    case 0: return `${pick(BRANDS)} ${pick(RAMS)} RAM under ${price}k`;
    case 1: return `${pick(PANELS)} laptop under ${price * 1000}`;
    case 2: return `laptop for school under ${price}k`;
    case 3: return `${pick(CPUS)} ${pick(BRANDS)} ${pick(RAMS)}`;
    case 4: return `laptop excluding ${pick(BRANDS)}, preferably ${pick(BRANDS)}, under ${price}k`;
    default: return `${pick(PANELS)} ${pick(CPUS)} laptop above ${price}k`;
  }
}

const FIXED = ['HP 16GB RAM under 60k', 'laptop for school', 'Ryzen 7', 'Dell Studio', 'OLED laptop under 80000'];

export default function () {
  const query = REAL ? REAL[exec.scenario.iterationInTest % REAL.length] : MODE === 'mixed' && Math.random() < 0.7 ? pick(FIXED) : unique();
  // SELECTION=1 mirrors the web client, which always sends a selection and so takes the facet-count path.
  const body = { query, top_k: 5, ...(__ENV.SELECTION ? { selection: {} } : {}) };
  const res = http.post(`${BASE}${PATH}/search`, JSON.stringify(body), {
    headers: { 'Content-Type': 'application/json', 'X-Facet': '1' },
  });
  check(res, { ok: (r) => r.status === 200 });
}

export function handleSummary(data) {
  const d = data.metrics.http_req_duration.values;
  const out = {
    mode: REAL ? 'real queries' : MODE, vus: Number(__ENV.VUS || 8), duration: __ENV.DURATION || '40s',
    requests: data.metrics.http_reqs.values.count,
    requests_per_second: Number(data.metrics.http_reqs.values.rate.toFixed(2)),
    failed_rate: data.metrics.http_req_failed.values.rate,
    p50_ms: Number(d.med.toFixed(2)), p90_ms: Number(d['p(90)'].toFixed(2)),
    p95_ms: Number(d['p(95)'].toFixed(2)), p99_ms: Number(d['p(99)'].toFixed(2)),
    max_ms: Number(d.max.toFixed(2)),
  };
  const files = { stdout: JSON.stringify(out, null, 2) + '\n' };
  if (__ENV.OUT) files[__ENV.OUT] = JSON.stringify(out, null, 2) + '\n';
  return files;
}
