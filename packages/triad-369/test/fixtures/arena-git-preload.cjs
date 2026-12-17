// Loaded only in the isolated sync CLI. Windows cannot exec a shebang file as
// "git". Keep the real child process, argument array, callbacks and exit codes.
const childProcess = require('node:child_process');
const { syncBuiltinESMExports } = require('node:module');
const { join } = require('node:path');
const execFile = childProcess.execFile;

childProcess.execFile = (file, args, options, callback) => {
  if (file !== 'git' || options.shell !== false || options.cwd !== process.cwd()) {
    throw new Error('Expected shell-free Git in the temporary checkout');
  }
  return execFile(process.execPath, [join(process.cwd(), 'git.cjs'), ...args], options, callback);
};
syncBuiltinESMExports();
