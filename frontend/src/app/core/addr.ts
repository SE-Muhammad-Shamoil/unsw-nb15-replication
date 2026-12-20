/** Address masking for screenshots and shared screens: remote IPv4 addresses are shown as a /24 (`142.250.180.x`). */

/** True for addresses that belong to this machine's own network (private, loopback, link-local). */
export function isLocalAddr(ip: string): boolean {
  const p = ip.split('.').map(Number);
  if (p.length !== 4 || p.some((n) => !Number.isInteger(n) || n < 0 || n > 255)) return false;
  const [a, b] = p;
  return a === 10 || a === 127 || (a === 172 && b >= 16 && b <= 31) || (a === 192 && b === 168) || (a === 169 && b === 254);
}

/** Remote addresses become a.b.c.x unless `full`; local addresses are always shown in full. Never resolves names. */
export function maskAddr(ip: string, full: boolean): string {
  if (full || isLocalAddr(ip)) return ip;
  const p = ip.split('.');
  return p.length === 4 ? `${p[0]}.${p[1]}.${p[2]}.x` : ip;
}
