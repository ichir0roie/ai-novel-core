/** API の向き先が Lambda の関数 URL なら、そのリージョン。手元の API なら undefined。
 * 関数 URL に向いている(= 公開の API を署名付きで呼ぶ)画面は、ログインの設定が無ければ動かさない */
export const lambdaUrlRegion = (apiUrl: string): string | undefined =>
  /\.lambda-url\.([a-z0-9-]+)\.on\.aws$/.exec(new URL(apiUrl).hostname)?.[1];
