// 電卓画面の動き。ブラウザの中で動く JavaScript。
// ボタンを押したら式を組み立て、「=」でサーバー（main.py）に計算を頼み、結果と履歴を表示する。

// 画面の部品を、HTML の id を手がかりに取ってくる。
const display = document.getElementById("display"); // 式・答えの表示欄
const errorBox = document.getElementById("error"); // エラーメッセージ欄
const historyList = document.getElementById("history"); // 履歴の一覧

// サーバーから履歴を取ってきて、一覧に表示し直す。
// async / await ＝ 「サーバーの返事を待ってから次へ進む」ための書き方。
async function loadHistory() {
  const res = await fetch("/api/history"); // GET /api/history を呼ぶ
  if (!res.ok) return; // 失敗したら何もしない
  const items = await res.json(); // 返事（JSON）を JavaScript のデータに変換
  // 一覧の中身を、1件ずつ作った <li> で丸ごと入れ替える。
  historyList.replaceChildren(
    ...items.map((item) => {
      const li = document.createElement("li");
      // textContent は「ただの文字」として入れる。
      // innerHTML と違い、式に <script> などが混ざっていても実行されない（安全対策）。
      li.textContent = `${item.expression} = ${item.result}`;
      return li;
    })
  );
}

// 「=」ボタンや Enter キーで呼ばれる。サーバーに計算を頼む。
async function evaluate() {
  errorBox.textContent = ""; // 前のエラー表示を消す
  // POST /api/calculate に {"expression": "1+2"} の形で式を送る。
  const res = await fetch("/api/calculate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ expression: display.value }),
  });
  const body = await res.json();
  // エラー（400など）なら、サーバーが返したメッセージを表示して終わる。
  if (!res.ok) {
    errorBox.textContent = typeof body.detail === "string" ? body.detail : "入力内容を確認してください";
    return;
  }
  display.value = body.result; // 答えを表示欄に出す
  await loadHistory(); // 履歴を取り直す
}

// ---- ボタンと処理を結びつける（イベントリスナー） ----

// data-key を持つボタン（数字・記号）は、押すとその文字を表示欄の末尾に足す。
document.querySelectorAll("[data-key]").forEach((btn) =>
  btn.addEventListener("click", () => { display.value += btn.dataset.key; })
);
// C ボタン：表示欄とエラーを空にする。
document.getElementById("btn-clear").addEventListener("click", () => {
  display.value = "";
  errorBox.textContent = "";
});
// = ボタン、または表示欄で Enter キー：計算する。
document.getElementById("btn-equals").addEventListener("click", evaluate);
display.addEventListener("keydown", (e) => { if (e.key === "Enter") evaluate(); });

// ---- ページを開いたときに1回だけ実行 ----

// /health からバージョンを取ってきて、画面の一番下に表示する。
fetch("/health").then((r) => r.json()).then((h) => {
  document.getElementById("version").textContent = `version: ${h.version}`;
});
loadHistory(); // 最初の履歴を表示
