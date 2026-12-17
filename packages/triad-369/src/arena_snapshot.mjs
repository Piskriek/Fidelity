import fs from 'node:fs';
import path from 'node:path';
import { randomUUID } from 'node:crypto';
import { setTimeout as delay } from 'node:timers/promises';

// A Windows reader can briefly block replacement. Keep the old snapshot intact
// and recheck the caller's inputs after every wait, immediately before rename.
export async function writeArenaSnapshot(file, value, checkCurrent) {
  fs.mkdirSync(path.dirname(file), { recursive: true });
  const tmp = path.join(path.dirname(file), `.${path.basename(file)}.${randomUUID()}.tmp`);
  const fd = fs.openSync(tmp, 'wx', 0o600);
  try {
    try { fs.writeFileSync(fd, `${JSON.stringify(value, null, 2)}\n`); }
    finally { fs.closeSync(fd); }
    for (let attempt = 0; ; attempt++) {
      checkCurrent();
      try {
        fs.renameSync(tmp, file);
        return;
      } catch (error) {
        // Limit scheduled waits to one second even for a permanently locked file.
        if (process.platform !== 'win32' || !['EPERM', 'EBUSY'].includes(error.code) || attempt >= 100) throw error;
        await delay(10);
      }
    }
  } catch (error) {
    fs.rmSync(tmp, { force: true });
    throw error;
  }
}
