// Copies the bandwidth calculator from a pinned commit into static/apps/bandwidth.
// The files are checked against pinned SHA-256 hashes, so the embedded copy is
// exactly the upstream one. To update: change COMMIT and the hashes together.
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const REPO = 'SG303/network-bandwidth-calculator';
const COMMIT = '345409f8a72d802a0c9add7c27957000030c4854';
const FILES = {
	'index.html': '250da095cae452e3b47f9922ca8c78257ae2d7535b7501b8f5c336566095ddde',
	'app.js': '8485dda5b38ad9b0afccdf2a027f11b1bd8f07c46fe41b77a8ff72d5be5c11b6',
	'style.css': '34139f15ee497f7f5a6eec4bd62ac77e02a7fb5e3c39c50de4e907998a088cbf',
	'assets/icon.svg': '83051f5bac75f4c8365ace840898779a29a34bb9cf57463cd58bd728e651391c',
	'assets/jetbrains-mono.woff2': '71994b58182d2fc513ba3b7b540a23e4c9b27f75012c14c330229ee7ad0f228a',
	'assets/jetbrains-mono-LICENSE.txt': 'b2fe5e8987594e9ffd1d2ca52a2f5d73eb8335243893c5d6254b5ad69269591d',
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
