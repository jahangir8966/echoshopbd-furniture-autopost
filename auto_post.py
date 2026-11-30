import html
import json
import os
import random
import re
import requests

# ওয়েবসাইটের শুধুমাত্র WooCommerce প্রোডাক্ট API (ব্লগ পোস্ট আসবে না)
BASE_API_URL = "https://echoshopbd.com/wp-json/wc/store/v1/products"

# সব গোপন তথ্য শুধুমাত্র GitHub Secrets (Environment Variables) থেকে নেওয়া হবে
FB_PAGE_ID = os.environ.get("FB_PAGE_ID", "").strip()
FB_ACCESS_TOKEN = os.environ.get("FB_ACCESS_TOKEN", "").strip()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()

# ব্যবহৃত Gemini মডেল
GEMINI_MODEL = "gemini-3.1-flash-lite"

HISTORY_FILE = "posted_ids.json"
WEBSITE_URL = "https://echoshopbd.com/"
WHATSAPP_NUMBER = "01911-447061"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
}


def clean_text(raw_html):
    """HTML ট্যাগ ও অপ্রয়োজনীয় চিহ্ন পরিষ্কার করে পরিচ্ছন্ন টেক্সট তৈরি করে"""
    if not raw_html:
        return ""
    unescaped = html.unescape(raw_html)
    no_tags = re.sub(r"<[^>]+>", "\n", unescaped)
    lines = [re.sub(r"\s+", " ", line).strip() for line in no_tags.splitlines()]
    clean_lines = [line for line in lines if line]
    return "\n".join(clean_lines)


def strip_price_mentions(text):
    """প্রোডাক্টের বিবরণের ভেতর কোথাও দাম লেখা থাকলে তা মুছে দেয়"""
    if not text:
        return ""
    cleaned = re.sub(
        r"(৳\s*[\d০-৯,]+|[\d০-৯,]+\s*(?:হাজার\s*)?(?:টাকা|তাকা|tk\.?|bdt)|(?:tk\.?|bdt|price|মূল্য|দাম)\s*[:ঃ-]?\s*[\d০-৯,]+)",
        "",
        text,
        flags=re.IGNORECASE,
    )
    return re.sub(r"[ \t]{2,}", " ", cleaned).strip()


def contains_price(text):
    """পোস্টের ভেতর ভুলক্রমে কোনো টাকার অঙ্ক ঢুকে পড়েছে কি না যাচাই করে"""
    pattern = r"(৳\s*[\d০-৯]|[\d০-৯,]+\s*(?:হাজার\s*)?(?:টাকা|tk\.?|bdt)|\b(?:tk\.?|bdt)\s*[\d০-৯])"
    return bool(re.search(pattern, text, flags=re.IGNORECASE))


def load_history():
    """আগের পোস্টের আইডি, ব্যবহৃত স্টাইল ও শুরুর লাইন লোড করে"""
    default_data = {"posted_ids": [], "last_styles": [], "recent_openers": []}
    if not os.path.exists(HISTORY_FILE):
        return default_data

    with open(HISTORY_FILE, "r", encoding="utf-8") as f:
        try:
            data = json.load(f)
            if isinstance(data, list):
                return {"posted_ids": data, "last_styles": [], "recent_openers": []}
            if isinstance(data, dict):
                return {
                    "posted_ids": data.get("posted_ids", []),
                    "last_styles": data.get("last_styles", []),
                    "recent_openers": data.get("recent_openers", []),
                }
        except json.JSONDecodeError:
            pass
    return default_data


def save_history(history):
    """পোস্টের ইতিহাস সেভ করে রাখে"""
    data_to_save = {
        "posted_ids": history.get("posted_ids", []),
        "last_styles": history.get("last_styles", [])[-10:],
        "recent_openers": history.get("recent_openers", [])[-8:],
    }
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(data_to_save, f, ensure_ascii=False, indent=2)


