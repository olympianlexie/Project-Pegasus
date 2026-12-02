'use strict';
const path = require('path');
const { onRequest } = require('firebase-functions/v2/https');
const admin = require('firebase-admin');
const { makeHandler } = require('./handler');
const settings = require('./settings.json');

admin.initializeApp();

// No `invoker` option on purpose. Firebase Hosting must be able to call this function without Google Cloud
// credentials; the usual way (granting the invoker role to "allUsers") is blocked in organizations that enforce
// domain-restricted sharing. Instead the Cloud Run invoker check is switched off once for this service
// (README: "Firebase site"), and this code checks every request's Firebase sign-in itself. Without `invoker`,
// later deploys leave that setting alone instead of retrying the blocked grant.
exports.pegasusData = onRequest(
  { region: settings.region, memory: '512MiB', maxInstances: 10 },
  makeHandler({
    verifyIdToken: (token) => admin.auth().verifyIdToken(token),
    allowedDomain: settings.allowedDomain,
    dataPath: path.join(__dirname, 'pegasus_data.json'),
  })
);
