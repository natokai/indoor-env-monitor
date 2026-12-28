/** 画面の下に短く出る通知（DSN-0095）の呼び出し口 */
import { createContext, useContext } from 'react';

export type ToastKind = 'success' | 'error';

export type ShowToast = (text: string, kind?: ToastKind) => void;

export const ToastContext = createContext<ShowToast | null>(null);

export function useToast(): ShowToast {
  const show = useContext(ToastContext);
  if (!show) throw new Error('useToast must be used inside <ToastProvider>');
  return show;
}