def pick_unique_style(last_styles, total_styles=10):
    """শেষ ৫টি পোস্টে ব্যবহৃত স্টাইল বাদ দিয়ে নতুন একটি স্টাইল নির্বাচন করে"""
    recent = set(last_styles[-5:])
    candidates = [i for i in range(total_styles) if i not in recent]
    if not candidates:
        candidates = list(range(total_styles))
    return random.choice(candidates)


def fetch_all_instock_products():
    """ওয়েবসাইটের সব পেজ থেকে শুধুমাত্র ইনস্টক ও ছবিযুক্ত প্রোডাক্টগুলো সংগ্রহ করে"""
    instock_products = []
    page = 1

    while True:
        params = {
            "per_page": 50,
            "page": page,
            "stock_status": "instock",
        }
        response = requests.get(BASE_API_URL, params=params, headers=HEADERS, timeout=30)
        if response.status_code == 400:
            break
        response.raise_for_status()
        items = response.json()

        if not items:
            break

        for p in items:
            if p.get("is_in_stock") is True and p.get("images"):
                image_src = p["images"][0].get("src", "").strip()
                if image_src:
                    instock_products.append(p)

        if len(items) < 50:
            break
        page += 1

    return instock_products


def generate_caption_with_gemini(product, style_index, recent_openers):
    """Gemini API ব্যবহার করে প্রতিবার আলাদা কাঠামো ও স্বাতন্ত্র্য ভঙ্গিতে পোস্ট তৈরি করে"""
    if not GEMINI_API_KEY:
        return None

    name = strip_price_mentions(clean_text(product.get("name", "")))
    short_desc = strip_price_mentions(clean_text(product.get("short_description", "")))
    full_desc = strip_price_mentions(clean_text(product.get("description", "")))[:1200]
    categories = ", ".join(clean_text(c.get("name", "")) for c in product.get("categories", []))

    styles = [
        "ফরম্যাট ১ (ক্লাসিক বুলেট স্টাইল): সরাসরি প্রোডাক্টের নাম ও দক্ষ মিস্ত্রির নিখুঁত ফিনিশিংয়ের কথা বলে শুরু করুন। তারপর ৪টি সংক্ষিপ্ত বুলেট পয়েন্টে (•) মূল বিশেষত্ব দিন এবং নিচে '(স্টক সীমিত)' রাখুন।",
        "ফরম্যাট ২ (ছোট গল্পের আমেজ): কোনো বুলেট পয়েন্ট না দিয়ে ২-৩টি ছোট, ঝরঝরে প্যারাগ্রাফে লিখুন। বাসার ভেতর এই ফার্নিচারটি রাখলে ঘরের পরিবেশ ও আভিজাত্য কেমন বদলে যাবে তা জীবন্তভাবে ফুটিয়ে তুলুন।",
        "ফরম্যাট ৩ (সরাসরি কারখানা বনাম শোরুম): শোরুমের বাড়তি খরচের বদলে সরাসরি নিজস্ব কারখানা থেকে ফার্নিচার নেওয়ার বাস্তব সুবিধা নিয়ে শুরু করুন। এরপর ৩টি সংক্ষিপ্ত বুলেট পয়েন্টে (•) প্রোডাক্টের গুণাগুণ দিন।",
        "ফরম্যাট ৪ (আসসালামু আলাইকুম দিয়ে আন্তরিক শুরু): মার্জিতভাবে 'আসসালামু আলাইকুম' দিয়ে শুরু করে বন্ধুসুলভ ও বিশ্বস্ত ভঙ্গিতে প্রোডাক্টটির সাইজ, ডিজাইন ও মজবুত কাঠের কথা বলুন। ছোট প্যারাগ্রাফে সাজান।",
        "ফরম্যাট ৫ (কাঠ ও কারিগরি কেন্দ্রিক): মেহগনি, আকাশী এবং সেগুন কাঠের স্থায়িত্ব, সিজনিং এবং ন্যাচারাল বার্নিশের খুঁটিনাটি গুরুত্ব দিয়ে লিখুন, যাতে কাঠপ্রেমী কাস্টমারদের ভরসা তৈরি হয়।",
        "ফরম্যাট ৬ (একদম সংক্ষিপ্ত ও প্রিমিয়াম): অযথা কথা না বাড়িয়ে মাত্র ৫-৬ লাইনে অভিজাত ও রুচিশীল ভঙ্গিতে প্রোডাক্টটির মূল আকর্ষণ তুলে ধরুন।",
        "ফরম্যাট ৭ (কেনার আগে যাচাই চেকলিস্ট): একটি ভালো কাঠের ফার্নিচার কেনার আগে মানুষ যে ৩-৪টি বিষয় দেখে (মজবুত কাঠ, মসৃণ ফিনিশিং, সঠিক দাম ও দীর্ঘস্থায়িত্ব), তা বুলেট পয়েন্টে (•) সাজিয়ে এই প্রোডাক্টটিকে তুলে ধরুন।",
        "ফরম্যাট ৮ (নতুন বাসা বা সংসার সাজানো): নতুন ফ্ল্যাট সাজানো কিংবা পুরোনো ঘরকে নতুন রূপ দেওয়ার সুন্দর অনুভূতি দিয়ে শুরু করুন এবং এই ফার্নিচারটি কীভাবে ঘরটিকে পরিপূর্ণ করবে তা লিখুন।",
        "ফরম্যাট ৯ (ব্যবহারিক আরাম ও স্থায়িত্ব): প্রতিদিন ব্যবহারের সুবিধা, মজবুত জয়েন্ট ও দীর্ঘ বছর নিশ্চিন্তে ব্যবহারের দিকটি সহজ ঘরোয়া বাংলায় তুলে ধরুন।",
        "ফরম্যাট ১০ (কাস্টমারদের পছন্দের কালেকশন): আমাদের কারখানার জনপ্রিয় ও চাহিদাসম্পন্ন ডিজাইন হিসেবে প্রোডাক্টটিকে উপস্থাপন করুন, ৩টি পয়েন্টে (•) বিশেষত্ব এবং শেষে স্টকের কথা উল্লেখ করুন।",
    ]
    chosen_style = styles[style_index % len(styles)]

    avoid_block = ""
    if recent_openers:
        openers_text = "\n".join(f"- {line}" for line in recent_openers[-5:])
        avoid_block = f"""
সাম্প্রতিক পোস্টগুলোর শুরুর লাইন (এগুলোর সাথে কোনো মিল রাখবেন না, একদম নতুন বাক্য ও ভঙ্গিতে শুরু করুন):
{openers_text}
"""

    prompt = f"""
আপনি বাংলাদেশের প্রিমিয়াম কাঠের ফার্নিচার ব্র্যান্ড 'Echoshopbd - ইকোশপবিডি'-র একজন দক্ষ কনটেন্ট রাইটার। নিচের প্রোডাক্টের তথ্য ব্যবহার করে ফেসবুকের জন্য একটি সম্পূর্ণ স্বাতন্ত্র্যময়, প্রাণবন্ত এবং বিক্রয়যোগ্য বাংলা পোস্ট লিখে দিন।

প্রোডাক্টের তথ্য:
- নাম: {name}
- ক্যাটাগরি: {categories}
- সংক্ষিপ্ত বিবরণ: {short_desc}
- বিস্তারিত তথ্য: {full_desc}

এই পোস্টের জন্য নির্ধারিত স্টাইল ও কাঠামো:
{chosen_style}
{avoid_block}
কঠোর নিয়মসমূহ:
1. পোস্টের কোথাও কোনো প্রাইস, টাকার অঙ্ক বা দাম উল্লেখ করবেন না। দাম একেবারেই বাদ দেবেন।
2. প্রোডাক্টের নাম ইংরেজিতে থাকলে সেটি সহজ ও সুন্দর বাংলায় লিখবেন। বিবরণে সাইজ বা কাঠের তথ্য থাকলে তা স্বাভাবিকভাবে উল্লেখ করবেন।
3. কখনোই "আরে ভাই-বোন", "হ্যালো বন্ধুরা", "কেমন আছেন সবাই" ধরনের হালকা শুরু করবেন না। "এটা কি শুধুই..., নাকি...?" ধরনের বাক্য বা লম্বা ড্যাশ (—) ব্যবহার করবেন না।
4. কোনো মার্কডাউন চিহ্ন (`**`, `##`, `__`, `*`) ব্যবহার করবেন না। বুলেট পয়েন্ট দিলে শুধুমাত্র `•` ব্যবহার করবেন। ইমোজি খুব পরিমিত (১ থেকে ৩টি) দেবেন।
5. পোস্টের ভেতর স্বাভাবিকভাবে এই কথাগুলো অবশ্যই যুক্ত করবেন:
   - "নিজস্ব কারখানায় তৈরী" এবং "এজন্য দামে এবং মানে সেরা"
   - আমরা মূলত মেহগনি, আকাশী এবং সেগুন কাঠ দিয়ে ফার্নিচার বানাই
6. পোস্টের শেষের দিকে যোগাযোগের অংশে অবশ্যই এই কথাটি পরিষ্কারভাবে রাখবেন:
   বিস্তারিত এবং দাম জানতে এই নাম্বার: {WHATSAPP_NUMBER} (হোয়াটসএপ) অথবা ভিজিট করুনঃ {WEBSITE_URL}
7. একদম শেষে ৪-৫টি প্রাসঙ্গিক হ্যাশট্যাগ দেবেন, যার প্রথমটি `#Echoshopbd` হবে এবং বাকিগুলো ওই নির্দিষ্ট ফার্নিচার সংশ্লিষ্ট বাংলা হ্যাশট্যাগ হবে।
8. পুরো পোস্টটি শুরু থেকে হ্যাশট্যাগ পর্যন্ত সম্পূর্ণ লিখবেন, কোনোভাবেই মাঝপথে থেমে যাবেন না।
"""

    # পাবলিক রিপোর নিরাপত্তার জন্য API Key লিংকের বদলে হেডারে পাঠানো হচ্ছে
    api_url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    gemini_headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": GEMINI_API_KEY,
    }
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 1.0,
            "maxOutputTokens": 2048,
            "thinkingConfig": {
                "thinkingLevel": "MINIMAL"
            },
        },
    }

    try:
        res = requests.post(api_url, headers=gemini_headers, json=payload, timeout=40)
        if not res.ok:
            print(f"Gemini API HTTP {res.status_code}: ব্যাকআপ টেমপ্লেট ব্যবহার করা হচ্ছে।")
            return None

        data = res.json()
        candidate = data["candidates"][0]
        finish_reason = candidate.get("finishReason", "")
        text = candidate["content"]["parts"][0]["text"].strip()

        if finish_reason != "STOP" or len(text) < 160:
            print(f"Gemini output incomplete (finishReason={finish_reason}, len={len(text)}), using fallback.")
            return None

        if contains_price(text):
            print("Gemini output accidentally included a price, using fallback.")
            return None

        text = text.replace("**", "").replace("##", "").replace("__", "").replace("—", ", ")
        return ensure_required_info(text)
    except Exception:
        print("Gemini API request failed, using fallback template.")
        return None


