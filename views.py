"""HTML rendering layer for the restaurant database web UI."""

from __future__ import annotations

import html
from typing import Any


def _esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def render_index_page(
    *,
    stations: list[dict[str, Any]],
    restaurants: list[dict[str, Any]],
    selected_station: dict[str, Any] | None = None,
    form_station_id: int | None = None,
    form_restaurant_name: str = "",
    form_description: str = "",
    flash_message: str | None = None,
    flash_type: str = "success",
) -> str:
    """Render the main page with station selector, registration form, and list."""
    active_form_station_id = (
        form_station_id
        if form_station_id is not None
        else (selected_station["id"] if selected_station else None)
    )

    # Alert message banner
    alert_html = ""
    if flash_message:
        alert_class = "alert-error" if flash_type == "error" else "alert-success"
        alert_html = f'<div class="alert {alert_class}" role="status">{_esc(flash_message)}</div>'

    # Options for registration form station select
    form_station_options: list[str] = []
    for st in stations:
        selected_attr = " selected" if st["id"] == active_form_station_id else ""
        form_station_options.append(
            f'<option value="{st["id"]}"{selected_attr}>{_esc(st["name"])}駅</option>'
        )

    # Options for filter station select
    all_selected = " selected" if selected_station is None else ""
    filter_station_options: list[str] = [
        f'<option value=""{all_selected}>すべての駅を表示</option>'
    ]
    for st in stations:
        selected_attr = (
            " selected"
            if (selected_station and st["id"] == selected_station["id"])
            else ""
        )
        count_label = f'（{st["restaurant_count"]}件）'
        filter_station_options.append(
            f'<option value="{st["id"]}"{selected_attr}>{_esc(st["name"])}駅 {count_label}</option>'
        )

    # Quick filter chips (show stations with registered restaurants + currently selected)
    total_restaurants = sum(int(st["restaurant_count"]) for st in stations)
    all_chip_cls = "chip chip-active" if selected_station is None else "chip"
    chips: list[str] = [
        f'<a href="/" class="{all_chip_cls}">すべて ({total_restaurants})</a>'
    ]
    for st in stations:
        is_selected = selected_station is not None and st["id"] == selected_station["id"]
        if st["restaurant_count"] > 0 or is_selected:
            chip_cls = "chip chip-active" if is_selected else "chip"
            chips.append(
                f'<a href="/?station_id={st["id"]}" class="{chip_cls}">'
                f'{_esc(st["name"])}駅 ({st["restaurant_count"]})</a>'
            )
    chips_html = "\n".join(chips)

    # Heading for restaurant list
    if selected_station:
        heading_title = f'「{_esc(selected_station["name"])}駅」近くのレストラン一覧'
    else:
        heading_title = "登録されているレストラン一覧（すべての駅）"

    # Restaurant cards
    if not restaurants:
        if selected_station:
            empty_msg = (
                f'「{_esc(selected_station["name"])}駅」近くのレストランはまだ登録されていません。'
                "上のフォームから最初の1件を登録してみましょう！"
            )
        else:
            empty_msg = (
                "レストラン情報がまだ登録されていません。"
                "上のフォームから「○○駅の近くの△△というレストランは□□だ」を入力してください。"
            )
        restaurants_html = f'<div class="empty-state">{empty_msg}</div>'
    else:
        cards: list[str] = []
        current_filter_val = str(selected_station["id"]) if selected_station else ""
        for rest in restaurants:
            st_name = _esc(rest["station_name"])
            r_name = _esc(rest["restaurant_name"])
            st_id = int(rest["station_id"])

            review_items: list[str] = []
            for rev in rest["reviews"]:
                desc = _esc(rev["description"])
                created = _esc(rev["created_at"])
                rev_id = int(rev["id"])
                review_items.append(
                    f"""
                    <li class="review-item">
                        <span class="review-sentence">
                            「<strong>{st_name}駅</strong>の近くの<strong>{r_name}</strong>というレストランは<span class="review-highlight">{desc}</span>だ」
                        </span>
                        <div class="review-meta">
                            <span class="timestamp">{created}</span>
                            <form method="post" action="/reviews/delete" style="margin:0;">
                                <input type="hidden" name="review_id" value="{rev_id}">
                                <input type="hidden" name="return_station_id" value="{_esc(current_filter_val)}">
                                <button type="submit" class="btn-danger-link" title="この情報を削除">削除</button>
                            </form>
                        </div>
                    </li>
                    """
                )

            reviews_ul = "\n".join(review_items)
            cards.append(
                f"""
                <article class="restaurant-item">
                    <div class="restaurant-header">
                        <a class="station-tag" href="/?station_id={st_id}">{st_name}駅</a>
                        <h4 class="restaurant-name">{r_name}</h4>
                    </div>
                    <ul class="review-list">
                        {reviews_ul}
                    </ul>
                </article>
                """
            )
        restaurants_html = f'<div class="restaurant-list">{"".join(cards)}</div>'

    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>駅近レストランデータベース</title>
    <link rel="stylesheet" href="/static/style.css">
