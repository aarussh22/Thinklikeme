// Think Like Me — "Register / Sign in" box with a 6-digit email code.
// mountAccount(el, { onChange(profile) }) — profile is the result of my_profile().
import { enabled, rpc, sendCode, verifyCode, signOut } from './api.js';

const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

export async function mountAccount(el, { onChange = () => {}, why = '' } = {}) {
  let email = '';
  let profile = { signed_in: false };

  const done = p => { profile = p; render(); onChange(p); };

  function render() {
    if (!enabled) {
      el.innerHTML = '<p class="muted">Sign-up opens soon.</p>';
      return;
    }
    if (profile.signed_in && profile.registered) {
      el.innerHTML = `<div class="acct-bar"><span>Signed in as <b>${esc(profile.name)}</b> ✓</span>
        <button type="button" class="linkish" data-act="out">Sign out</button></div>`;
      return;
    }
    if (profile.signed_in && !profile.registered) return renderName();
    renderEmail();
  }

  function renderEmail(msg = '') {
    el.innerHTML = `
      <form class="acct" data-step="email">
        <h2>Register or sign in</h2>
        ${why ? `<p class="muted">${why}</p>` : ''}
        <label>Email (a parent's email if you're under 18)
          <input name="email" type="email" maxlength="254" autocomplete="email" required value="${esc(email)}">
        </label>
        <button type="submit" class="btn">Email me a 6-digit code</button>
        <p class="small">No password needed. Already registered? Same thing: enter your email.</p>
        <p class="acct-msg warn">${esc(msg)}</p>
      </form>`;
  }

  function renderCode(msg = '') {
    el.innerHTML = `
      <form class="acct" data-step="code">
        <h2>Check your email</h2>
        <p class="muted">We sent a 6-digit code to <b>${esc(email)}</b>. It can take a minute, so check Spam too.</p>
        <label>Code
          <input name="code" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{6,10}" maxlength="10" required class="code-in">
        </label>
        <button type="submit" class="btn">Verify</button>
        <p class="small"><button type="button" class="linkish" data-act="back">Use a different email</button> ·
          <button type="button" class="linkish" data-act="resend">Send a new code</button></p>
        <p class="acct-msg warn">${esc(msg)}</p>
      </form>`;
    el.querySelector('input[name=code]').focus();
  }

  function renderName(msg = '') {
    el.innerHTML = `
      <form class="acct" data-step="name">
        <h2>Welcome! One last step</h2>
        <label>First name (shown on leaderboards)
          <input name="name" maxlength="30" autocomplete="given-name" required>
        </label>
        <label class="check"><input name="age" type="checkbox" required>
          <span>I'm 18 or older, or I'm a parent signing up my child.</span></label>
        <label class="check"><input name="consent" type="checkbox">
          <span>Send me the weekly puzzle email and coaching offers. I can unsubscribe anytime.</span></label>
        <button type="submit" class="btn">Finish registration</button>
        <p class="small"><a href="privacy.html">Rules &amp; privacy</a></p>
        <p class="acct-msg warn">${esc(msg)}</p>
      </form>`;
  }

  el.addEventListener('submit', async e => {
    e.preventDefault();
    const f = e.target;
    const btn = f.querySelector('button[type=submit]');
    btn.disabled = true;
    try {
      if (f.dataset.step === 'email') {
        email = f.email.value.trim().toLowerCase();
        await sendCode(email);
        renderCode();
      } else if (f.dataset.step === 'code') {
        await verifyCode(email, f.code.value);
        done(await rpc('my_profile'));
      } else if (f.dataset.step === 'name') {
        const p = await rpc('save_profile', { p_name: f.name.value, p_consent: f.consent.checked });
        if (p.error) return renderName(p.error === 'bad_name' ? 'Please enter a first name (up to 30 letters).' : p.error);
        done(p);
      }
    } catch (err) {
      const m = String(err.message || err);
      if (f.dataset.step === 'code') renderCode(/expired|invalid|token/i.test(m) ? 'That code is wrong or expired. Try again or send a new code.' : m);
      else if (f.dataset.step === 'email') renderEmail(err.status === 429 ? 'Please wait a minute before asking for another code.' : m);
      else renderName(m);
    }
  });

  el.addEventListener('click', async e => {
    const act = e.target.dataset && e.target.dataset.act;
    if (act === 'out') { await signOut(); done({ signed_in: false }); }
    if (act === 'back') renderEmail();
    if (act === 'resend') {
      try { await sendCode(email); renderCode('New code sent.'); }
      catch (err) { renderCode(err.status === 429 ? 'Please wait a minute before asking for another code.' : String(err.message)); }
    }
  });

  if (enabled) {
    try { profile = await rpc('my_profile'); } catch { profile = { signed_in: false }; }
  }
  render();
  onChange(profile);
  return { get profile() { return profile; } };
}
