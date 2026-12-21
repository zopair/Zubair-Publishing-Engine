const fs = require('fs');
global.window = {};
const code = fs.readFileSync(__dirname + '/../vendor/qrcode-generator.js', 'utf8');
eval(code);
qrcode.stringToBytes = qrcode.stringToBytesFuncs['UTF-8'];
const cases = [
  ['https://zopair.github.io/free-tools-hub/', 'M'],
  ['مرحبا بكم في أدوات ZOPAIR المجانية', 'M'],
  ['علي حسين زبير — أدوات تعمل في المتصفح بدون سيرفر 2026', 'L'],
  ['WIFI:T:WPA;S:MyNet;P:pass1234;;', 'Q'],
  ['0123456789'.repeat(12), 'H'],
];
const out = cases.map(([text, ecc]) => {
  const qr = qrcode(0, ecc);
  qr.addData(text);
  qr.make();
  const n = qr.getModuleCount();
  const rows = [];
  for (let r = 0; r < n; r++) {
    let s = '';
    for (let c = 0; c < n; c++) s += qr.isDark(r, c) ? '1' : '0';
    rows.push(s);
  }
  return { text, ecc, n, rows };
});
fs.writeFileSync('/tmp/qr_cases.json', JSON.stringify(out));
console.log('generated', out.length, 'cases; sizes', out.map(o => o.n).join(','));
