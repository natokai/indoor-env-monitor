# 他者の著作物

このアプリのコードは、次のものを除き、[MIT License](LICENSE) で公開しています。

| 場所 | 元にしたもの | 利用条件 |
|---|---|---|
| `frontend/src/lib/jmaWeatherCodes.ts` の、天気コードと日本語の対応 | [気象庁ホームページ](https://www.jma.go.jp/bosai/forecast/)の天気予報の画面が持つ対応表を加工して作成 | [気象庁ホームページの利用規約](https://www.jma.go.jp/jma/kishou/info/coment.html)（[公共データ利用規約（第1.0版）](https://www.digital.go.jp/resources/open_data/public_data_license_v1.0)） |
| `backend/tests/test_jma.py` の、天気予報とアメダスの応答の例 | 気象庁ホームページの[天気予報](https://www.jma.go.jp/bosai/forecast/)と[アメダス](https://www.jma.go.jp/bosai/amedas/)のデータ（2026年11月15日、東京）を加工して作成。11時の発表の例など、テストのために作った値を含み、実際の予報や観測とは異なる | 同上 |
| `frontend/src/components/Icon.tsx` の、右上がりの折れ線（`trends`）と右向きの山形（`chevron`） | [Tabler Icons](https://github.com/tabler/tabler-icons) の `trending-up` の折れ線、`chevron-right` と同じ形 | MIT License（[全文](#tabler-icons)） |
| `scripts/noto-sans-jp-license.txt` | [Noto Sans JP](https://fonts.google.com/noto/specimen/Noto+Sans+JP) の著作権表示と、SIL Open Font License 1.1 の全文 | 改変せずに配る |

## 取得するデータ

どれも、アプリが実行中に取得します。

| 取得元 | 利用条件と出典 |
|---|---|
| 気象庁（天気予報、アメダス、予報の区域と地点の表） | [気象庁ホームページの利用規約](https://www.jma.go.jp/jma/kishou/info/coment.html)（[公共データ利用規約（第1.0版）](https://www.digital.go.jp/resources/open_data/public_data_license_v1.0)）。出典：気象庁ホームページの[天気予報](https://www.jma.go.jp/bosai/forecast/)と[アメダス](https://www.jma.go.jp/bosai/amedas/)のデータを加工して作成 |
| 国土地理院（座標から市区町村を調べる、[地理院地図](https://maps.gsi.go.jp/)の逆ジオコーダと、市区町村の名前の表） | [国土地理院コンテンツ利用規約](https://www.gsi.go.jp/kikakuchousei/kikakuchousei40182.html)（公共データ利用規約（第1.0版））。出典：国土地理院ウェブサイトのデータを加工して作成 |
| Open-Meteo（選んだとき） | データは [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)（[利用条件](https://open-meteo.com/en/licence)）。無料で使えるのは非商用だけです。出典：[Weather data by Open-Meteo.com](https://open-meteo.com/)（単位の丸めと、日本語の天気の名前への変換をしています）。値のそばにリンクを置く条件があるので、概要の「外の天気」の取得元の名前をリンクにしています |

## ライセンスの全文

### Tabler Icons

```text
MIT License

Copyright (c) 2020-2026 Paweł Kuna

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