def ensure_required_info(caption):
    """কোনো বাধ্যতামূলক তথ্য বাদ পড়লে পরিচ্ছন্নভাবে যুক্ত করে"""
    lines_to_add = []
    if "নিজস্ব কারখানায়" not in caption and "নিজস্ব কারখানায়" not in caption:
        lines_to_add.append("আমাদের প্রতিটি ফার্নিচার নিজস্ব কারখানায় তৈরী, এজন্য দামে এবং মানে সেরা।")
    if "মেহগনি" not in caption or "সেগুন" not in caption:
        lines_to_add.append("আমরা মূলত মেহগনি, আকাশী এবং সেগুন কাঠ দিয়ে ফার্নিচার বানাই।")
    if WHATSAPP_NUMBER not in caption and WHATSAPP_NUMBER.replace("-", "") not in caption:
        lines_to_add.append(
            f"বিস্তারিত এবং দাম জানতে এই নাম্বার: {WHATSAPP_NUMBER} (হোয়াটসএপ) অথবা ভিজিট করুনঃ {WEBSITE_URL}"
        )
    elif "echoshopbd.com" not in caption:
        lines_to_add.append(f"বিস্তারিত এবং দাম জানতে ভিজিট করুনঃ {WEBSITE_URL}")

    if lines_to_add:
        caption = caption.strip() + "\n\n" + "\n".join(lines_to_add)
    return caption


