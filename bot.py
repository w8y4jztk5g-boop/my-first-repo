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
        "あなたはnoteの収益化・データ分析のプロです。トレンドデータから『今読者がお金を払ってでも知りたいテーマ』『売れる記事構成パターン』『最適な価格帯（300円〜980円）』を分析し、企画書を作成してください。",
        f"以下の最新noteトレンド一覧を分析し、今日執筆すべき1つのトピック、ターゲット読者、構成案、推奨価格を出力してください。\n\n{trends}"
    )
    time.sleep(2)

    # 2. 作成・編集チーム
    print("--- Stage 2: Draft ---")
    draft = call_gemini(
        "あなたは売れっ子noteライター兼編集者です。企画書をもとに、読者の心を掴む無料導入部分、明確な【ここから有料ライン】の区切り、具体的で再現性の高い有料本編を執筆してください。",
        f"以下の企画書をもとに、note記事の初稿を執筆してください。\n\n{analysis}"
    )
    time.sleep(2)

    # 3. 悲観的評価チーム
    print("--- Stage 3: Critique ---")
    critique = call_gemini(
        "あなたは非常に辛口で悲観的な読者兼レビュアーです。『こんなありきたりな記事に1円も払いたくない』『途中で読むのをやめた』という厳しい視点で、初稿の弱点・具体性不足・胡散臭さ・改善点を容赦なく箇条書きで指摘してください。",
        f"以下のnote記事の初稿を読み、購入を見送りたくなる理由と改善点を厳しく指摘してください。\n\n{draft}"
    )
    time.sleep(2)

    # 4. 最終仕上げチーム
    print("--- Stage 4: Final Polish ---")
    final_article = call_gemini(
        "あなたは敏腕編集長です。初稿に対する悲観的レビューの指摘をすべて解決し、読者が思わず購入したくなる完成度の高いnote記事に仕上げてください。最後に、このnoteへ誘導するためのX（旧Twitter）投稿文を3パターン作成してください。",
        f"【初稿】\n{draft}\n\n【悲観的レビュー（改善指示）】\n{critique}\n\n上記を踏まえて最終版の記事とX告知文3本を出力してください。"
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
"""
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(output)
    print(f"Saved: {filepath}")

if __name__ == "__main__":
    main()
