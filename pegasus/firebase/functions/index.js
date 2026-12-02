'use strict';
const path = require('path');
const { onRequest } = require('firebase-functions/v2/https');
const admin = require('firebase-admin');
const { makeHandler } = require('./handler');
const settings = require('./settings.json');

admin.initializeApp();

exports.pegasusData = onRequest(
  { region: settings.region, memory: '512MiB', maxInstances: 10, invoker: 'public' },
  makeHandler({
    verifyIdToken: (token) => admin.auth().verifyIdToken(token),
    allowedDomain: settings.allowedDomain,
    dataPath: path.join(__dirname, 'pegasus_data.json'),
  })
);
