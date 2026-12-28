// ビルド記録の書き込み（FR-0084）のテスト。記録は一時フォルダに書き、リポジトリの .release には書かない。

import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { BUILD_RECORD_FILE, writeBuildRecord } from './build-record.mjs';

const RECORDED_AT = new Date('2020-01-05T01:00:03.123Z');
// 記録は小さいままにする
const MAX_RECORD_BYTES = 4096;
// 利用者の git の設定（グローバル）は変えない。テストに要る値は、このコマンドだけに渡す
// （改行の変換の警告を出さない・署名しない）
const GIT_TEST_CONFIG = [
  '-c', 'user.name=test',
  '-c', 'user.email=test@example.invalid',
  '-c', 'commit.gpgsign=false',
  '-c', 'core.autocrlf=false',
];

function git(repo, ...args) {
  return execFileSync('git', ['-C', repo, ...GIT_TEST_CONFIG, ...args], { encoding: 'utf8' }).trim();
}

function readRecord(releaseDir) {
  return JSON.parse(fs.readFileSync(path.join(releaseDir, BUILD_RECORD_FILE), 'utf8'));
}

describe('writeBuildRecord', () => {
  let tmp;
  let repo;
  let releaseDir;

  beforeEach(() => {
    tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'build-record-'));
    repo = path.join(tmp, 'repo');
    releaseDir = path.join(tmp, 'release');
    fs.mkdirSync(repo);
    git(repo, 'init', '-q');
    fs.writeFileSync(path.join(repo, 'tracked.txt'), 'a\n');
    git(repo, 'add', 'tracked.txt');
    git(repo, 'commit', '-q', '-m', 'init');
  });

  afterEach(() => {
    vi.unstubAllEnvs();
    fs.rmSync(tmp, { recursive: true, force: true });
  });

  it('writes only the format fields (no pid)', () => {
    const record = writeBuildRecord(repo, releaseDir, RECORDED_AT);
    const head = git(repo, 'rev-parse', 'HEAD');
    const expected = { format: 1, recordedAt: '2020-01-05T01:00:03.123Z', commit: head, dirty: false };
    expect(readRecord(releaseDir)).toStrictEqual(expected);
    expect(record).toStrictEqual(expected);
    expect(head).toMatch(/^(?:[0-9a-f]{40}|[0-9a-f]{64})$/);
  });

  it('stays within the size limit', () => {
    writeBuildRecord(repo, releaseDir, RECORDED_AT);
    expect(fs.statSync(path.join(releaseDir, BUILD_RECORD_FILE)).size).toBeLessThanOrEqual(MAX_RECORD_BYTES);
  });

  it('marks a tracked change as dirty', () => {
    fs.writeFileSync(path.join(repo, 'tracked.txt'), 'b\n');
    expect(writeBuildRecord(repo, releaseDir, RECORDED_AT).dirty).toBe(true);
  });

  it('does not mark an untracked file as dirty', () => {
    fs.writeFileSync(path.join(repo, 'untracked.txt'), 'c\n');
    expect(writeBuildRecord(repo, releaseDir, RECORDED_AT).dirty).toBe(false);
  });

  it('writes nulls outside a repository', () => {
    const outside = path.join(tmp, 'outside');
    fs.mkdirSync(outside);
    writeBuildRecord(outside, releaseDir, RECORDED_AT);
    expect(readRecord(releaseDir)).toMatchObject({ commit: null, dirty: null });
  });

  it('writes nulls when git cannot be run', () => {
    vi.stubEnv('PATH', '');
    writeBuildRecord(repo, releaseDir, RECORDED_AT);
    expect(readRecord(releaseDir)).toMatchObject({ commit: null, dirty: null });
  });

  it('leaves no temporary file and replaces the previous record', () => {
    writeBuildRecord(repo, releaseDir, RECORDED_AT);
    writeBuildRecord(repo, releaseDir, new Date('2020-01-06T00:00:00.000Z'));
    expect(fs.readdirSync(releaseDir)).toStrictEqual([BUILD_RECORD_FILE]);
    expect(readRecord(releaseDir).recordedAt).toBe('2020-01-06T00:00:00.000Z');
  });

  it('creates a missing folder', () => {
    const nested = path.join(tmp, 'a', 'b');
    writeBuildRecord(repo, nested, RECORDED_AT);
    expect(fs.existsSync(path.join(nested, BUILD_RECORD_FILE))).toBe(true);
  });
});
