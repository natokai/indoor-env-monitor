/** 保存できなかったときの通知の文 */
export function describeSaveError(error: unknown): string {
  return `保存できませんでした（${error instanceof Error ? error.message : String(error)}）`;
}
