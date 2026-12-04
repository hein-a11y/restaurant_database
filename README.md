# 駅近レストランデータベース (Restaurant Database System)

「**○○駅の近くの△△というレストランは□□だ**」という情報を登録・検索できる Python + SQLite 製の Web データベースシステムです。

外部パッケージへの依存がない Python 標準ライブラリ構成（`sqlite3` + マルチスレッド WSGI サーバー）のため、**EC2 (Amazon Linux 2023 / Amazon Linux 2)** 上で `pip` のセットアップなしに `python3 app.py` だけですぐに起動できます。

---

## 主な機能（要件対応）

- **「○○駅の近くの△△というレストランは□□だ」の入力**: フォームから駅・レストラン名・特徴を入力してデータベースに保存
- **「○○駅」を一覧から選択可能**: 初期登録済みの主要駅プルダウンから選択可能（選択肢にない駅も画面から追加可能）
- **「○○駅」近くのレストラン一覧表示**: プルダウンまたは駅タグをクリックして、指定した駅近くのレストランを絞り込み表示
- **ログイン機能不要**: 認証なしでブラウザからすぐに閲覧・投稿可能

---

## データベース構成 (SQLite)

起動時に `restaurant.db` が自動生成され、以下の3テーブルが作成されます。

1. `stations` — 駅マスタ（`id`, `name`, `created_at`）
2. `restaurants` — 各駅のレストラン（`id`, `station_id`, `name`, `created_at`）
3. `reviews` — レストランの特徴・情報「□□」（`id`, `restaurant_id`, `description`, `created_at`）

---

## ローカル / EC2 (Amazon Linux) での起動方法

### 1. ローカルで変更を push し、EC2 側で pull する

既に EC2 上にリポジトリを clone 済みの場合は、手元から GitHub 等へ push した後、EC2 (Amazon Linux) に SSH 接続して最新コードを取得します。

```bash
cd ~/restaurant_database   # clone したディレクトリへ移動
git pull origin main
```

### 2. AWS EC2 セキュリティグループの設定

AWS マネジメントコンソールで対象の EC2 インスタンスの **セキュリティグループ (Security Group)** を開き、**インバウンドルール (Inbound rules)** に以下を追加してください。

- **タイプ**: カスタム TCP (Custom TCP)
- **ポート範囲**: `8000`
- **ソース**: `0.0.0.0/0`（または自分の IP アドレス）

### 3. サーバーを起動する

```bash
python3 app.py
```

デフォルトで `0.0.0.0:8000` で待ち受けます（ポート変更例: `python3 app.py --port 5000`）。

ブラウザで以下の URL にアクセスしてください：

```text
http://<EC2のパブリックIPv4アドレス>:8000/
```

---

## （任意）EC2 Amazon Linux で常駐化する場合 (`systemd`)

SSH を切断してもサーバーを動かし続けたい場合は、`systemd` サービスとして登録できます（`ec2-user` で `/home/ec2-user/restaurant_database` に clone している場合の例）：

```bash
sudo tee /etc/systemd/system/restaurant-db.service > /dev/null << 'EOF'
[Unit]
Description=Restaurant Database Web Server
After=network.target

[Service]
Type=simple
User=ec2-user
WorkingDirectory=/home/ec2-user/restaurant_database
ExecStart=/usr/bin/python3 /home/ec2-user/restaurant_database/app.py --host 0.0.0.0 --port 8000
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now restaurant-db
sudo systemctl status restaurant-db
```

---

## テストの実行

```bash
python3 -m unittest discover -s tests -v
```
