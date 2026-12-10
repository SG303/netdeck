// Copies the bandwidth calculator from a pinned commit into static/apps/bandwidth.
// The files are checked against pinned SHA-256 hashes, so the embedded copy is
// exactly the upstream one. To update: change COMMIT and the hashes together.
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const REPO = 'SG303/network-bandwidth-calculator';
const COMMIT = '79315aa1a16c1fe16a6a546634a944d348c9832a';
const FILES = {
	'index.html': '6e1971ac3613fff3d9de33837d36b4506dcea09003400148c4ccc810ee24d2da',
	'app.js': '399621dfcfbaf1aa7c98a7ef298576f1dd18eeaa57ae892ce6fafa517a7ea9ca',
	'style.css': '3af0fe22f31c36cf85efd5adb05becce77037f11751857fada2e759b4a6817e8',
	'assets/icon.svg': '83051f5bac75f4c8365ace840898779a29a34bb9cf57463cd58bd728e651391c',
	LICENSE: '5f91816753d8e94d132bce6032a20af258d510c2b71d8be0b30473f45d43cbf2'
};

const target = join(dirname(fileURLToPath(import.meta.url)), '..', 'static', 'apps', 'bandwidth');
const sha256 = (data) => createHash('sha256').update(data).digest('hex');

function upToDate() {
	return Object.entries(FILES).every(([file, hash]) => {
		const path = join(target, file);
		return existsSync(path) && sha256(readFileSync(path)) === hash;
	});
}

if (upToDate()) {
	console.log(`Bandwidth calculator ${COMMIT.slice(0, 7)} is present.`);
} else {
	for (const [file, hash] of Object.entries(FILES)) {
		const url = `https://raw.githubusercontent.com/${REPO}/${COMMIT}/${file}`;
		const response = await fetch(url);
		if (!response.ok) throw new Error(`${url}: HTTP ${response.status}`);
		const data = Buffer.from(await response.arrayBuffer());
		if (sha256(data) !== hash) throw new Error(`${file}: unexpected SHA-256, refusing to embed`);
		const path = join(target, file);
		mkdirSync(dirname(path), { recursive: true });
		writeFileSync(path, data);
	}
	console.log(`Bandwidth calculator ${COMMIT.slice(0, 7)} copied to static/apps/bandwidth.`);
}
