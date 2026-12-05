// Zaehlender assert-Wrapper. Der Harness-Contract verlangt einen Count:
// ein uebersprungener Check und ein bestandener Check sind ohne Zahl nicht
// unterscheidbar. Der Zaehler wird beim Prozessende ausgegeben.
import nodeAssert from 'node:assert/strict';

let count = 0;
export const assertions = () => count;

function wrap<T extends (...a: any[]) => any>(fn: T): T {
  return ((...args: any[]) => { count++; return fn(...args); }) as T;
}

export const assert = Object.assign(wrap(nodeAssert as any), {
  ok: wrap(nodeAssert.ok),
  equal: wrap(nodeAssert.equal),
  deepEqual: wrap(nodeAssert.deepEqual),
  notEqual: wrap(nodeAssert.notEqual),
  match: wrap(nodeAssert.match),
  throws: wrap(nodeAssert.throws),
});

process.on('exit', () => {
  console.log(`HOLDOUT_ASSERTIONS=${count}`);
});
