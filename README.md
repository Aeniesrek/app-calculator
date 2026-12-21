# app-calculator

ブラウザで操作する電卓と、計算履歴（DynamoDB に保存）のアプリです。app-hosting-kit のテンプレートから生成しています。

- 計算は `app/calculator.py`（式を構文木に変換し、許可した四則演算だけを Decimal で評価する。`eval` は使わない）
- API：`POST /api/calculate`（`expression`）／`GET /api/history`（新しい順・既定20件）
- 旧リポジトリ `aws-calculator` を app-hosting-kit 方式で作り直したもの（計算履歴は移行していない）
- 現在は app-hosting-kit の v1 タグ作成前のため、`develop` を参照している

## 構成

| パス | 内容 | 変更 |
|---|---|---|
| `app/` | アプリケーションコード（画面・API） | ✅ 自分のアプリに置き換える |
| `tests/unit/` `tests/e2e/` | ユニットテスト・E2E テスト | ✅ |
| `app.yaml` | アプリ設定（アプリ名・デプロイ先クラウド・リソースサイズ・データストア） | ✅ 約束事 3章のスキーマに従う |
| `Dockerfile` `requirements*.txt` | コンテナイメージ・依存パッケージ | ✅ 要件（PORT・/health）を満たす範囲で |
| `.github/workflows/` | app-hosting-kit の再利用ワークフローを呼び出すだけのファイル | ⚠️ kit のバージョンを上げるときのみ |

インフラ定義（Terraform）はこのリポジトリには置きません。app-hosting-kit が `app.yaml` を読んで構成します。

## アプリケーションの要件（約束事 5章）

1. 待ち受けポートは環境変数 `PORT`（未設定時は 8000）
2. `GET /health` はデータストアに依存せず 200 を返す
3. データストアは `hosting_kit.storage` 経由でのみ使う（アプリケーションコードから `boto3` などを呼ばない）
4. ローカルではデータストアなしで動作する（`APP_CLOUD` 未設定時はインメモリ実装）
5. テストは `tests/unit`（クラウド不要）と `tests/e2e`（`BASE_URL`）
6. ログは標準出力に出す／実行環境が毎晩削除されても問題ない設計にする

## ローカル実行

```bash
python -m venv .venv && . .venv/Scripts/activate   # Mac/Linux は .venv/bin/activate
pip install -r requirements-dev.txt
pytest && ruff check .
uvicorn app.main:app --reload
BASE_URL=http://127.0.0.1:8000 pytest tests/e2e
```

## デプロイ・destroy

- `develop` に push → CI
- `main` に push → 本番デプロイ（**課金が発生する**）。AWS では毎晩 0:00 JST に app-runtime が自動で destroy される
- 手動 destroy：Actions → Destroy (prod) → Run workflow
- クラウドの移行：`app.yaml` の `cloud:` を変更する（参照中の kit バージョンが対応している場合）

## app-hosting-kit のバージョンを上げる

`app.yaml` の `kit_version`、`.github/workflows/*.yml` の `@v1`、`requirements.txt` の `v1.zip` を **同じバージョンに揃えて** 変更する。
一致していない場合、デプロイワークフローの安全チェックでエラーになる。
