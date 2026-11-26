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
    no_tags = re.sub(r"<[^>]+>", " ", unescaped)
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
    return "আকর্ষণীয় মূল্যে"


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
            # নিশ্চিত করা হচ্ছে প্রোডাক্টটি সত্যিই ইনস্টক এবং এতে ছবি আছে
            if p.get("is_in_stock") is True and p.get("images"):
                image_src = p["images"][0].get("src", "").strip()
                if image_src:
                    instock_products.append(p)

        if len(items) < 50:
            break
        page += 1

    return instock_products


def generate_caption_with_gemini(product, style_index):
    """Gemini API ব্যবহার করে মানুষের মতো আলাদা আলাদা ভঙ্গিতে বিক্রয়যোগ্য বাংলা পোস্ট তৈরি করে"""
    if not GEMINI_API_KEY:
        return None

    name = clean_text(product.get("name", ""))
    price_text = format_price(product)
    short_desc = clean_text(product.get("short_description", ""))
    full_desc = clean_text(product.get("description", ""))[:1200]
    categories = ", ".join(clean_text(c.get("name", "")) for c in product.get("categories", []))

    styles = [
        "ঘরের সৌন্দর্য ও আভিজাত্য নিয়ে আন্তরিক গল্পের ভঙ্গিতে লিখুন। শুরুতে স্বাভাবিক ভঙ্গিতে 'আসসালামু আলাইকুম' দিতে পারেন।",
        "দীর্ঘস্থায়ী মজবুত কাঠের ফার্নিচার কেনার সঠিক সিদ্ধান্ত হিসেবে বন্ধুর মতো পরামর্শ দেওয়ার ভঙ্গিতে লিখুন।",
        "নতুন বাসা বা সংসার সাজানোর সুন্দর অনুভূতিকে কেন্দ্র করে আবেগপূর্ণ কিন্তু স্বাভাবিক ভাষায় লিখুন।",
        "শোরুমের বাড়তি দাম এড়িয়ে সরাসরি নিজস্ব কারখানা থেকে ফার্নিচার নেওয়ার সুবিধা তুলে ধরে লিখুন।",
        "কাঠের নিখুঁত কারুকাজ, ফিনিশিং এবং দৈনন্দিন ব্যবহারের আরামের দিকটি তুলে ধরে সংক্ষিপ্ত ও আকর্ষণীয়ভাবে লিখুন।",
        "সরাসরি প্রোডাক্টের মূল বৈশিষ্ট্য ও সাইজ সহজ বাংলায় পয়েন্ট আকারে সাজিয়ে বাস্তবসম্মত ভাষায় লিখুন।",
        "কাস্টমারদের পছন্দের ও ভরসার ফার্নিচার হিসেবে খুব সহজ, সাবলীল এবং ঘরোয়া বাংলায় লিখুন।",
    ]
    chosen_style = styles[style_index % len(styles)]

    prompt = f"""
আপনি বাংলাদেশের একজন অভিজ্ঞ ফার্নিচার বিক্রেতা ও কনটেন্ট লেখক। নিচের প্রোডাক্টের তথ্য পড়ে ফেসবুকের জন্য একটি দারুণ, স্বাভাবিক ও মানুষের মতো বাংলা পোস্ট লিখে দিন।

প্রোডাক্টের তথ্য:
- নাম: {name}
- ক্যাটাগরি: {categories}
- দাম: {price_text}
- সংক্ষিপ্ত বিবরণ: {short_desc}
- বিস্তারিত তথ্য: {full_desc}

লেখার স্টাইল:
{chosen_style}

অবশ্যই মানতে হবে এমন নিয়মসমূহ:
1. প্রোডাক্টের নাম ইংরেজিতে থাকলে সেটি সহজ ও সুন্দর বাংলায় বুঝিয়ে লিখবেন (সাইজ ও কাঠের ধরন তথ্য অনুযায়ী ঠিক রাখবেন)।
2. ভাষা হবে একদম মানুষের মতো, আন্তরিক এবং পড়তে ভালো লাগে এমন, যাতে পড়ে মানুষের ফার্নিচারটি কেনার ইচ্ছা জাগে।
3. কোনো রোবোটিক বা বিজ্ঞাপনী কঠিন ভাষা, লম্বা ড্যাশ (—) বা "এটা কি শুধুই..., নাকি...?" ধরনের বাক্য ব্যবহার করবেন না।
4. পোস্টের ভেতর স্বাভাবিকভাবে অবশ্যই উল্লেখ করবেন যে:
   - আমাদের ফার্নিচারগুলো "নিজস্ব কারখানায় তৈরী" এবং "এজন্য দামে এবং মানে সেরা"।
   - আমরা মূলত মেহগনি, আকাশী এবং সেগুন কাঠ দিয়ে ফার্নিচার বানাই।
   - অর্ডার বা যেকোনো তথ্যের জন্য "হোয়াটসএপ নাম্বার 01911-447061"।
   - বিস্তারিত জানার জন্য ওয়েবসাইট লিংক "{WEBSITE_URL}"।
5. পোস্ট খুব বেশি লম্বা করবেন না (৮ থেকে ১৪ লাইনের মধ্যে রাখুন)। পরিমিত ২-৪টি ইমোজি ব্যবহার করতে পারেন।
6. কোনো মার্কডাউন স্টার (** বা ##) ব্যবহার করবেন না। সরাসরি ফেসবুকে পোস্ট করার উপযোগী পরিষ্কার টেক্সট দিন।
"""

    api_url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.9,
            "maxOutputTokens": 700,
        },
    }

    try:
        res = requests.post(api_url, json=payload, timeout=30)
        res.raise_for_status()
        data = res.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
        # অপ্রয়োজনীয় মার্কডাউন বা লম্বা ড্যাশ থাকলে পরিষ্কার করা
        text = text.replace("**", "").replace("##", "").replace("—", ", ")
        return ensure_required_info(text)
    except Exception as e:
        print(f"Gemini API error (falling back to templates): {e}")
        return None


