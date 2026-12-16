// Staging behaves differently at night (Ordered transitions fail from about 00:30 Kyiv)
// and Roman's rule is no staging runs at night.
export function assertDaytime(now = new Date()) {
  const kyiv = new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/Kyiv', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).format(now);
  const [h, m] = kyiv.split(':').map(Number);
  const minutes = h * 60 + m;
  if (minutes >= 30 && minutes < 6 * 60) {
    throw new Error(`No staging runs between 00:30 and 06:00 Kyiv (now ${kyiv}).`);
  }
}
