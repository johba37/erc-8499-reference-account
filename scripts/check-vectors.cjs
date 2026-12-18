// Independent derivation and FIPS 204 checks for the public fixtures (Node.js 24.14+).
const assert = require('node:assert/strict');
const { createHash, createHmac, createPrivateKey, createPublicKey, pbkdf2Sync, verify } = require('node:crypto');
const profile = require('../vectors/profile.json');
const signatures = require('../vectors/signatures.json');
const raw = hex => Buffer.from(hex.slice(2), 'hex');
const hmac = (key, msg) => createHmac('sha512', key).update(msg).digest();
const seed = pbkdf2Sync(profile.mnemonic.normalize('NFKD'),
  'mnemonic' + profile.passphrase.normalize('NFKD'), 2048, 64, 'sha512');

function derive(labels) {
  let node = hmac('Symmetric key seed', seed);
  for (const label of labels)
    node = hmac(node.subarray(0, 32), Buffer.from('\0' + label, 'ascii'));
  return node.subarray(32);
}
assert.equal(derive(['SLIP-0021', 'Wallet identifier']).toString('hex').slice(0, 8), profile.wallet_id);
const keys = profile.accounts.map(account => account.keys.map((vector, i) => {
  const path = ['SLIP-0028', '60', String(account.account), 'mldsa65-v1', 'ML-DSA-65', String(i), 'seed'];
  assert.deepEqual(vector.path, path);
  const input = derive(path);
  assert.deepEqual(input, raw(vector.seed));
  const privateKey = createPrivateKey({
    key: Buffer.concat([Buffer.from('3034020100300b060960864801650304031204228020', 'hex'), input]),
    type: 'pkcs8', format: 'der',
  });
  const key = createPublicKey(privateKey);
  const bytes = Buffer.from(key.export({format: 'jwk'}).pub, 'base64url');
  assert.equal(bytes.length, 1952);
  assert.equal(createHash('sha256').update(bytes).digest('hex'), vector.public_key_sha256);
  return {key, bytes};
}));
for (const action of ['execute', 'rotate', 'message']) {
  const req = require('../vectors/' + action + '.json');
  assert.equal(req.type, 'mldsa65-v1');
  const {key, bytes} = keys[req.account][req.key_index];
  const auth = raw(signatures[action].authorization);
  assert.equal(auth.length, 5261);
  assert.deepEqual(auth.subarray(0, 1952), bytes);
  assert(verify(null, raw(signatures[action].digest), key, auth.subarray(1952)), action);
}
console.log('Node verified three SLIP-0028 paths, public keys and ML-DSA-65 signatures.');
