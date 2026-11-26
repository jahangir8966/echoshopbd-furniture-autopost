import html
import json
import os
import random
import re
from datetime import datetime, timezone
import requests

# ওয়েবসাইটের শুধুমাত্র WooCommerce প্রোডাক্ট API (ব্লগ পোস্ট আসবে না)
BASE_API_URL = "https://echoshopbd.com/wp-json/wc/store/v1/products"

# গিটহাব সিক্রেটস থেকে প্রয়োজনীয় কী নেওয়া হবে
FB_PAGE_ID = os.environ.get("FB_PAGE_ID")
FB_ACCESS_TOKEN = os.environ.get("FB_ACCESS_TOKEN")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")

# ব্যবহৃত Gemini মডেল (ভবিষ্যতে চাইলে এখান থেকেই সহজে পরিবর্তন করা যাবে)
GEMINI_MODEL = "gemini-3.1-flash-lite"

HISTORY_FILE = "posted_ids.json"
WEBSITE_URL = "https://echoshopbd.com"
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


def format_price(product):
    """প্রোডাক্টের দাম সুন্দরভাবে টাকায় রূপান্তর করে"""
    prices = product.get("prices", {})
    raw_price = str(prices.get("price", "")).strip()
    minor_unit = int(prices.get("currency_minor_unit", 2))

    if raw_price.isdigit() and int(raw_price) > 0:
        amount = int(raw_price) // (10**minor_unit)
        return f"{amount:,} টাকা"
    return ""


def load_posted_ids():
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            try:
                return json.load(f)
            except json.JSONDecodeError:
                return []
    return []


def save_posted_ids(ids):
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(ids, f, ensure_ascii=False, indent=2)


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


