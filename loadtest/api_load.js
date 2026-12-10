import http from "k6/http";
import { check, sleep } from "k6";

// API-level load test. It does not open voice WebSockets or call Sarvam.
// Use it to validate auth, dashboard, queue and callback read paths under load.
//
//   k6 run loadtest/api_load.js
//   BASE_URL=http://127.0.0.1:8000 k6 run loadtest/api_load.js

export const options = {
  scenarios: {
    steady: {
      executor: "ramping-vus",
      startVUs: 5,
      stages: [
        { duration: "10s", target: 50 },
        { duration: "30s", target: 100 },
        { duration: "10s", target: 0 },
      ],
    },
  },
  thresholds: {
    http_req_failed: ["rate<0.02"],
    http_req_duration: ["p(95)<800"],
  },
};

const BASE_URL = __ENV.BASE_URL || "http://127.0.0.1:8000";
const EMAIL = __ENV.EMAIL || "admin@marico-demo.com";
const PASSWORD = __ENV.PASSWORD || "MaricoDemo!2026";

export function setup() {
  const response = http.post(
    `${BASE_URL}/api/v1/auth/login`,
    JSON.stringify({ email: EMAIL, password: PASSWORD }),
    { headers: { "Content-Type": "application/json" } },
  );
  check(response, { "login 200": (r) => r.status === 200 });
  return { token: response.json("access_token") };
}

export default function (data) {
  const headers = { Authorization: `Bearer ${data.token}` };
  const responses = http.batch([
    ["GET", `${BASE_URL}/api/v1/sales/dashboard`, null, { headers }],
    ["GET", `${BASE_URL}/api/v1/sales/retailers?limit=300`, null, { headers }],
    ["GET", `${BASE_URL}/api/v1/sales/callbacks`, null, { headers }],
    ["GET", `${BASE_URL}/api/v1/telephony/readiness`, null, { headers }],
  ]);
  for (const response of responses) {
    check(response, { "status 200": (r) => r.status === 200 });
  }
  sleep(0.5);
}