def ensure_required_info(caption):
    """কোনো বাধ্যতামূলক তথ্য বাদ পড়লে স্বয়ংক্রিয়ভাবে শেষে যুক্ত করে"""
    additions = []
    if "নিজস্ব কারখানায়" not in caption and "নিজস্ব কারখানায়" not in caption:
        additions.append("আমাদের প্রতিটি ফার্নিচার নিজস্ব কারখানায় তৈরী, এজন্য দামে এবং মানে সেরা।")
    if WHATSAPP_NUMBER not in caption:
        additions.append(f"অর্ডার বা তথ্যের জন্য হোয়াটসএপ নাম্বার: {WHATSAPP_NUMBER}")
    if WEBSITE_URL not in caption:
        additions.append(f"বিস্তারিত জানতে ভিজিট করুন: {WEBSITE_URL}")

    if additions:
        caption = caption.strip() + "\n\n" + "\n".join(additions)
    return caption


def generate_fallback_caption(product, style_index):
    """Gemini API না থাকলে বা ব্যর্থ হলে ৭টি ভিন্ন স্বাভাবিক বাংলা ফরম্যাট ব্যবহার করবে"""
    name = clean_text(product.get("name", "সলিড কাঠের ফার্নিচার"))
    price_text = format_price(product)
    desc = clean_text(product.get("short_description") or product.get("description", ""))
    short_lines = "\n".join(desc.splitlines()[:3]) if desc else "নিখুঁত কারুকাজ ও মজবুত ফিনিশিংয়ে তৈরি।"

    templates = [
        f"""আসসালামু আলাইকুম। ঘরের সৌন্দর্য বাড়াতে ভালো মানের ফার্নিচার খুঁজছেন?
দেখে নিতে পারেন আমাদের এই {name}।

{short_lines}

আমরা মূলত মেহগনি, আকাশী এবং সেগুন কাঠ দিয়ে ফার্নিচার বানাই। প্রতিটি ফার্নিচার নিজস্ব কারখানায় তৈরী, এজন্য দামে এবং মানে সেরা।

মূল্য: {price_text}
হোয়াটসএপ নাম্বার: {WHATSAPP_NUMBER}
বিস্তারিত জানতে ভিজিট করুন: {WEBSITE_URL}""",

        f"""ভালো ফার্নিচার একবার কিনলে বছরের পর বছর নিশ্চিন্তে ব্যবহার করা যায়।
আপনার ঘরের জন্য চমৎকার একটি পছন্দ হতে পারে এই {name}।

{short_lines}

আমাদের সব ফার্নিচার নিজস্ব কারখানায় তৈরী। আমরা মেহগনি, আকাশী এবং সেগুন কাঠ দিয়ে প্রতিটি কাজ যত্ন নিয়ে করি, এজন্য দামে এবং মানে সেরা।

দাম: {price_text}
সরাসরি কথা বলতে হোয়াটসএপ নাম্বার: {WHATSAPP_NUMBER}
আরও ডিজাইন ও বিস্তারিত দেখতে: {WEBSITE_URL}""",

        f"""শোরুমের বাড়তি খরচের কারণে অনেকেই পছন্দের কাঠের ফার্নিচার কিনতে পারেন না। অথচ সরাসরি কারখানা থেকে নিলে একই মানের ফার্নিচার অনেক সাশ্রয়ী দামে পাওয়া যায়।

আমাদের এই {name} এখন স্টকে রয়েছে।
{short_lines}

মেহগনি, আকাশী এবং সেগুন কাঠ দিয়ে নিজস্ব কারখানায় তৈরী করি বলেই আমাদের ফার্নিচার দামে এবং মানে সেরা।

বর্তমান মূল্য: {price_text}
অর্ডার করতে হোয়াটসএপ নাম্বার: {WHATSAPP_NUMBER}
বিস্তারিত তথ্য পাবেন এখানে: {WEBSITE_URL}""",

        f"""নতুন বাসা সাজানো হোক বা পুরোনো ঘরকে নতুন লুক দেওয়া, মজবুত কাঠের ফার্নিচারের কোনো বিকল্প নেই।
আজকে দেখে নিন আমাদের {name}।

{short_lines}

আমরা মেহগনি, আকাশী এবং সেগুন কাঠ ব্যবহার করে নিজস্ব কারখানায় তৈরী করি। তাই মান নিয়ে কোনো আপস নেই, এজন্য দামে এবং মানে সেরা।

মূল্য: {price_text}
যোগাযোগ ও হোয়াটসএপ নাম্বার: {WHATSAPP_NUMBER}
বিস্তারিত জানতে ঘুরে আসুন: {WEBSITE_URL}""",

        f"""আসসালামু আলাইকুম। যারা খাঁটি কাঠের মজবুত ও রুচিশীল ফার্নিচার পছন্দ করেন, তাদের জন্য দারুণ একটি কালেকশন: {name}।

{short_lines}

মেহগনি, আকাশী এবং সেগুন কাঠের সব ফার্নিচার আমাদের নিজস্ব কারখানায় তৈরী। সরাসরি কারখানা থেকে পাবেন বলেই এজন্য দামে এবং মানে সেরা।

দাম: {price_text}
হোয়াটসএপ নাম্বার: {WHATSAPP_NUMBER}
বিস্তারিত দেখতে ওয়েবসাইট: {WEBSITE_URL}""",

        f"""একটি সুন্দর ফার্নিচার পুরো ঘরের পরিবেশ বদলে দিতে পারে।
আমাদের কাস্টমারদের পছন্দের তালিকায় থাকা এই {name} দেখতে পারেন।

{short_lines}

আমরা মূলত মেহগনি, আকাশী এবং সেগুন কাঠ দিয়ে ফার্নিচার বানাই। প্রতিটি পণ্য নিজস্ব কারখানায় তৈরী, এজন্য দামে এবং মানে সেরা।

মূল্য: {price_text}
অর্ডার বা যেকোনো প্রশ্নে হোয়াটসএপ নাম্বার: {WHATSAPP_NUMBER}
বিস্তারিত জানতে: {WEBSITE_URL}""",

        f"""টেকসই কাঠ, সুন্দর ডিজাইন আর সাধ্যের মধ্যে দাম, সব একসাথে চাইলে দেখে নিন {name}।

{short_lines}

নিজস্ব কারখানায় তৈরী মেহগনি, আকাশী এবং সেগুন কাঠের ফার্নিচার হওয়ায় এজন্য দামে এবং মানে সেরা।

দাম: {price_text}
হোয়াটসএপ নাম্বার: {WHATSAPP_NUMBER}
বিস্তারিত জানার জন্য ভিজিট করুন: {WEBSITE_URL}""",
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

    # সব ইনস্টক প্রোডাক্ট একবার করে পোস্ট হয়ে গেলে লিস্ট নতুন করে শুরু হবে
    if not available_products:
        print("সব ইনস্টক প্রোডাক্ট পোস্ট হয়ে গেছে। নতুন চক্র শুরু হচ্ছে।")
        posted_ids = []
        available_products = products

    product = random.choice(available_products)
    image_url = product["images"][0]["src"]

    # প্রতিটি পোস্টে ভিন্ন স্টাইল নিশ্চিত করা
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
