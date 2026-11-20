// Use the same wall-clock boundaries across tabs and avoid overlapping requests.
export function synchronizeMarketRefresh(refresh) {
 const interval = 60000;
 let busy = false;
 let timer;
 async function run() {
  if (busy || document.hidden) return;
  busy = true;
  try {
   await refresh();
  } finally {
   busy = false;
  }
 }
 function schedule() {
  clearTimeout(timer);
  if (document.hidden) return;
  timer = setTimeout(() => {
   schedule();
   void run().catch(console.error);
  }, interval - Date.now() % interval);
 }
 document.addEventListener('visibilitychange', () => {
  schedule();
  if (!document.hidden) void run().catch(console.error);
 });
 window.addEventListener('pagehide', () => clearTimeout(timer));
 window.addEventListener('pageshow', schedule);
 schedule();
}
