'use strict';
const path = require('path');
const { onRequest } = require('firebase-functions/v2/https');
// firebase-admin 14 has only the modular API: the old namespaced auth call no longer exists.
const { initializeApp } = require('firebase-admin/app');
const { getAuth } = require('firebase-admin/auth');
const { makeHandler } = require('./handler');
const settings = require('./settings.json');

initializeApp();
const verifyIdToken = (token) => getAuth().verifyIdToken(token);
exports.verifyIdToken = verifyIdToken; // exported for tests

// No `invoker` option on purpose. Firebase Hosting must be able to call this function without Google Cloud
// credentials; the usual way (granting the invoker role to "allUsers") is blocked in organizations that enforce
// domain-restricted sharing. Instead the Cloud Run invoker check is switched off once for this service
// (README: "Firebase site"), and this code checks every request's Firebase sign-in itself. Without `invoker`,
// later deploys leave that setting alone instead of retrying the blocked grant.
exports.pegasusData = onRequest(
  { region: settings.region, memory: '512MiB', maxInstances: 10 },
  makeHandler({
    verifyIdToken,
    allowedDomain: settings.allowedDomain,
    dataPath: path.join(__dirname, 'pegasus_data.json'),
  })
);
