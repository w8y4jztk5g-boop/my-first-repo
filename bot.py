import os
import json
import time
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta

API_KEY = os.environ["GEMINI_API_KEY"].strip()

# 混雑・エラー時に順番に試すGeminiモデル候補
MODELS = [
    os.environ.get("GEMINI_MODEL", "gemini-3.8-flash"),
    "gemini-3.5-flash-lite",
    "gemini-2.5-flash",
]

def call_gemini(system_role, user_prompt, retries_per_model=4):
    last_err = None
    for model in MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        payload = {
            "system_instruction": {"parts": [{"text": system_role}]},
            "contents": [{"parts": [{"text": user_prompt}]}],
            "generationConfig": {"temperature": 0.7}
        }
        for attempt in range(retries_per_model):
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": API_KEY
                }
            )
            try:
                with urllib.request.urlopen(req, timeout=90) as res:
                    data = json.loads(res.read().decode("utf-8"))
                    print(f"Success using model: {model}")
                    return data["candidates"][0]["content"]["parts"][0]["text"]
            except urllib.error.HTTPError as e:
                last_err = e
                if e.code in (429, 500, 502, 503, 504) and attempt < retries_per_model - 1:
                    wait_sec = 5 * (attempt + 1)
                    print(f"[{model}] HTTP {e.code}. Retrying in {wait_sec}s...")
                    time.sleep(wait_sec)
                    continue
                print(f"[{model}] failed with HTTP {e.code}. Switching model...")
                break
            except (urllib.error.URLError, TimeoutError) as e:
                last_err = e
                if attempt < retries_per_model - 1:
                    wait_sec = 5 * (attempt + 1)
                    print(f"[{model}] timeout/network ({e}). Retrying in {wait_sec}s...")
                    time.sleep(wait_sec)
                    continue
                print(f"[{model}] timed out repeatedly. Switching model...")
                break
        time.sleep(3)
    raise last_err

def fetch_note_trends():
    urls = [
        "https://note.com/recommend/rss",
        "https://note.com/topic/business/rss",
        "https://note.com/topic/tech/rss"
    ]
    items = []
    for u in urls:
        try:
            req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=15) as res:
                root = ET.fromstring(res.read())
                for item in root.findall(".//item")[:8]:
                    title = item.findtext("title", "")
                    desc = item.findtext("description", "")[:120]
                    items.append(f"- {title} ({desc})")
        except Exception:
            continue
    return "\n".join(items) if items else "トレンド取得失敗（一般的なビジネス・AI・副業トレンドから選定してください）"

def main():
    trends = fetch_note_trends()

    # 1. 分析チーム
    print("--- Stage 1: Analysis ---")
    analysis = call_gemini(
        "あなたはnoteの収益化・データ分析のプロです。トレンドデータから『今読者がお金を払ってでも知りたいテーマ』『記事単体で完結して価値を届けられる構成パターン』『最適な価格帯（300円〜980円）』を分析し、企画書を作成してください。外部サイトや別特典への誘導を前提とせず、記事本文だけで完結する企画にしてください。",
        f"以下の最新noteトレンド一覧を分析し、今日執筆すべき1つのトピック、ターゲット読者、記事単体で完結する構成案、推奨価格を出力してください。\n\n{trends}"
    )
    time.sleep(2)

    # 2. 作成・編集チーム
    print("--- Stage 2: Draft ---")
    draft = call_gemini(
        """あなたは売れっ子noteライター兼編集者です。企画書をもとに、読者の心を掴む無料導入部分、明確な【ここから有料ライン】の区切り、具体的で再現性の高い有料本編を執筆してください。

【絶対ルール】
1. 有料ラインより後に「ここから先は〇〇を公開します」という予告や目次だけを書いて終わらないこと。有料ラインの直後から、具体的な実践手順・そのまま使えるコピペ用プロンプトやテンプレート・失敗回避のチェックリスト・具体例を記事本文の中にすべて書き切ること。
2. 存在しない外部サイト、別ツール、未作成の配布ファイル・動画・LINEなどへの誘導リンクや案内は一切書かないこと。この記事単体を読めば完結する内容にすること。
3. 誇大な表現や根拠のない実績アピールは避け、読者が今すぐ手元で試せる実用的なノウハウとして誠実に書くこと。""",
        f"以下の企画書をもとに、記事単体で完結するnote記事の初稿を執筆してください。\n\n{analysis}"
    )
    time.sleep(2)

    # 3. 悲観的評価チーム
    print("--- Stage 3: Critique ---")
    critique = call_gemini(
        """あなたは非常に辛口で悲観的な読者兼レビュアーです。『こんなありきたりな記事に1円も払いたくない』『買ったのに中身がスカスカで騙された気分になる』という厳しい視点で、初稿の弱点を容赦なく箇条書きで指摘してください。

特に以下の点を厳しくチェックしてください：
- 有料ラインの後に「〜を公開します」といった予告や目次だけ並んでいて、肝心の中身・テンプレート・手順が書き切られていない部分はないか
- 未作成の別ファイルや外部リンクに丸投げしている箇所はないか
- 抽象論ばかりで、読者が今日そのまま真似できる具体性（プロンプト文面・数値基準・チェック項目など）が不足していないか""",
        f"以下のnote記事の初稿を読み、購入を見送りたくなる理由と改善点を厳しく指摘してください。\n\n{draft}"
    )
    time.sleep(2)

    # 4. 最終仕上げチーム
    print("--- Stage 4: Final Polish ---")
    final_article = call_gemini(
        """あなたは敏腕編集長です。初稿に対する悲観的レビューの指摘をすべて解決し、読者が『この記事単体でお金を払う価値があった』と納得する完成度の高いnote記事に仕上げてください。

【最終仕上げの必須条件】
- 有料ライン以降は予告ではなく、具体的なステップ・コピペ用プロンプト／テンプレート・判断基準・チェックリストを省略せずすべて本文内に掲載すること。
- 外部サイトや未作成の特典への誘導は一切入れず、この記事だけで完結させること。
- 最後に、このnoteへ誘導するためのX（旧Twitter）投稿文を3パターン作成すること。""",
        f"【初稿】\n{draft}\n\n【悲観的レビュー（改善指示）】\n{critique}\n\n上記を踏まえて最終版の記事とX告知文3本を出力してください。"
    )
    time.sleep(2)

    # 5. 見出し画像用プロンプト作成（画像生成は行わずプロンプトのみ出力）
    print("--- Stage 5: Image Prompt ---")
    image_prompt = call_gemini(
        "あなたはnote記事の見出し画像デザイナーです。記事の内容に合う横長（16:9 / 1280x670px想定）の見出し画像を作るためのプロンプトを出力してください。画像生成AIにそのまま貼り付けやすい英語プロンプトと、意図がわかる短い日本語補足の両方を提示してください。",
        f"以下の最終記事の内容に合う見出し画像プロンプトを作成してください。\n\n{final_article[:2500]}"
    )

    jst = timezone(timedelta(hours=+9))
    today = datetime.now(jst).strftime("%Y-%m-%d_%H%M")
    os.makedirs("articles", exist_ok=True)
    filepath = f"articles/{today}.md"

    output = f"""# 自動生成レポート ({today} JST)

## 1. 分析チームの企画書
{analysis}

---

## 2. 悲観的評価チームのダメ出しログ
{critique}

---

## 3. 最終仕上げ記事（noteコピペ用＋X告知文）
{final_article}

---

## 4. 見出し画像生成用プロンプト（手動生成用）
{image_prompt}
"""
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(output)
    print(f"Saved: {filepath}")

if __name__ == "__main__":
    main()
