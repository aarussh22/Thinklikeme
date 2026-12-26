// Think Like Me — talking to Supabase: email-code sign-in + database functions.
// Uses Supabase's plain web API (no extra library needed).

const cfg = window.TLM_CONFIG || {};
export const API = (cfg.supabaseUrl || '').replace(/\/$/, '');
const KEY = cfg.supabaseAnonKey || '';
export const enabled = !!(API && KEY);

const SKEY = 'tlm-session';
const read = () => { try { return JSON.parse(localStorage.getItem(SKEY)); } catch { return null; } };
const write = s => { try { s ? localStorage.setItem(SKEY, JSON.stringify(s)) : localStorage.removeItem(SKEY); } catch { /* private mode */ } };

async function auth(path, body) {
  const res = await fetch(`${API}/auth/v1/${path}`, {
    method: 'POST',
    headers: { apikey: KEY, 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const msg = data.msg || data.error_description || data.message || data.error || `Error ${res.status}`;
    const err = new Error(msg);
    err.status = res.status;
    throw err;
  }
  return data;
}

function keep(data) {
  const s = {
    access_token: data.access_token,
    refresh_token: data.refresh_token,
    expires_at: data.expires_at || Math.floor(Date.now() / 1000) + (data.expires_in || 3600),
    email: data.user && data.user.email,
  };
  write(s);
  return s;
}

async function refresh(s) {
  try { return keep(await auth('token?grant_type=refresh_token', { refresh_token: s.refresh_token })); }
  catch { write(null); return null; }
}

export async function session() {
  const s = read();
  if (!s) return null;
  if (s.expires_at * 1000 - Date.now() < 60000) return refresh(s);
  return s;
}

export function signedInEmail() { const s = read(); return s && s.email; }

// Step 1: email the player a 6-digit code (creates the login if it's new).
export async function sendCode(email) {
  await auth('otp', { email: email.trim().toLowerCase(), create_user: true });
}

// Step 2: check the code and keep the session on this device.
export async function verifyCode(email, code) {
  return keep(await auth('verify', { type: 'email', email: email.trim().toLowerCase(), token: code.trim() }));
}

export async function signOut() {
  const s = read();
  write(null);
  if (s) {
    fetch(`${API}/auth/v1/logout`, { method: 'POST', headers: { apikey: KEY, Authorization: `Bearer ${s.access_token}` } }).catch(() => {});
  }
}

// Call a database function, signed in if possible.
export async function rpc(fn, args = {}, retried = false) {
  const s = await session();
  const res = await fetch(`${API}/rest/v1/rpc/${fn}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', apikey: KEY, Authorization: `Bearer ${s ? s.access_token : KEY}` },
    body: JSON.stringify(args),
  });
  if (res.status === 401 && s && !retried) {          // expired session: refresh once
    await refresh(s);
    return rpc(fn, args, true);
  }
  if (!res.ok) throw new Error(`${fn} failed (${res.status})`);
  return res.json();
}
