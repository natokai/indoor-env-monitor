import { Icon } from '../../components/Icon';
import { SETUP_ERROR_TEXTS, type SetupErrorCode } from '../../lib/deviceSetup/setupError';
import type { SetupFlow, SetupState, WriteReason } from '../../lib/deviceSetup/setupFlow';
import { WifiForm } from './WifiForm';

/** 画面から呼ぶ操作（部品を読み込むまでは、まだない） */
export type SetupActions = Pick<
  SetupFlow,
  'start' | 'write' | 'connectWifi' | 'keepWifi' | 'confirmReset'
> | null;

interface SetupStepsProps {
  state: SetupState;
  flow: SetupActions;
}

const STAGES = ['USB でつなぐ', '書き込む', 'Wi-Fi を選ぶ', '仕上げ'] as const;

/** いまの段階（STAGES の番号）。済んだら STAGES の数 */
function stageOf(state: SetupState): number | null {
  switch (state.step) {
    case 'start':
    case 'checking':
      return 0;
    case 'confirm':
    case 'writing':
    case 'starting':
      return 1;
    case 'wifi':
    case 'connecting':
      return 2;
    case 'pairing':
      return 3;
    case 'done':
      return STAGES.length;
    case 'failed':
      return null;
  }
}

/** 端末の準備の、いまの段階の案内と操作（DSN-0090） */
export function SetupSteps({ state, flow }: SetupStepsProps) {
  const stage = stageOf(state);
  return (
    <div className="stack">
      {stage != null && (
        <ol className="setup-stages">
          {STAGES.map((label, i) => (
            <li
              key={label}
              className={i < stage ? 'is-done' : undefined}
              aria-current={i === stage ? 'step' : undefined}
            >
              {label}
              {i < stage && <Icon name="check" />}
            </li>
          ))}
        </ol>
      )}
      <section className="card setting setup" aria-live="polite">
        <CurrentStep state={state} flow={flow} />
      </section>
    </div>
  );
}

function CurrentStep({ state, flow }: SetupStepsProps) {
  switch (state.step) {
    case 'start':
      return <StartStep flow={flow} />;
    case 'checking':
      return <Waiting title="端末を確かめています" note="10秒ほどかかります。" />;
    case 'confirm':
      return <ConfirmStep reason={state.reason} flow={flow} />;
    case 'writing':
      return <WritingStep percent={state.percent} />;
    case 'starting':
      return <Waiting title="端末を起動しています" note="20秒ほどかかります。" />;
    case 'wifi':
      return (
        <WifiForm
          networks={state.networks}
          configured={state.configured}
          failed={state.failed}
          onConnect={(ssid, password) => void flow?.connectWifi(ssid, password)}
          onKeep={() => void flow?.keepWifi()}
        />
      );
    case 'connecting':
      return <Waiting title="端末を Wi-Fi につないでいます" note="30秒ほどかかります。" />;
    case 'pairing':
      return (
        <Waiting title="この PC とだけ通信できるようにしています" note="暗号化の鍵を作り、端末に入れています。1分ほどかかることがあります。" />
      );
    case 'done':
      return <DoneStep />;
    case 'failed':
      return <FailedStep code={state.code} flow={flow} />;
  }
}

function StartStep({ flow }: { flow: SetupActions }) {
  return (
    <>
      <h2>端末を USB で PC につなぐ</h2>
      <ol className="setup-list">
        <li>配線が済んだ端末を、データ通信ができる USB ケーブルで PC につなぎます。</li>
        <li>下のボタンを押すと、ブラウザが端末の一覧を出します。</li>
        <li>「CP2102」と付いたものを選び、「接続」を押します。</li>
      </ol>
      <button type="button" className="btn btn-primary" disabled={!flow} onClick={() => void flow?.start()}>
        端末を選ぶ
      </button>
      <details>
        <summary>一覧に何も出ないとき</summary>
        <ul className="setup-list">
          <li>充電専用のケーブルでは出ません。別のケーブルに替えてください。</li>
          <li>
            Windows Update の「オプションの更新プログラム」に「Silicon Labs」のドライバーがあれば入れて、つなぎ直してください。
          </li>
        </ul>
      </details>
    </>
  );
}

const CONFIRM_TEXTS: Readonly<Record<WriteReason, { title: string; note: string; button: string }>> = {
  new: {
    title: 'この端末に、室内環境モニターを書き込みます',
    note: '端末に入っているプログラムと記録は、すべて消えます。',
    button: '書き込む',
  },
  update: {
    title: '端末のプログラムを新しくします',
    note: 'Wi-Fi の設定と、端末の中の記録は残ります。',
    button: '新しくする',
  },
  reset: {
    title: '端末を消して、準備し直します',
    note: '端末の中の、まだ取り込んでいない記録と Wi-Fi の設定は消えます。この PC に取り込んだ記録は残ります。',
    button: '消して書き込む',
  },
};

function ConfirmStep({ reason, flow }: { reason: WriteReason; flow: SetupActions }) {
  const { title, note, button } = CONFIRM_TEXTS[reason];
  return (
    <>
      <h2>{title}</h2>
      <p>{note}</p>
      <p className="setting-note">2分ほどかかります。</p>
      <div className="setup-actions">
        <button type="button" className="btn btn-primary" onClick={() => void flow?.write(reason)}>
          {button}
        </button>
        <a className="btn btn-secondary" href="#settings">
          やめる
        </a>
      </div>
    </>
  );
}

function WritingStep({ percent }: { percent: number }) {
  return (
    <>
      <h2>書き込んでいます</h2>
      <progress className="setup-progress" max={100} value={percent} aria-label="書き込みの進み具合" />
      <p>{percent > 0 ? `${percent}%` : '準備しています…'}</p>
      <p className="setting-note">終わるまで、ケーブルを抜いたり、この画面を閉じたりしないでください。</p>
    </>
  );
}

function Waiting({ title, note }: { title: string; note: string }) {
  return (
    <>
      <h2>{title}</h2>
      <progress className="setup-progress" aria-label={title} />
      <p className="setting-note">{note}</p>
    </>
  );
}

function DoneStep() {
  return (
    <>
      <h2>準備ができました</h2>
      <p>1分ごとに測り、記録は自動でこの PC に届きます。最初の値が出るまで、数分かかります。</p>
      <p>端末は USB 充電器につなぎ替えて、好きな場所に置けます。</p>
      <a className="btn btn-primary" href="#overview">
        概要を見る
      </a>
    </>
  );
}

function FailedStep({ code, flow }: { code: SetupErrorCode; flow: SetupActions }) {
  const { title, hints } = SETUP_ERROR_TEXTS[code];
  return (
    <>
      <h2>{title}</h2>
      <ul className="setup-list">
        {hints.map((hint) => (
          <li key={hint}>{hint}</li>
        ))}
      </ul>
      {code === 'key_mismatch' ? (
        <button type="button" className="btn btn-primary" onClick={() => flow?.confirmReset()}>
          端末を消して準備し直す
        </button>
      ) : (
        <button type="button" className="btn btn-primary" onClick={() => void flow?.start()}>
          もう一度始める
        </button>
      )}
    </>
  );
}
