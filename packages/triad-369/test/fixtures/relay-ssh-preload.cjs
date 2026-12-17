// Only the relay privacy test preloads this file, in its isolated Apex child.
// Observe the outgoing command without ever starting a shell or an SSH client.
const { appendFileSync } = require('node:fs');
const childProcess = require('node:child_process');
const { syncBuiltinESMExports } = require('node:module');

childProcess.exec = (cmd, options, done) => {
  if (!cmd.startsWith('ssh -i ') || !cmd.includes(' test@sol.invalid "')) {
    throw new Error('Unexpected command in the relay fixture');
  }
  appendFileSync(process.env.FAKE_SSH_LOG, cmd + '\n');
  const reply = cmd.includes('"cat /test/friend.json ') ? '{"up":true,"tick":1}\n' : '';
  setImmediate(done, null, reply, '');
};
syncBuiltinESMExports();