def generate_fallback_caption(product, style_index):
    """Gemini API ব্যর্থ হলে ১০টি আলাদা ও স্বাতন্ত্র্যময় বাংলা ফরম্যাট ব্যবহার করবে (দাম ছাড়া)"""
    name = strip_price_mentions(clean_text(product.get("name", "সলিড কাঠের ফার্নিচার")))
    cta_block = (
        f"বিস্তারিত এবং দাম জানতে এই নাম্বার: {WHATSAPP_NUMBER} (হোয়াটসএপ)\n"
        f"অথবা ভিজিট করুনঃ {WEBSITE_URL}"
    )

    templates = [
        f"""{name} ❤️। সম্পূর্ণ নিজস্ব কারখানায় দক্ষ মিস্ত্রি দিয়ে নিখুঁত ফিনিশিংয়ে বানানো।

ফার্নিচারের বিশেষত্ব:
• উন্নতমানের সলিড কাঠ দিয়ে তৈরী।
• ঝকঝকে ও মসৃণ ন্যাচারাল বার্নিশ ফিনিশিং।
• আমরা মূলত মেহগনি, আকাশী এবং সেগুন কাঠ দিয়ে ফার্নিচার বানাই।
• নিজস্ব কারখানায় তৈরী, এজন্য দামে এবং মানে সেরা।

(স্টক সীমিত)

{cta_block}
#Echoshopbd #ফার্নিচার #কাঠেরফার্নিচার #হোমডেকোর""",

        f"""একটি রুচিশীল ফার্নিচার পুরো ঘরের চেহারাটাই বদলে দেয়। তেমনই চমৎকার ডিজাইনের একটি কালেকশন আমাদের এই {name}।

দীর্ঘ বছর নিশ্চিন্তে ব্যবহারের জন্য আমরা মূলত মেহগনি, আকাশী এবং সেগুন কাঠ দিয়ে ফার্নিচার বানাই। প্রতিটি কাজ আমাদের নিজস্ব কারখানায় তৈরী, এজন্য দামে এবং মানে সেরা।

{cta_block}
#Echoshopbd #হোমডেকোর #কাঠেরফার্নিচার #ফার্নিচার""",

        f"""শোরুমের বাড়তি দাম ছাড়াই সরাসরি কারখানা থেকে পছন্দের ফার্নিচার নিতে চাইলে দেখে নিন আমাদের {name} ✨।

যে কারণে এটি আপনার সেরা পছন্দ:
• সরাসরি নিজস্ব কারখানায় তৈরী, এজন্য দামে এবং মানে সেরা।
• আমরা মূলত মেহগনি, আকাশী এবং সেগুন কাঠ দিয়ে ফার্নিচার বানাই।
• অভিজ্ঞ কারিগরের হাতে করা মসৃণ ও টেকসই ফিনিশিং।

{cta_block}
#Echoshopbd #ফার্নিচার #নিজস্বকারখানা #কাঠেরফার্নিচার""",

        f"""আসসালামু আলাইকুম। খাঁটি কাঠের মজবুত ও দৃষ্টিনন্দন ফার্নিচার খুঁজছেন? দেখে নিতে পারেন আমাদের এই {name}।

আমরা মূলত মেহগনি, আকাশী এবং সেগুন কাঠ দিয়ে ফার্নিচার বানাই। প্রতিটি ফার্নিচার নিজস্ব কারখানায় তৈরী, এজন্য দামে এবং মানে সেরা। সারাদেশে যত্নসহকারে হোম ডেলিভারির ব্যবস্থা রয়েছে।

{cta_block}
#Echoshopbd #কাঠেরফার্নিচার #ফার্নিচার #বাংলাদেশফার্নিচার""",

        f"""ফার্নিচারের আসল সৌন্দর্য লুকিয়ে থাকে এর কাঠের মান আর বার্নিশের নিখুঁত ফিনিশিংয়ে। আমাদের {name} ঠিক সেই মান বজায় রেখেই বানানো হয়েছে।

আমরা মূলত মেহগনি, আকাশী এবং সেগুন কাঠ দিয়ে ফার্নিচার বানাই। প্রতিটি পণ্য নিজস্ব কারখানায় তৈরী, এজন্য দামে এবং মানে সেরা।

(স্টক সীমিত)

{cta_block}
#Echoshopbd #সেগুনকাঠ #মেহগনিকাঠ #কাঠেরফার্নিচার""",

        f"""আভিজাত্য আর টেকসই মানের দারুণ সমন্বয়, {name} ✨।
নিজস্ব কারখানায় তৈরী, এজন্য দামে এবং মানে সেরা। আমরা মূলত মেহগনি, আকাশী এবং সেগুন কাঠ দিয়ে ফার্নিচার বানাই।

{cta_block}
#Echoshopbd #ফার্নিচার #হোমডেকোর #কাঠেরফার্নিচার""",

        f"""ভালো ফার্নিচার কেনার আগে তিনটি বিষয় অবশ্যই যাচাই করা উচিত:
• সলিড ও টেকসই কাঠ কি না।
• ফিনিশিং ও জয়েন্ট কতটা মজবুত।
• সরাসরি কারখানা থেকে সঠিক দামে পাওয়া যাচ্ছে কি না।

আমাদের {name} এই সবকটি মানদণ্ডেই সেরা। আমরা মূলত মেহগনি, আকাশী এবং সেগুন কাঠ দিয়ে ফার্নিচার বানাই। নিজস্ব কারখানায় তৈরী, এজন্য দামে এবং মানে সেরা।

{cta_block}
#Echoshopbd #ফার্নিচার #কাঠেরফার্নিচার #হোমডেকোর""",

        f"""নতুন বাসা সাজাচ্ছেন কিংবা পুরোনো ঘরটাকে একটু নতুন রূপ দিতে চাচ্ছেন? ঘরের সৌন্দর্য বাড়াতে দারুণ মানাবে আমাদের এই {name} ❤️।

মেহগনি, আকাশী এবং সেগুন কাঠ দিয়ে দক্ষ কারিগর দ্বারা আমাদের নিজস্ব কারখানায় তৈরী, এজন্য দামে এবং মানে সেরা।

{cta_block}
#Echoshopbd #হোমডেকোর #নতুনঘর #কাঠেরফার্নিচার""",

        f"""প্রতিদিনের ব্যবহারে আরাম আর বছরের পর বছর টিকে থাকার ভরসা, দুটোই পাবেন আমাদের {name}-এ।

মজবুত কাঠামো আর ঝকঝকে ন্যাচারাল ফিনিশিংয়ের জন্য আমরা মূলত মেহগনি, আকাশী এবং সেগুন কাঠ দিয়ে ফার্নিচার বানাই। প্রতিটি ফার্নিচার নিজস্ব কারখানায় তৈরী, এজন্য দামে এবং মানে সেরা।

{cta_block}
#Echoshopbd #কাঠেরফার্নিচার #ফার্নিচার #হোমডেকোর""",

        f"""আমাদের কারখানার অন্যতম পছন্দের কালেকশন {name} এখন স্টকে রয়েছে ✨।

এক নজরে দেখে নিন:
• আমরা মূলত মেহগনি, আকাশী এবং সেগুন কাঠ দিয়ে ফার্নিচার বানাই।
• সম্পূর্ণ নিজস্ব কারখানায় তৈরী, এজন্য দামে এবং মানে সেরা।
• সারাদেশে নিরাপদ ও নির্ভরযোগ্য ডেলিভারি সুবিধা।

(স্টক সীমিত)

{cta_block}
#Echoshopbd #ফার্নিচার #কাঠেরফার্নিচার #হোমডেকোর""",
    ]

    return templates[style_index % len(templates)]


