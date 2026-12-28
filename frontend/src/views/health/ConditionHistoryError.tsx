/** 体調の記録を取得できないときの知らせ */
export function ConditionHistoryError({ error, hasData }: { error: Error; hasData: boolean }) {
  return (
    <p className="banner" role="alert">
      体調の記録を取得できません（{error.message}）{hasData && '。表示は最後に取得できた記録です。'}
    </p>
  );
}
