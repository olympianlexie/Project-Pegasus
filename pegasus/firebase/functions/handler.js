'use strict';
// Serves the network data to signed-in company accounts only. Kept free of Firebase imports so it can be tested.
const fs = require('fs');
const zlib = require('zlib');

function makeHandler({ verifyIdToken, allowedDomain, dataPath }) {
  const domain = String(allowedDomain).toLowerCase();
  let raw = null, gz = null;
  const load = () => {
    if (!raw) { raw = fs.readFileSync(dataPath); gz = zlib.gzipSync(raw); }
  };
  return async function handler(req, res) {
    res.set('Cache-Control', 'private, no-store');
    res.set('Vary', 'Authorization, Accept-Encoding');
    if (req.method !== 'GET') return res.status(405).json({ error: 'Use GET.' });
    const m = /^Bearer\s+(.+)$/i.exec(req.get('Authorization') || '');
    if (!m) return res.status(401).json({ error: 'Sign in to open the map.' });
    let claims;
    try {
      claims = await verifyIdToken(m[1]);
    } catch (e) {
      return res.status(401).json({ error: 'Your sign-in has expired. Reload the page and sign in again.' });
    }
    const email = String(claims.email || '').toLowerCase();
    if (claims.email_verified !== true || !email.endsWith('@' + domain)) {
      return res.status(403).json({ error: `Only @${domain} Google accounts can open this map.` });
    }
    load();
    res.set('Content-Type', 'application/json; charset=utf-8');
    if (/\bgzip\b/i.test(req.get('Accept-Encoding') || '')) {
      res.set('Content-Encoding', 'gzip');
      return res.status(200).send(gz);
    }
    return res.status(200).send(raw);
  };
}

module.exports = { makeHandler };