def generate_caption_with_gemini(product, style_index):
    """Gemini 3.1 API ব্যবহার করে রেফারেন্স স্টাইলে আলাদা আলাদা বিক্রয়যোগ্য বাংলা পোস্ট তৈরি করে"""
    if not GEMINI_API_KEY:
        return None

    name = clean_text(product.get("name", ""))
    price_text = format_price(product)
    short_desc = clean_text(product.get("short_description", ""))
    full_desc = clean_text(product.get("description", ""))[:1200]
    categories = ", ".join(clean_text(c.get("name", "")) for c in product.get("categories", []))

    styles = [
        "প্রোডাক্টের নাম ও দক্ষ মিস্ত্রির নিখুঁত কাজের প্রশংসা দিয়ে সরাসরি শুরু করুন। তারপর 'বিশেষত্ব:' শিরোনামে ৪-৫টি ছোট বুলেট পয়েন্ট দিন।",
        "শোরুমের বাড়তি দাম এড়িয়ে সরাসরি নিজস্ব কারখানা থেকে ফার্নিচার নেওয়ার সুবিধা দিয়ে শুরু করুন। তারপর 'কেন এই ফার্নিচারটি সেরা:' শিরোনামে বুলেট পয়েন্ট দিন।",
        "ঘরের সৌন্দর্য ও আভিজাত্য বাড়ানোর কথা বলে রুচিশীলভাবে শুরু করুন। তারপর 'যা যা পাচ্ছেন:' শিরোনামে বুলেট পয়েন্ট দিন।",
        "বছরের পর বছর নিশ্চিন্তে ব্যবহারের জন্য খাঁটি ও মজবুত কাঠের গুরুত্ব তুলে ধরে শুরু করুন। তারপর 'মূল বৈশিষ্ট্যসমূহ:' শিরোনামে বুলেট পয়েন্ট দিন।",
        "নতুন বাসা বা ঘর সাজানোর সুন্দর অনুভূতি দিয়ে শুরু করুন। তারপর 'প্রোডাক্টের গুণাগুণ:' শিরোনামে বুলেট পয়েন্ট দিন।",
        "কাস্টমারদের পছন্দের ও টেকসই ডিজাইন হিসেবে শুরু করুন। তারপর 'যে কারণে এটি সবার প্রথম পছন্দ:' শিরোনামে বুলেট পয়েন্ট দিন।",
        "নিখুঁত বার্নিশ ফিনিশিং ও রাজকীয় ডিজাইনের কথা বলে সরাসরি শুরু করুন। তারপর 'এক নজরে বিস্তারিত:' শিরোনামে বুলেট পয়েন্ট দিন।",
    ]
    chosen_style = styles[style_index % len(styles)]
    price_line_hint = f"- দাম: {price_text}" if price_text else "- দাম: উল্লেখ নেই (মনগড়া দাম লিখবেন না)"

    prompt = f"""
আপনি বাংলাদেশের একটি প্রিমিয়াম কাঠের ফার্নিচার ব্র্যান্ড 'Echoshopbd - ইকোশপবিডি'-র অভিজ্ঞ কনটেন্ট রাইটার। নিচের প্রোডাক্টের তথ্য ব্যবহার করে ফেসবুকের জন্য একটি দারুণ, পরিচ্ছন্ন এবং বিক্রয়যোগ্য বাংলা পোস্ট লিখে দিন।

রেফারেন্স স্টাইল (মান ও সাজানোটা হুবহু এই মানের হবে, তবে লেখা প্রতিবার নতুন হবে):
সেগুন কাঠের বক্স খাট ❤️। সম্পূর্ণ নিজস্ব কারখানায় দক্ষ মিস্ত্রি দিয়ে নিখুঁত ফিনিশিংয়ে বানানো।

খাটের বিশেষত্ব:
• উন্নতমানের সলিড কাঠ দিয়ে তৈরী।
• ঝকঝকে ও মসৃণ ন্যাচারাল বার্নিশ ফিনিশিং।
• নিজস্ব কারখানায় তৈরী, এজন্য দামে এবং মানে সেরা।
• আমরা মূলত মেহগনি, আকাশী এবং সেগুন কাঠ দিয়ে ফার্নিচার বানাই।
• সারাদেশে যত্নসহকারে হোম ডেলিভারি সুবিধা।

(স্টক সীমিত)

সরাসরি অর্ডার করতে বা বিস্তারিত জানতে যোগাযোগ করুন:
হোয়াটসএপ নাম্বার: 01911-447061
বিস্তারিত জানতে ভিজিট করুন: https://echoshopbd.com
#Echoshopbd #ফার্নিচার #কাঠেরফার্নিচার #হোমডেকোর

এই পোস্টের প্রোডাক্টের তথ্য:
- নাম: {name}
- ক্যাটাগরি: {categories}
{price_line_hint}
- সংক্ষিপ্ত বিবরণ: {short_desc}
- বিস্তারিত তথ্য: {full_desc}

এই পোস্টের জন্য আলাদা ভঙ্গি:
{chosen_style}

কঠোর নিয়মসমূহ:
1. কখনোই "আরে ভাই-বোন", "হ্যালো বন্ধুরা", "কেমন আছেন সবাই" ধরনের হালকা বা অপ্রাসঙ্গিক সম্বোধন দিয়ে শুরু করবেন না। সরাসরি প্রোডাক্টের আকর্ষণীয় লাইন দিয়ে শুরু করবেন।
2. প্রোডাক্টের নাম ইংরেজিতে থাকলে সেটি সহজ, প্রাঞ্জল বাংলায় লিখবেন। বিবরণে সাইজ বা কাঠের ধরন থাকলে সেটি বুলেট পয়েন্টে সঠিকভাবে উল্লেখ করবেন। দাম দেওয়া থাকলে সুন্দরভাবে উল্লেখ করবেন, না থাকলে মনগড়া দাম লিখবেন না।
3. প্রতিটি বুলেট পয়েন্টে শুধুমাত্র `•` চিহ্ন ব্যবহার করবেন (কোনো `*` বা `-` বা `**` মার্কডাউন চিহ্ন ব্যবহার করবেন না)।
4. পোস্টের ভেতর স্বাভাবিকভাবে এই কথাগুলো অবশ্যই থাকতে হবে:
   - "নিজস্ব কারখানায় তৈরী"
   - "এজন্য দামে এবং মানে সেরা"
   - আমরা মূলত মেহগনি, আকাশী এবং সেগুন কাঠ দিয়ে ফার্নিচার বানাই
   - "হোয়াটসএপ নাম্বার: {WHATSAPP_NUMBER}"
   - "{WEBSITE_URL}"
5. বুলেট পয়েন্টের নিচে `(স্টক সীমিত)` বা এ ধরনের সংক্ষিপ্ত লাইন রাখবেন।
6. একদম শেষে ৪-৫টি পরিষ্কার হ্যাশট্যাগ দেবেন, যার প্রথমটি অবশ্যই `#Echoshopbd` হবে এবং বাকিগুলো প্রোডাক্ট ও ফার্নিচার সংশ্লিষ্ট বাংলা হ্যাশট্যাগ হবে।
7. পুরো পোস্টটি শুরু থেকে হ্যাশট্যাগ পর্যন্ত সম্পূর্ণ লিখবেন এবং কোথাও মাঝপথে অসম্পূর্ণ রাখবেন না।
"""

    api_url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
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
        res = requests.post(api_url, json=payload, timeout=40)
        if not res.ok:
            print(f"Gemini API HTTP {res.status_code}: {res.text}")
            res.raise_for_status()
        data = res.json()
        candidate = data["candidates"][0]
        finish_reason = candidate.get("finishReason", "")
        text = candidate["content"]["parts"][0]["text"].strip()

        # লেখা অসম্পূর্ণ বা মাঝপথে কেটে গেলে সেটি বাদ দেওয়া হবে
        if finish_reason != "STOP" or len(text) < 180:
            print(f"Gemini output incomplete (finishReason={finish_reason}, len={len(text)}), using fallback.")
            return None

        # মার্কডাউন চিহ্ন পরিষ্কার করা
        text = text.replace("**", "").replace("##", "").replace("__", "")
        return ensure_required_info(text)
    except Exception as e:
        print(f"Gemini API error (falling back to templates): {e}")
        return None


