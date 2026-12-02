/* Project Pegasus sign-in (Firebase site only).
   Signs the viewer in with Google, asks the pegasusData function for the network data, and starts the map.
   The function checks the account again on the server; this file only decides what to show. */
const SDK = 'https://www.gstatic.com/firebasejs/10.12.2/';
const DOMAIN = document.querySelector('meta[name="pegasus-domain"]').content.toLowerCase();

const $ = (id) => document.getElementById(id);
const gate = $('gate'), msg = $('gateMsg'), btn = $('gateBtn'), out = $('gateOut');

function show(state, text) {
  gate.dataset.state = state;
  msg.textContent = text;
  btn.hidden = !(state === 'signin' || state === 'denied' || state === 'error');
  out.hidden = !(state === 'denied' || state === 'error');
}

let auth, signOutFn;
try {
  const [{ initializeApp }, authMod] = await Promise.all([
    import(SDK + 'firebase-app.js'), import(SDK + 'firebase-auth.js')]);
  const { getAuth, GoogleAuthProvider, signInWithPopup, signInWithRedirect, onAuthStateChanged, signOut } = authMod;
  const config = await (await fetch('/__/firebase/init.json')).json();
  auth = getAuth(initializeApp(config));
  signOutFn = () => signOut(auth).then(() => location.reload());

  const provider = new GoogleAuthProvider();
  provider.setCustomParameters({ hd: DOMAIN, prompt: 'select_account' });

  btn.addEventListener('click', async () => {
    show('working', 'Opening Google sign-in…');
    try {
      if (auth.currentUser) await signOut(auth);
      await signInWithPopup(auth, provider);
    } catch (e) {
      if (e && (e.code === 'auth/popup-blocked' || e.code === 'auth/operation-not-supported-in-this-environment')) {
        await signInWithRedirect(auth, provider);
      } else if (e && (e.code === 'auth/popup-closed-by-user' || e.code === 'auth/cancelled-popup-request')) {
        show('signin', `Sign in with your @${DOMAIN} Google account to open the map.`);
      } else {
        show('error', 'Sign-in failed: ' + ((e && e.message) || e) + '. Try again.');
      }
    }
  });
  out.addEventListener('click', () => signOutFn());

  let started = false;
  onAuthStateChanged(auth, async (user) => {
    if (started) return;
    if (!user) { show('signin', `Sign in with your @${DOMAIN} Google account to open the map.`); return; }
    const email = (user.email || '').toLowerCase();
    if (!email.endsWith('@' + DOMAIN)) {
      show('denied', `${user.email} can't open this map. Sign in with your @${DOMAIN} Google account.`);
      btn.textContent = 'Use another account';
      return;
    }
    show('loading', 'Loading network data…');
    try {
      const token = await user.getIdToken();
      const r = await fetch('/api/data', { headers: { Authorization: 'Bearer ' + token }, cache: 'no-store' });
      if (!r.ok) {
        let why = '';
        try { why = (await r.json()).error || ''; } catch (_) { /* not JSON */ }
        show(r.status === 403 ? 'denied' : 'error', why || `The data request failed (HTTP ${r.status}). Reload the page to try again.`);
        return;
      }
      const data = await r.json();
      started = true;
      gate.hidden = true;
      window.pegasusStart(data);
      const meta = $('meta');
      if (meta) {
        const line = document.createElement('div');
        line.className = 'signedin';
        line.append('Signed in as ' + user.email + ' · ');
        const so = document.createElement('button');
        so.className = 'link'; so.textContent = 'Sign out';
        so.addEventListener('click', () => signOutFn());
        line.append(so);
        meta.prepend(line);
      }
    } catch (e) {
      show('error', 'Could not load the network data: ' + ((e && e.message) || e) + '. Reload the page to try again.');
    }
  });
} catch (e) {
  show('error', 'The sign-in service could not start: ' + ((e && e.message) || e) + '. Check your connection and reload.');
}
