import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { ToastContext, type ShowToast, type ToastKind } from '../app/toast';
import { Icon } from './Icon';

interface ToastMessage {
  id: number;
  text: string;
  kind: ToastKind;
}

/** 表示する時間。失敗は読み終えられるよう長めにする */
const DURATION_MS: Readonly<Record<ToastKind, number>> = {
  success: 3200,
  error: 6000,
};

/** 画面の下に短く出る通知（DSN-0095）。新しい通知が来たら前のものと入れ替える */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [message, setMessage] = useState<ToastMessage>();
  const [visible, setVisible] = useState(false);
  const nextId = useRef(0);

  const show = useCallback<ShowToast>((text, kind = 'success') => {
    nextId.current += 1;
    setMessage({ id: nextId.current, text, kind });
    setVisible(true);
  }, []);

  useEffect(() => {
    if (!message) return;
    const timer = window.setTimeout(() => setVisible(false), DURATION_MS[message.kind]);
    return () => window.clearTimeout(timer);
  }, [message]);

  return (
    <ToastContext.Provider value={show}>
      {children}
      <div
        className={`toast toast--${message?.kind ?? 'success'}${visible ? ' show' : ''}`}
        role="status"
        aria-live="polite"
      >
        {message && (
          <>
            <Icon name={message.kind === 'success' ? 'check' : 'alert'} strokeWidth={2.4} />
            <span>{message.text}</span>
          </>
        )}
      </div>
    </ToastContext.Provider>
  );
}
