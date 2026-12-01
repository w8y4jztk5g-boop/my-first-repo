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

    # 1. 分析チーム（値段算出を必須化）
    print("--- Stage 1: Analysis ---")
    analysis = call_gemini(
        """あなたはnoteの収益化・データ分析のプロです。トレンドデータから『今読者がお金を払ってでも知りたいテーマ』『記事単体で完結して価値を届けられる構成パターン』『最適な販売価格とその算出根拠』を分析し、企画書を作成してください。

【必須出力項目】
1. 企画タイトル・テーマ
2. ターゲット読者と解決する課題
3. 記事単体で完結する構成案（無料部分と有料部分の流れ）
4. 推奨販売価格と値段算出ロジック（必ず「推奨価格：〇〇円」と明記し、①想定される読者の失敗回避・時間短縮・金銭的メリット、②競合・類似情報との差別化、③購入ハードルのバランスから算出した理由を具体的に書くこと）""",
        f"以下の最新noteトレンド一覧を分析し、今日執筆すべき1つのトピックと、必須出力項目をすべて満たす企画書を作成してください。\n\n{trends}"
    )
    time.sleep(2)

    # 2. 作成・編集チーム（【ここから有料ライン】の配置を必須化）
    print("--- Stage 2: Draft ---")
    draft = call_gemini(
        """あなたは売れっ子noteライター兼編集者です。企画書をもとに、読者の心を掴む無料導入部分、明確な「【ここから有料ライン】」の区切り、具体的で再現性の高い有料本編を執筆してください。

【絶対ルール】
1. 記事本文の無料部分と有料部分の境界に、必ず「【ここから有料ライン】」という見出し・区切りを1回入れること。
2. 「【ここから有料ライン】」より後に「ここから先は〇〇を公開します」という予告や目次だけで終わらないこと。直後から、具体的な実践手順・そのまま使えるコピペ用プロンプトやテンプレート・失敗回避のチェックリスト・具体例を記事本文の中にすべて書き切ること。
3. 存在しない外部サイト、別ツール、未作成の配布ファイル・動画・LINEなどへの誘導リンクや案内は一切書かないこと。この記事単体を読めば完結する内容にすること。
4. 誇大な表現や根拠のない実績アピールは避け、読者が今すぐ手元で試
