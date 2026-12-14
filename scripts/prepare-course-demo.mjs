// Populate only this project's dedicated local environment through its real APIs.
import assert from "node:assert/strict";
import { readFile, writeFile } from "node:fs/promises";
import { createHash } from "node:crypto";
import { setTimeout as delay } from "node:timers/promises";
const root = new URL("../", import.meta.url);
const statePath = new URL(".local/course-demo.json", root);
const credentials = JSON.parse(await readFile(new URL(".local/credentials.json", root), "utf8"));
assert.equal(credentials.environmentId, "hotel-booking-local-v1");
const origin = "http://127.0.0.1:3000";
let cookies = new Map();
async function request(method, route, expected, body, extra = {}, retries = 0) {
  const headers = { Accept: "application/json", ...extra };
  if (method === "POST") headers.Origin = origin;
  if (cookies.size) headers.Cookie = [...cookies].map(([k, v]) => `${k}=${v}`).join("; ");
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const response = await fetch(new URL(route, origin), {
    method, headers, body: body === undefined ? undefined : JSON.stringify(body),
    signal: AbortSignal.timeout(30000), redirect: "error",
  });
  for (const raw of response.headers.getSetCookie()) {
    const [pair] = raw.split(";"), at = pair.indexOf("=");
    const name = pair.slice(0, at), value = pair.slice(at + 1);
    if (value) cookies.set(name, value); else cookies.delete(name);
  }
  const value = response.status === 204 ? null : await response.json();
  if (response.status === 429 && retries < 3) {
    const seconds = Number(response.headers.get("retry-after") ?? value?.details?.retryAfterSeconds ?? value?.retryAfterSeconds ?? 60);
    assert.ok(Number.isFinite(seconds) && seconds >= 0 && seconds <= 120, "Unexpected rate-limit interval");
    let remaining = (seconds + 1) * 1000;
    while (remaining > 0) { const chunk = Math.min(remaining, 30000); await delay(chunk); remaining -= chunk; }
    return request(method, route, expected, body, extra, retries + 1);
  }
  assert.ok(expected.includes(response.status), `${method} ${route}: unexpected ${response.status}`);
  return value;
}
const csrf = async () => (await request("GET", "/api/v2/auth/csrf", [200])).token;
async function login(admin) {
  cookies = new Map();
  await request("POST", "/api/v2/auth/login", [200], {
    username: admin ? credentials.adminUsername : credentials.username,
    password: admin ? credentials.adminPassword : credentials.password,
  }, { "X-CSRF-TOKEN": await csrf() });
}
let state;
try { state = JSON.parse(await readFile(statePath, "utf8")); }
catch (error) {
  if (error.code !== "ENOENT") throw error;
  state = { anchor: new Date().toISOString().slice(0, 10), environmentId: credentials.environmentId };
  await writeFile(statePath, JSON.stringify(state), { flag: "wx", mode: 0o600 });
}
assert.equal(state.environmentId, credentials.environmentId);
function dateAt(offset) {
  const day = new Date(`${state.anchor}T12:00:00Z`);
  day.setUTCDate(day.getUTCDate() + offset);
  return day.toISOString().slice(0, 10);
}
function key(label) {
  const bytes = createHash("sha256").update(`${state.environmentId}:${state.anchor}:${label}`).digest().subarray(0, 16);
  bytes[6] = (bytes[6] & 15) | 64; bytes[8] = (bytes[8] & 63) | 128;
  const hex = bytes.toString("hex");
  return `${hex.slice(0,8)}-${hex.slice(8,12)}-${hex.slice(12,16)}-${hex.slice(16,20)}-${hex.slice(20)}`;
}
await login(true);
const hotels = (await request("GET", "/api/v2/admin/hotels", [200])).items
  .filter(h => ["demo-severny-svet", "demo-sosnovy-dvor", "demo-rechnoy"].includes(h.slug));
// Select by known initialization slugs; diagnostic or imported hotels are untouched.
assert.equal(hotels.length, 3, "Expected the three initial demo hotels");
let roomsTotal = 0;
for (const hotel of hotels) {
  let rooms = (await request("GET", `/api/v2/admin/hotels/${hotel.id}/rooms`, [200])).items;
  for (let n = 1; rooms.length < 5; n++) {
    if (rooms.some(r => r.number === 800 + n)) continue;
    const room = await request("POST", `/api/v2/admin/hotels/${hotel.id}/rooms`, [201], {
      version: null, name: `Учебный номер ${n}`, number: 800 + n,
      capacity: 2, nightlyPrice: "4000.00", published: true,
      description: "Вымышленный номер для учебной демонстрации. Оплата отсутствует.", photos: [],
    }, { "X-CSRF-TOKEN": await csrf() });
    rooms.push(room);
  }
  roomsTotal += rooms.length;
}
await login(false);
const rooms = (await request("GET", `/api/v2/hotels/${hotels[0].slug}/rooms`, [200])).items;
const room = rooms.find(r => r.name.startsWith("Учебный номер"));
assert.ok(room);
const bookingIds = [];
for (let n = 0; n < 10; n++) {
  const existing = await request("GET", "/api/v2/me/booking-operations/result", [200, 404], undefined,
    { "Idempotency-Key": key(`create-${n}`) });
  if (existing.state === "SUCCEEDED") {
    bookingIds.push(existing.receipt.bookingId);
    continue;
  }
  assert.ok(!existing.state, "An existing non-successful operation requires inspection before demo population");
  const selection = { roomId: String(room.id), guests: 2, checkInDate: dateAt(50 + n * 3), checkOutDate: dateAt(52 + n * 3) };
  const quote = await request("POST", "/api/v2/bookings/quote", [201], selection,
    { "X-CSRF-TOKEN": await csrf(), "Idempotency-Key": key(`quote-${n}`) });
  const receipt = await request("POST", "/api/v2/bookings", [201], { ...selection, quoteToken: quote.quoteToken },
    { "X-CSRF-TOKEN": await csrf(), "Idempotency-Key": key(`create-${n}`) });
  bookingIds.push(receipt.bookingId);
}
assert.equal(new Set(bookingIds).size, 10);
const report = { checkedOn: "2026-12-14", environment: "hotel-booking-local", hotels: hotels.length,
  rooms: roomsTotal, confirmedDemoBookings: bookingIds.length,
  checks: ["Only initial demo hotels populated", "No existing room deleted", "Ten non-overlapping bookings created through real API", "Stable idempotency keys reused on repeat"] };
await writeFile(new URL("docs/phase-8/data/demo-data-result.json", root), JSON.stringify(report, null, 2) + "\n");
console.log(`PASS: ${report.hotels} demo hotels, ${report.rooms} rooms, ${report.confirmedDemoBookings} confirmed demo bookings.`);