</head>
<body>
    <header class="site-header">
        <div class="container">
            <h1><a href="/">駅近レストランデータベース</a></h1>
            <p class="site-subtitle">「○○駅の近くの△△というレストランは□□だ」を登録・検索できるシステム</p>
        </div>
    </header>

    <main class="container">
        {alert_html}

        <section class="card" aria-labelledby="register-heading">
            <h2 id="register-heading" class="card-title">レストラン情報を入力する</h2>
            <p class="card-desc">一覧から駅を選択し、レストラン名と特徴・感想を入力して登録できます（ログイン不要）。</p>

            <form method="post" action="/restaurants" class="sentence-form">
                <div class="sentence-row">
                    <span class="sentence-text">「</span>
                    <div class="field-group">
                        <select name="station_id" class="input-select" aria-label="駅を選択" required>
                            {"".join(form_station_options)}
                        </select>
                    </div>
                    <span class="sentence-text">の近くの</span>
                    <div class="field-group">
                        <input
                            type="text"
                            name="restaurant_name"
                            class="input-text input-restaurant"
                            placeholder="△△（例：グリル満天）"
                            value="{_esc(form_restaurant_name)}"
                            maxlength="100"
                            aria-label="レストラン名"
                            required
                        >
                    </div>
                    <span class="sentence-text">というレストランは</span>
                    <div class="field-group" style="flex:1;">
                        <input
                            type="text"
                            name="description"
                            class="input-text input-description"
                            placeholder="□□（例：ハンバーグが絶品でランチがお得）"
                            value="{_esc(form_description)}"
                            maxlength="500"
                            aria-label="レストランの特徴・情報"
                            required
                        >
                    </div>
                    <span class="sentence-text">だ」</span>
                </div>
                <div class="form-actions">
                    <button type="submit" class="btn btn-primary">登録する</button>
                </div>
            </form>

            <details class="station-adder">
                <summary>選択肢にない駅を一覧に追加する</summary>
                <form method="post" action="/stations" class="inline-form">
                    <input
                        type="text"
                        name="station_name"
                        class="input-text"
                        placeholder="駅名を入力（例：本郷三丁目）"
                        maxlength="50"
                        required
                    >
                    <button type="submit" class="btn btn-secondary">駅を追加</button>
                </form>
            </details>
        </section>

        <section class="card" aria-labelledby="search-heading">
            <h2 id="search-heading" class="card-title">駅近くのレストランを一覧する</h2>
            <p class="card-desc">駅を選択すると、その駅の近くにあるレストランを一覧表示します。</p>

            <form method="get" action="/" class="filter-bar">
                <label for="filter-station">駅を選択：</label>
                <select
                    id="filter-station"
                    name="station_id"
                    class="input-select"
                    onchange="this.form.submit()"
                >
                    {"".join(filter_station_options)}
                </select>
                <button type="submit" class="btn btn-secondary">一覧を表示</button>
            </form>

            <div class="station-chips" aria-label="登録のある駅クイック選択">
                {chips_html}
            </div>

            <div class="list-heading">
                <h3>{heading_title}</h3>
                <span class="count-badge">{len(restaurants)}件のレストラン</span>
            </div>

            {restaurants_html}
        </section>
    </main>

    <footer class="site-footer">
        <div class="container">
            Restaurant Database System — Powered by Python &amp; SQLite
        </div>
    </footer>
</body>
</html>
"""
