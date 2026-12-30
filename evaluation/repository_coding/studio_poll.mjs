// Schedule the fixture's real publication relative to a poll. Keep all
// reads, file checks, event delivery and browser assertions intact.
import fs from 'node:fs/promises';
import {syncBuiltinESMExports} from 'node:module';
import {basename} from 'node:path';

const {rename, lstat, open} = fs;
const when = process.env.ORDER;
let pending, reads = 0;

fs.rename = async function(src, dst) {
  if (typeof dst !== 'string' || basename(dst) !== 'second.json') return rename(src, dst);
  return new Promise((resolve, reject) => {
    const timeout = setTimeout(() => reject(Error('missed poll')), 3000);
    pending = {src, dst, resolve, reject, timeout};
  });
};

async function deliver(path, step) {
  if (!pending || path !== pending.dst || step !== when) return;
  const job = pending;
  pending = undefined;
  clearTimeout(job.timeout);
  console.log('Publish', step);
  try {
    await rename(job.src, job.dst);
    job.resolve();
  } catch (error) {
    job.reject(error);
    throw error;
  }
}

fs.lstat = async function(path, ...args) {
  // In this pinned reader each successful poll checks the path on
  // entry, after the read and again before publishing the composition.
  const first = typeof path === 'string' && basename(path) === 'second.json' && reads++ % 3 === 0;
  if (first) await deliver(path, 'before');
  const result = await lstat(path, ...args);
  if (first) await deliver(path, 'between');
  return result;
};

fs.open = async function(path, ...args) {
  const handle = await open(path, ...args);
  await deliver(path, 'after');
  return handle;
};
syncBuiltinESMExports();
