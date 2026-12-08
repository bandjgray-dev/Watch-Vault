// Prepares the "www" folder that Capacitor packs into the app.
// - swaps the online Tailwind script for a locally built stylesheet (works offline)
const fs = require('fs');
fs.rmSync('www', { recursive: true, force: true });
fs.mkdirSync('www');
let html = fs.readFileSync('index.html', 'utf8');
const cdn = '<script src="https://cdn.tailwindcss.com"></script>';
if (!html.includes(cdn)) {
  console.error('Could not find the Tailwind CDN tag in index.html');
  process.exit(1);
}
html = html.replace(cdn, '<link rel="stylesheet" href="tailwind.css">');
fs.writeFileSync('www/index.html', html);
['manifest.json', 'icon-192.png', 'icon-512.png', 'icon.svg'].forEach(function (f) {
  if (fs.existsSync(f)) fs.copyFileSync(f, 'www/' + f);
});
console.log('www ready');
