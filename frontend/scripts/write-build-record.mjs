// npm run build:record の最後に、ビルド記録をリポジトリ直下の .release/build.json に書く（FR-0084）。
// 書く処理は build-record.mjs（テストはそちらを読み込む）。このファイルは読み込まれたら必ず書く入口なので、
// import.meta.main（Node 22.18・24.2 から）に頼らず、engines の範囲のどの Node でも書く。
// 書けなければ例外のまま止める（画面はできているが、記録が古いまま残ることに気づけるように）。

import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { writeBuildRecord } from './build-record.mjs';

// リポジトリ直下
const repoDir = fileURLToPath(new URL('../..', import.meta.url));
const record = writeBuildRecord(repoDir, path.join(repoDir, '.release'), new Date());
console.log(`Wrote the build record (commit: ${record.commit}, dirty: ${record.dirty})`);