def ensure_required_info(caption):
    """কোনো বাধ্যতামূলক তথ্য বাদ পড়লে পরিচ্ছন্নভাবে যুক্ত করে"""
    lines_to_add = []
    if "নিজস্ব কারখানায়" not in caption and "নিজস্ব কারখানায়" not in caption:
        lines_to_add.append("• আমাদের প্রতিটি ফার্নিচার নিজস্ব কারখানায় তৈরী, এজন্য দামে এবং মানে সেরা।")
    if "মেহগনি" not in caption or "সেগুন" not in caption:
        lines_to_add.append("• আমরা মূলত মেহগনি, আকাশী এবং সেগুন কাঠ দিয়ে ফার্নিচার বানাই।")
    if WHATSAPP_NUMBER not in caption and WHATSAPP_NUMBER.replace("-", "") not in caption:
        lines_to_add.append(f"হোয়াটসএপ নাম্বার: {WHATSAPP_NUMBER}")
    if WEBSITE_URL not in caption:
        lines_to_add.append(f"বিস্তারিত জানতে ভিজিট করুন: {WEBSITE_URL}")

    if lines_to_add:
        caption = caption.strip() + "\n\n" + "\n".join(lines_to_add)
    return caption


def generate_fallback_caption(product, style_index):
    """Gemini API ব্যর্থ হলে রেফারেন্স স্টাইলের মতো ৭টি আলাদা পরিচ্ছন্ন ফরম্যাট ব্যবহার করবে"""
    name = clean_text(product.get("name", "সলিড কাঠের ফার্নিচার"))
    price_text = format_price(product)
    price_bullet = f"\n• বর্তমান মূল্য: {price_text}।" if price_text else ""

    templates = [
        f"""{name} ❤️। সম্পূর্ণ নিজস্ব কারখানায় দক্ষ মিস্ত্রি দিয়ে নিখুঁত ফিনিশিংয়ে বানানো।

ফার্নিচারের বিশেষত্ব:
• উন্নতমানের সলিড কাঠ দিয়ে তৈরী।
• ঝকঝকে ও মসৃণ ন্যাচারাল বার্নিশ ফিনিশিং।
• আমরা মূলত মেহগনি, আকাশী এবং সেগুন কাঠ দিয়ে ফার্নিচার বানাই।
• নিজস্ব কারখানায় তৈরী, এজন্য দামে এবং মানে সেরা।{price_bullet}
• সারাদেশে যত্নসহকারে হোম ডেলিভারি সুবিধা।

(স্টক সীমিত)

সরাসরি অর্ডার করতে বা বিস্তারিত জানতে যোগাযোগ করুন:
হোয়াটসএপ নাম্বার: {WHATSAPP_NUMBER}
বিস্তারিত জানতে ভিজিট করুন: {WEBSITE_URL}
#Echoshopbd #ফার্নিচার #কাঠেরফার্নিচার #হোমডেকোর""",

        f"""শোরুমের বাড়তি দাম ছাড়াই সরাসরি কারখানা থেকে নিন {name} ✨।

কেন আমাদের ফার্নিচারটি সেরা:
• নিজস্ব কারখানায় তৈরী, এজন্য দামে এবং মানে সেরা।
• আমরা মূলত মেহগনি, আকাশী এবং সেগুন কাঠ দিয়ে ফার্নিচার বানাই।
• দক্ষ কারিগরের হাতে তৈরি নিখুঁত ডিজাইন ও মসৃণ ফিনিশিং।{price_bullet}
• দীর্ঘ বছর নিশ্চিন্তে ব্যবহারের উপযোগী মজবুত কাঠামো।

(স্টক সীমিত)

সরাসরি অর্ডার করতে বা বিস্তারিত জানতে যোগাযোগ করুন:
হোয়াটসএপ নাম্বার: {WHATSAPP_NUMBER}
বিস্তারিত জানতে ভিজিট করুন: {WEBSITE_URL}
#Echoshopbd #কাঠেরফার্নিচার #ফার্নিচার #হোমডেকোর""",

        f"""আপনার ঘরের সৌন্দর্য ও আভিজাত্য বাড়াতে দারুণ একটি পছন্দ হতে পারে {name} ❤️।

যা যা পাচ্ছেন এই ফার্নিচারে:
• বাছাইকৃত টেকসই ও সলিড কাঠের নিশ্চয়তা।
• আকর্ষণীয় ন্যাচারাল বার্নিশ ও নিখুঁত কারুকাজ।
• আমরা মূলত মেহগনি, আকাশী এবং সেগুন কাঠ দিয়ে ফার্নিচার বানাই।
• নিজস্ব কারখানায় তৈরী, এজন্য দামে এবং মানে সেরা।{price_bullet}

(স্টক সীমিত)

অর্ডার করতে বা যেকোনো তথ্যের জন্য যোগাযোগ করুন:
হোয়াটসএপ নাম্বার: {WHATSAPP_NUMBER}
বিস্তারিত জানতে ভিজিট করুন: {WEBSITE_URL}
#Echoshopbd #হোমডেকোর #ফার্নিচার #কাঠেরফার্নিচার""",

        f"""বছরের পর বছর নিশ্চিন্তে ব্যবহারের জন্য খাঁটি কাঠের {name} 🪵।

মূল বৈশিষ্ট্যসমূহ:
• সম্পূর্ণ নিজস্ব কারখানায় তৈরী, এজন্য দামে এবং মানে সেরা।
• আমরা মূলত মেহগনি, আকাশী এবং সেগুন কাঠ দিয়ে ফার্নিচার বানাই।
• মজবুত গঠন ও দীর্ঘস্থায়ী প্রিমিয়াম ফিনিশিং।{price_bullet}
• দ্রুত ও নিরাপদ হোম ডেলিভারি ব্যবস্থা।

(স্টক সীমিত)

সরাসরি অর্ডার করতে বা বিস্তারিত জানতে যোগাযোগ করুন:
হোয়াটসএপ নাম্বার: {WHATSAPP_NUMBER}
বিস্তারিত জানতে ভিজিট করুন: {WEBSITE_URL}
#Echoshopbd #ফার্নিচার #কাঠেরফার্নিচার #হোমডেকোর""",

        f"""নতুন বাসা বা ঘর সাজাতে রুচিশীল ফার্নিচার খুঁজছেন? দেখে নিতে পারেন আমাদের {name} ❤️।

প্রোডাক্টের গুণাগুণ:
• অভিজ্ঞ মিস্ত্রির নিখুঁত হাতের কাজ ও মসৃণ বার্নিশ।
• আমরা মূলত মেহগনি, আকাশী এবং সেগুন কাঠ দিয়ে ফার্নিচার বানাই।
• নিজস্ব কারখানায় তৈরী, এজন্য দামে এবং মানে সেরা।{price_bullet}
• ঘরের যেকোনো পরিবেশের সাথে মানানসই আধুনিক ডিজাইন।

(স্টক সীমিত)

সরাসরি অর্ডার করতে বা বিস্তারিত জানতে যোগাযোগ করুন:
হোয়াটসএপ নাম্বার: {WHATSAPP_NUMBER}
বিস্তারিত জানতে ভিজিট করুন: {WEBSITE_URL}
#Echoshopbd #ফার্নিচার #হোমডেকোর #কাঠেরফার্নিচার""",

        f"""কাস্টমারদের পছন্দের তালিকায় থাকা আমাদের চমৎকার {name} এখন স্টকে রয়েছে ✨।

যে কারণে এটি সবার প্রথম পছন্দ:
• উন্নতমানের সলিড কাঠে তৈরি মজবুত ও টেকসই ফার্নিচার।
• নিজস্ব কারখানায় তৈরী, এজন্য দামে এবং মানে সেরা।
• আমরা মূলত মেহগনি, আকাশী এবং সেগুন কাঠ দিয়ে ফার্নিচার বানাই।{price_bullet}
• অর্ডার করার পর যত্নসহকারে সারাদেশে হোম ডেলিভারি।

(স্টক সীমিত)

সরাসরি অর্ডার করতে বা বিস্তারিত জানতে যোগাযোগ করুন:
হোয়াটসএপ নাম্বার: {WHATSAPP_NUMBER}
বিস্তারিত জানতে ভিজিট করুন: {WEBSITE_URL}
#Echoshopbd #কাঠেরফার্নিচার #ফার্নিচার #হোমডেকোর""",

        f"""নিখুঁত বার্নিশ ফিনিশিং আর মজবুত কাঠের সমন্বয়ে তৈরি {name} ❤️।

এক নজরে বিস্তারিত:
• দক্ষ কারিগর দ্বারা নিজস্ব কারখানায় তৈরী, এজন্য দামে এবং মানে সেরা।
• আমরা মূলত মেহগনি, আকাশী এবং সেগুন কাঠ দিয়ে ফার্নিচার বানাই।
• ঝকঝকে ন্যাচারাল ফিনিশিং ও দীর্ঘস্থায়ী ব্যবহারের নিশ্চয়তা।{price_bullet}
• সারাদেশে নিরাপদ ডেলিভারি সুবিধা।

(স্টক সীমিত)

সরাসরি অর্ডার করতে বা বিস্তারিত জানতে যোগাযোগ করুন:
হোয়াটসএপ নাম্বার: {WHATSAPP_NUMBER}
বিস্তারিত জানতে ভিজিট করুন: {WEBSITE_URL}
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
        response.raise_for_status()
        return response.json()
    except Exception as e:
        print(f"Direct image upload failed ({e}), trying via image URL...")
        payload = {
            "url": image_url,
            "caption": caption,
            "access_token": FB_ACCESS_TOKEN,
        }
        response = requests.post(fb_url, data=payload, timeout=45)
        response.raise_for_status()
        return response.json()


def main():
    print("ইনস্টক প্রোডাক্ট খোঁজা হচ্ছে...")
    products = fetch_all_instock_products()

    if not products:
        print("কোনো ইনস্টক প্রোডাক্ট পাওয়া যায়নি।")
        return

    print(f"মোট ইনস্টক প্রোডাক্ট পাওয়া গেছে: {len(products)} টি")

    posted_ids = load_posted_ids()
    available_products = [p for p in products if p["id"] not in posted_ids]

    if not available_products:
        print("সব ইনস্টক প্রোডাক্ট পোস্ট হয়ে গেছে। নতুন চক্র শুরু হচ্ছে।")
        posted_ids = []
        available_products = products

    product = random.choice(available_products)
    image_url = product["images"][0]["src"]

    style_index = (datetime.now(timezone.utc).hour + len(posted_ids)) % 7

    caption = generate_caption_with_gemini(product, style_index)
    if not caption:
        caption = generate_fallback_caption(product, style_index)

    print("\n--- নির্বাচিত প্রোডাক্ট ---")
    print("নাম:", clean_text(product.get("name", "")))
    print("ছবি:", image_url)
    print("\n--- তৈরি করা পোস্ট ---\n")
    print(caption)

    if FB_PAGE_ID and FB_ACCESS_TOKEN:
        result = post_photo_to_facebook(image_url, caption)
        print("\nফেসবুক পোস্ট সফল হয়েছে:", result)
        posted_ids.append(product["id"])
        save_posted_ids(posted_ids)
    else:
        print("\nসতর্কতা: FB_PAGE_ID বা FB_ACCESS_TOKEN পাওয়া যায়নি, তাই পোস্ট করা হয়নি।")


if __name__ == "__main__":
    main()
