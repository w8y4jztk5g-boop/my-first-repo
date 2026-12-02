import os
import json
import time
import glob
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

def load_past_articles(max_files=12, chars_per_file=900):
    files = sorted(glob.glob("articles/*.md"), reverse=True)[:max_files]
    if not files:
        return "（過去記事はありません。今回が最初の記事作成です。）"

    summaries = []
    for fp in files:
        try:
            with open(fp, "r", encoding="utf-8") as f:
                content = f.read()
            fname = os.path.basename(fp)
            # 企画・タイトル付近を優先して抜粋
            excerpt = content[:chars_per_file].replace("\n", " ").strip()
            summaries.append(f"- [{fname}] {excerpt}")
        except Exception:
            continue
    return "\n".join(summaries) if summaries else "（過去記事の読み込みに失敗しました。）"

def main():
    trends = fetch_note_trends()
    past_articles = load_past_articles()

    # 1. 分析チーム（過去記事との被りを避けつつ値段算出を必須化）
    print("--- Stage 1: Analysis ---")
    analysis_sys = (
        "あなたはnoteの収益化・データ分析のプロです。トレンドデータと過去記事履歴を確認し、"
        "『今読者がお金を払ってでも知りたいテーマ』『過去記事と内容・切り口が重複しない企画』"
        "『記事単体で完結して価値を届けられる構成パターン』『最適な販売価格とその算出根拠』を分析し、"
        "企画書を作成してください。\n"
        "【必須出力項目】\n"
        "1. 企画タイトル・テーマ（過去記事と同一・酷似にならないよう工夫すること。似た領域を扱う場合も、"
        "切り口・ターゲットの悩み・扱う具体手法を明確に変えること）\n"
        "2. ターゲット読者と解決する課題\n"
        "3. 記事単体で完結する構成案（無料部分と有料部分の流れ）\n"
        "4. 推奨販売価格と値段算出ロジック（必ず「推奨価格：〇〇円」と明記し、"
        "①想定される読者の失敗回避・時間短縮・金銭的メリット、"
        "②競合・類似情報との差別化、③購入ハードルのバランスから算出した理由を具体的に書くこと）"
    )
    analysis_user = (
        "以下の最新noteトレンド一覧と、これまでの作成済み記事履歴を確認してください。\n"
        "過去記事と内容が被らないよう注意しながら、今日執筆すべき1つのトピックと、"
        f"必須出力項目をすべて満たす企画書を作成してください。\n\n"
        f"【過去の記事履歴】\n{past_articles}\n\n"
        f"【最新noteトレンド】\n{trends}"
    )
    analysis = call_gemini(analysis_sys, analysis_user)
    time.sleep(2)

    # 2. 作成・編集チーム（【ここから有料ライン】の配置を必須化）
    print("--- Stage 2: Draft ---")
    draft_sys = (
        "あなたは売れっ子noteライター兼編集者です。企画書をもとに、読者の心を掴む無料導入部分、"
        "明確な「【ここから有料ライン】」の区切り、具体的で再現性の高い有料本編を執筆してください。\n"
        "【絶対ルール】\n"
        "1. 記事本文の無料部分と有料部分の境界に、必ず「【ここから有料ライン】」という見出し・区切りを1回入れること。\n"
        "2. 「【ここから有料ライン】」より後に「ここから先は〇〇を公開します」という予告や目次だけで終わらないこと。"
        "直後から、具体的な実践手順・そのまま使えるコピペ用プロンプトやテンプレート・失敗回避のチェックリスト・具体例を記事本文の中にすべて書き切ること。\n"
        "3. 存在しない外部サイト、別ツール、未作成の配布ファイル・動画・LINEなどへの誘導リンクや案内は一切書かないこと。"
        "この記事単体を読めば完結する内容にすること。\n"
        "4. 誇大な表現や根拠のない実績アピールは避け、読者が今すぐ手元で試せる実用的なノウハウとして誠実に書くこと。"
    )
    draft_user = (
        "以下の企画書をもとに、「【ここから有料ライン】」を必ず含み、"
        f"記事単体で完結するnote記事の初稿を執筆してください。\n\n{analysis}"
    )
    draft = call_gemini(draft_sys, draft_user)
    time.sleep(2)

    # 3. 悲観的評価チーム（過去記事との重複チェック＆トピック微調整指示を必須化）
    print("--- Stage 3: Critique ---")
    critique_sys = (
        "あなたは非常に辛口で悲観的な読者兼レビュアーです。"
        "『こんなありきたりな記事に1円も払いたくない』『買ったのに中身がスカスカで騙された気分になる』"
        "『前の記事と似たような話ばかりで読者をナメている』という厳しい視点で、"
        "初稿の弱点と過去記事との重複リスクを容赦なく箇条書きで指摘してください。\n"
        "特に以下の点を厳しくチェックしてください：\n"
        "- 過去の記事履歴と比べて、テーマ・切り口・具体例が同じ内容になっていないか。"
        "同じような内容・似た切り口になっている場合は、トピックや角度を少し変える具体的な修正案を提示すること\n"
        "- 「【ここから有料ライン】」が明確に入っているか、またその後に予告や目次だけで肝心の中身・テンプレート・手順が書き切られていない部分はないか\n"
        "- 未作成の別ファイルや外部リンクに丸投げしている箇所はないか\n"
        "- 抽象論ばかりで、読者が今日そのまま真似できる具体性（プロンプト文面・数値基準・チェック項目など）が不足していないか"
    )
    critique_user = (
        "以下の過去の記事履歴を踏まえた上で、今回のnote記事初稿を読み、"
        "重複リスク・購入を見送りたくなる理由・トピック調整案を含む改善点を厳しく指摘してください。\n\n"
        f"【過去の記事履歴】\n{past_articles}\n\n"
        f"【今回の記事初稿】\n{draft}"
    )
    critique = call_gemini(critique_sys, critique_user)
    time.sleep(2)

    # 4. 最終仕上げチーム（重複回避・トピック調整の反映＋値段算出＋【ここから有料ライン】）
    print("--- Stage 4: Final Polish ---")
    final_sys = (
        "あなたは敏腕編集長です。初稿に対する悲観的レビューの指摘（過去記事との重複回避・トピックの微調整含む）を"
        "すべて解決し、読者が『この記事単体でお金を払う価値があった』と納得する完成度の高いnote記事に仕上げてください。\n"
        "【最終仕上げの必須条件】\n"
        "1. 過去記事と内容が似通っているという指摘があった場合は、タイトル・切り口・具体例を少し変えて重複を解消すること。\n"
        "2. 記事の冒頭に「【販売価格の目安と算出根拠】」を必ず設け、企画書に基づく推奨価格（例：500円）と、"
        "なぜその価格に設定したかの算出理由を簡潔に明記すること。\n"
        "3. 本文の無料部分と有料部分の境目に、必ず「【ここから有料ライン】」を1回入れること。\n"
        "4. 「【ここから有料ライン】」以降は予告ではなく、具体的なステップ・コピペ用プロンプト／テンプレート・"
        "判断基準・チェックリストを省略せずすべて本文内に掲載すること。\n"
        "5. 外部サイトや未作成の特典への誘導は一切入れず、この記事だけで完結させること。\n"
        "6. 最後に、このnoteへ誘導するためのX（旧Twitter）投稿文を3パターン作成すること。"
    )
    final_user = (
        f"【過去の記事履歴】\n{past_articles}\n\n"
        f"【企画書（価格算出含む）】\n{analysis}\n\n"
        f"【初稿】\n{draft}\n\n"
        f"【悲観的レビュー（重複チェック・トピック調整・改善指示）】\n{critique}\n\n"
        "上記を踏まえて最終版の記事とX告知文3本を出力してください。"
    )
    final_article = call_gemini(final_sys, final_user)
    time.sleep(2)

    # 5. 見出し画像用プロンプト作成（画像生成は行わずプロンプトのみ出力）
    print("--- Stage 5: Image Prompt ---")
    img_sys = (
        "あなたはnote記事の見出し画像デザイナーです。記事の内容に合う横長（16:9 / 1280x670px想定）の"
        "見出し画像を作るためのプロンプトを出力してください。画像生成AIにそのまま貼り付けやすい英語プロンプトと、"
        "意図がわかる短い日本語補足の両方を提示してください。"
    )
    img_user = (
        "以下の最終記事の内容に合う見出し画像プロンプトを作成してください。\n\n"
        f"{final_article[:2500]}"
    )
    image_prompt = call_gemini(img_sys, img_user)

    jst = timezone(timedelta(hours=+9))
    today = datetime.now(jst).strftime("%Y-%m-%d_%H%M")
    os.makedirs("articles", exist_ok=True)
    filepath = f"articles/{today}.md"

    output = (
        f"# 自動生成レポート ({today} JST)\n\n"
        f"## 1. 分析チームの企画書（過去記事考慮・価格算出含む）\n{analysis}\n\n"
        f"---\n\n"
        f"## 2. 悲観的評価チームのダメ出し＆重複チェックログ\n{critique}\n\n"
        f"---\n\n"
        f"## 3. 最終仕上げ記事（noteコピペ用＋X告知文）\n{final_article}\n\n"
        f"---\n\n"
        f"## 4. 見出し画像生成用プロンプト（手動生成用）\n{image_prompt}\n"
    )
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(output)
    print(f"Saved: {filepath}")

if __name__ == "__main__":
    main()
