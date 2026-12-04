# Station-Nearby Restaurant Database

A Python + SQLite web database system where users can register and browse statements in the format:

> **"Restaurant △△ near ○○ Station is □□"** (`「○○駅の近くの△△というレストランは□□だ」`)

Built purely with the Python standard library (`sqlite3` + a multi-threaded WSGI HTTP server), so it runs immediately on both your local machine and **AWS EC2 (Amazon Linux 2023 / Amazon Linux 2)** without installing external `pip` packages.

---

## Features

- **Register restaurant info**: Select a station from the dropdown and enter the restaurant name and description.
- **Station dropdown list**: Pre-seeded with 23 major stations (with 5 restaurants seeded per station), plus an option in the UI to add new stations.
- **Filter restaurants by station**: Select any station from the dropdown or click a station chip to list all restaurants near that station.
- **No login required**: Open access for viewing, adding, and deleting entries immediately.

---

## Database Schema (SQLite)

When the server starts, `restaurant.db` is created automatically with three tables:

1. `stations` — Station master list (`id`, `name`, `created_at`)
2. `restaurants` — Restaurants linked to a station (`id`, `station_id`, `name`, `created_at`)
3. `reviews` — Descriptions / notes for each restaurant (`id`, `restaurant_id`, `description`, `created_at`)

You can override the database file location by setting the `DATABASE_PATH` environment variable.

---

## Run Locally First

1. **Navigate to the repository root directory**:
   ```bash
   cd restaurant_database
   ```

2. **Start the local web server** (bind to `127.0.0.1` for local-only access, or omit `--host` to use the default `0.0.0.0`):
   ```bash
   python3 app.py --host 127.0.0.1 --port 8000
   ```

3. **Open it in your browser**:
   Visit:
   ```text
   http://localhost:8000/
   ```
   (Or `http://127.0.0.1:8000/`.)

   Press `Ctrl+C` in the terminal to stop the server.

> **Note:** Testing locally will create `restaurant.db` in the project directory (already ignored by `.gitignore`, so it will not be committed to Git).

---

## Deploy on EC2 (Amazon Linux)

### 1. Push changes from local and pull on EC2

Commit and push your local changes to your remote repository, then SSH into your EC2 instance and pull:

```bash
cd ~/restaurant_database   # path to your cloned repository on EC2
git pull origin main
```

### 2. Configure the EC2 Security Group

In the AWS Management Console, open your EC2 instance's **Security Group** and add an **Inbound rule**:

- **Type**: Custom TCP
- **Port range**: `8000`
- **Source**: `0.0.0.0/0` (or your own IP address)

### 3. Start the server on EC2

```bash
python3 app.py
```

By default, the server listens on `0.0.0.0:8000` (change the port with `--port`, e.g., `python3 app.py --port 5000`).

Open the app in your browser at:

```text
http://<EC2-PUBLIC-IPV4>:8000/
```

---

## Optional: Run as a Background Service on EC2 (`systemd`)

To keep the server running after closing your SSH session (example assumes user `ec2-user` and repository path `/home/ec2-user/restaurant_database`):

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

## Run Automated Tests

```bash
python3 -m unittest discover -s tests -v
```
