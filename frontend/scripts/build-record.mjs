// ビルド記録の書き込み（FR-0084）。npm run build:record の最後に write-build-record.mjs から呼ばれる。
// 画面をどの版からビルドしたかを、あとから確かめるための記録。Node の標準機能だけで書く。

import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

export const BUILD_RECORD_FILE = 'build.json';
const RECORD_FORMAT = 1;
// 40 桁（SHA-1）か 64 桁（SHA-256）の小文字の 16 進数
const COMMIT_HASH = /^(?:[0-9a-f]{40}|[0-9a-f]{64})$/;
// git が応答しないときに、ビルドを待たせ続けないため
const GIT_TIMEOUT_MS = 10_000;

/** git を呼ぶ（シェルは介さない）。呼べなかったとき（git がない、時間切れ）は null。 */
function runGit(repoDir, args) {
  const result = spawnSync('git', ['-C', repoDir, ...args], {
    encoding: 'utf8',
    stdio: ['ignore', 'pipe', 'pipe'],
    timeout: GIT_TIMEOUT_MS,
  });
  return result.error === undefined ? result : null;
}

function headCommit(repoDir) {
  const result = runGit(repoDir, ['rev-parse', '--verify', '-q', 'HEAD']);
  if (result === null || result.status !== 0) return null;
  const commit = result.stdout.trim();
  return COMMIT_HASH.test(commit) ? commit : null;
}

/** 追跡しているファイルに未コミットの変更があるか。 */
function hasUncommittedChanges(repoDir) {
  const result = runGit(repoDir, ['--no-optional-locks', 'status', '--porcelain', '--untracked-files=no']);
  if (result === null || result.status !== 0) return null;
  return result.stdout.trim() !== '';
}

/**
 * ビルド記録を releaseDir の build.json に書き、書いた記録を返す。
 * Git の版を取得できなくても、commit と dirty を null にして書く（ビルドは止めない）。
 * 書きかけのファイルを読まれないよう、一時ファイルに書いてから置き換える。
 */
export function writeBuildRecord(repoDir, releaseDir, recordedAt) {
  const commit = headCommit(repoDir);
  const dirty = commit === null ? null : hasUncommittedChanges(repoDir);
  // 形式にない項目（パス・ブランチ名など）は書かない
  const record = { format: RECORD_FORMAT, recordedAt: recordedAt.toISOString(), commit, dirty };
  fs.mkdirSync(releaseDir, { recursive: true });
  const file = path.join(releaseDir, BUILD_RECORD_FILE);
  const temp = `${file}.tmp`;
  fs.writeFileSync(temp, `${JSON.stringify(record)}\n`, 'utf8');
  fs.renameSync(temp, file);
  return record;
}
