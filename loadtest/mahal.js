// k6 load test for Mahal Manager (NFR: API p95 < 300 ms, reports < 2 s, 50 users for 10 min;
// FR-4.4: member search under 1 s at 50,000 members).
//
// Run against a STAGING copy seeded with `manage.py seed_loadtest`, never the live server:
//   k6 run -e BASE_URL=https://staging.example.org -e USERNAME=loadtest -e PASSWORD=... loadtest/mahal.js
// Use a staging-only user that sees all sub-committees and signs in with a password alone
// (no two-step login and no forced password change).
import http from 'k6/http';
import { check, group, sleep } from 'k6';

const BASE = (__ENV.BASE_URL || 'http://localhost:8080').replace(/\/$/, '');
const API = `${BASE}/api/v1`;
const VUS = Number(__ENV.VUS || 50);
const DURATION = __ENV.DURATION || '10m';

export const options = {
  scenarios: {
    office_hours: {
      executor: 'ramping-vus',
      startVUs: 0,
      stages: [
        { duration: '1m', target: VUS },
        { duration: DURATION, target: VUS },
        { duration: '30s', target: 0 },
      ],
      gracefulRampDown: '30s',
    },
  },
  thresholds: {
    http_req_failed: ['rate<0.01'],
    'http_req_duration{kind:api}': ['p(95)<300'],
    'http_req_duration{kind:search}': ['p(95)<1000'],
    'http_req_duration{kind:report}': ['p(95)<2000'],
    checks: ['rate>0.99'],
  },
};

const SEARCHES = ['muh', 'ali', 'fath', 'puthan', 'kizhakk', '2345', 'ayi', 'basheer'];

function cookie(res, name) {
  const c = res.cookies[name];
  return c && c.length ? c[0].value : '';
}

export function setup() {
  if (!__ENV.USERNAME || !__ENV.PASSWORD) throw new Error('Set USERNAME and PASSWORD');
  const first = http.get(`${API}/csrf`);
  const csrf = cookie(first, 'mm_csrftoken') || first.json('csrf_token');
  const res = http.post(
    `${API}/auth/login`,
    JSON.stringify({ username: __ENV.USERNAME, password: __ENV.PASSWORD }),
    {
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf, Referer: `${BASE}/` },
    },
  );
  if (res.status !== 200) throw new Error(`Login failed: ${res.status} ${res.body}`);
  if (res.json('next') !== 'ok') {
    throw new Error(
      `Login needs another step (${res.json('next')}). Use a load-test user that can sign in with a password alone.`,
    );
  }
  const session = cookie(res, 'mm_session');
  const after = http.get(`${API}/csrf`);
  return { session, csrf: cookie(after, 'mm_csrftoken') || csrf };
}

function get(path, kind, data) {
  const jar = http.cookieJar();
  jar.set(BASE, 'mm_session', data.session);
  jar.set(BASE, 'mm_csrftoken', data.csrf);
  const res = http.get(`${API}${path}`, { tags: { kind, name: path.split('?')[0] } });
  check(res, { [`${path.split('?')[0]} 200`]: (r) => r.status === 200 });
  return res;
}

export default function (data) {
  group('member search', () => {
    const q = SEARCHES[Math.floor(Math.random() * SEARCHES.length)];
    get(`/members?q=${q}&page=1`, 'search', data);
    get(`/members?age_min=18&age_max=40&gender=female&page=1`, 'search', data);
  });
  group('lists', () => {
    get('/families?page=1', 'api', data);
    get(`/families?page=${1 + Math.floor(Math.random() * 50)}`, 'api', data);
    get('/vouchers?type=income&page=1', 'api', data);
    get('/account-heads', 'api', data);
  });
  group('reports', () => {
    get('/dashboard/consolidated', 'report', data);
    get('/reports/income-expenditure', 'report', data);
    get('/reports/trial-balance', 'report', data);
    get('/reports/cash-book', 'report', data);
  });
  sleep(1 + Math.random() * 2);
}
