// Prepares the "www" folder that Capacitor packs into the app.
// - swaps the online Tailwind script for a locally built stylesheet (works offline)
// - swaps the online Google font for the bundled Inter font file
const fs = require('fs');
fs.rmSync('www', { recursive: true, force: true });
fs.mkdirSync('www');
let html = fs.readFileSync('index.html', 'utf8');

const cdn = '<script src="https://cdn.tailwindcss.com"></script>';
if (!html.includes(cdn)) {
  console.error('Could not find the Tailwind CDN tag in index.html');
  process.exit(1);
}
html = html.replace(cdn, '');
html = html.replace('</head>', '<link rel="stylesheet" href="tailwind.css">\n</head>');

const fs1 = '<!--font-start-->', fs2 = '<!--font-end-->';
const a = html.indexOf(fs1), b = html.indexOf(fs2);
if (a !== -1 && b !== -1) {
  let local = '';
  try {
    const dir = 'node_modules/@fontsource-variable/inter/files';
    const f = fs.readdirSync(dir).find(function (n) { return /inter-latin-wght-normal\.woff2$/.test(n); });
    if (f) {
      fs.mkdirSync('www/fonts', { recursive: true });
      fs.copyFileSync(dir + '/' + f, 'www/fonts/inter.woff2');
      local = '<style>@font-face{font-family:Inter;font-style:normal;font-weight:100 900;font-display:swap;src:url(fonts/inter.woff2) format("woff2");}</style>';
    } else {
      console.warn('Inter font file not found; using the system font');
    }
  } catch (e) {
    console.warn('Inter font package not found; using the system font');
  }
  html = html.slice(0, a) + local + html.slice(b + fs2.length);
}
fs.writeFileSync('www/index.html', html);

['manifest.json', 'icon-192.png', 'icon-512.png', 'icon.svg'].forEach(function (f) {
  if (fs.existsSync(f)) fs.copyFileSync(f, 'www/' + f);
});
console.log('www ready');