def post_photo_to_facebook(image_url, caption):
    """প্রোডাক্টের ছবি ডাউনলোড করে সরাসরি ফেসবুক পেজে আপলোড ও পোস্ট করে"""
    fb_url = f"https://graph.facebook.com/v21.0/{FB_PAGE_ID}/photos"

    try:
        img_resp = requests.get(image_url, headers=HEADERS, timeout=30)
        img_resp.raise_for_status()
        content_type = img_resp.headers.get("Content-Type", "image/jpeg")

        files = {
            "source": ("furniture.jpg", img_resp.content, content_type)
        }
        data = {
            "caption": caption,
            "access_token": FB_ACCESS_TOKEN,
        }
        response = requests.post(fb_url, data=data, files=files, timeout=45)
        if response.ok:
            return response.json()
        print(f"Direct upload returned HTTP {response.status_code}, trying URL method...")
    except Exception:
        print("Direct image upload failed, trying URL method...")

    payload = {
        "url": image_url,
        "caption": caption,
        "access_token": FB_ACCESS_TOKEN,
    }
    response = requests.post(fb_url, data=payload, timeout=45)
    if not response.ok:
        raise RuntimeError(f"Facebook post failed with HTTP {response.status_code}")
    return response.json()


def main():
    print("ইনস্টক প্রোডাক্ট খোঁজা হচ্ছে...")
    products = fetch_all_instock_products()

    if not products:
        print("কোনো ইনস্টক প্রোডাক্ট পাওয়া যায়নি।")
        return

    print(f"মোট ইনস্টক প্রোডাক্ট পাওয়া গেছে: {len(products)} টি")

    history = load_history()
    posted_ids = history["posted_ids"]
    last_styles = history["last_styles"]
    recent_openers = history["recent_openers"]

    available_products = [p for p in products if p["id"] not in posted_ids]

    if not available_products:
        print("সব ইনস্টক প্রোডাক্ট পোস্ট হয়ে গেছে। নতুন চক্র শুরু হচ্ছে।")
        posted_ids = []
        available_products = products

    product = random.choice(available_products)
    image_url = product["images"][0]["src"]

    style_index = pick_unique_style(last_styles, total_styles=10)

    caption = generate_caption_with_gemini(product, style_index, recent_openers)
    if not caption:
        caption = generate_fallback_caption(product, style_index)

    print("\n--- নির্বাচিত প্রোডাক্ট ---")
    print("নাম:", clean_text(product.get("name", "")))
    print("স্টাইল নম্বর:", style_index + 1)

    if FB_PAGE_ID and FB_ACCESS_TOKEN:
        result = post_photo_to_facebook(image_url, caption)
        print("ফেসবুক পোস্ট সফল হয়েছে! Post ID:", result.get("post_id") or result.get("id"))

        first_line = next((line.strip() for line in caption.splitlines() if line.strip()), "")
        posted_ids.append(product["id"])
        last_styles.append(style_index)
        if first_line:
            recent_openers.append(first_line[:120])

        history["posted_ids"] = posted_ids
        history["last_styles"] = last_styles
        history["recent_openers"] = recent_openers
        save_history(history)
    else:
        print("সতর্কতা: FB_PAGE_ID বা FB_ACCESS_TOKEN সেট করা নেই, তাই পোস্ট করা হয়নি।")


if __name__ == "__main__":
    main()
