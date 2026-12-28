/** Chart.js の部品の登録（使うものだけ登録してファイルを小さくする） */
import {
  Chart,
  Filler,
  Interaction,
  LinearScale,
  LineController,
  LineElement,
  PointElement,
  TimeScale,
  Tooltip,
  type ChartEvent,
  type InteractionItem,
  type InteractionModeFunction,
} from 'chart.js';
import { getRelativePosition } from 'chart.js/helpers';
import 'chartjs-adapter-date-fns';
import annotationPlugin from 'chartjs-plugin-annotation';

Chart.register(
  LineController,
  LineElement,
  PointElement,
  LinearScale,
  TimeScale,
  Tooltip,
  Filler,
  annotationPlugin,
);

Chart.defaults.font.family =
  "-apple-system, BlinkMacSystemFont, 'Hiragino Sans', 'Yu Gothic UI', 'Segoe UI', system-ui, sans-serif";

/** カーソルからこれ以上離れた点は拾わない（電源が切れていた時間・まだ取り込んでいない時間） */
const NEAREST_EACH_MAX_PX = 24;

declare module 'chart.js' {
  interface InteractionModeMap {
    nearestEach: InteractionModeFunction;
  }
}

/**
 * 系列ごとに、カーソルの横位置に最も近い点を1つずつ拾う。
 * 室内（1分ごと）と外（既定10分ごと）のように点の間隔が違う系列を、同じ時刻で並べて出すため。
 */
const nearestEach: InteractionModeFunction = (chart, event, _options, useFinalPosition) => {
  const position = getRelativePosition(event as ChartEvent, chart);
  const { left, right } = chart.chartArea;
  if (position.x < left || position.x > right) return [];
  const items: InteractionItem[] = [];
  chart.data.datasets.forEach((_dataset, datasetIndex) => {
    if (!chart.isDatasetVisible(datasetIndex)) return;
    let best: InteractionItem | undefined;
    let bestDistance = NEAREST_EACH_MAX_PX;
    chart.getDatasetMeta(datasetIndex).data.forEach((element, index) => {
      if ((element as unknown as { skip?: boolean }).skip) return; // 値のない点
      const { x } = element.getProps(['x'], useFinalPosition) as { x: number };
      const distance = Math.abs(x - position.x);
      if (distance <= bestDistance) {
        bestDistance = distance;
        best = { element, datasetIndex, index };
      }
    });
    if (best) items.push(best);
  });
  return items;
};

Interaction.modes.nearestEach = nearestEach;
