const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage();
  await p.goto('file:///tmp/qs/quickstart.html');
  await p.pdf({ path: '/tmp/qs/QuickStart.pdf', format: 'A4', landscape: true, printBackground: true });
  await b.close();
})();
