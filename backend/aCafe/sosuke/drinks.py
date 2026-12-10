"""
カウンターのドリンクメニュー。

考え方:
- ドリンクには「頼むと伝わる気持ち」がある(花言葉のようなもの)。
  意味は「今の状態」より「どう接してほしいか」寄りにして、焚火で同じ輪にいる人が
  相手の気持ちを自分から拾いに行けるようにする。
- 頼んだドリンクは、マスター(聡介)が目の前で淹れてくれる。淹れる工程(steps)が
  そのまま「話せる時間」になる。お客さんが1回話すか「待つ」を押すと工程が1つ進み、
  全部終わったら出来上がり。工程の数で、会話の長さを自分で選べる。
- 「やけに氷の多いお冷」は裏メニュー。意味は「消えてしまいたい」に限定する。
  マスターだけに伝わり、焚火では普通の「お冷や」にしか見えない。
  ストローの有無で「聞いてほしい / 聞かないでほしい」を選べる。
  どちらを選んでも、相談窓口の案内は必ず添える(聞かない ≠ 何もしない)。

フレーバーテキストはここ1か所で管理する。文章を変えたいときはここだけ直せばよい。
"""

# 頼んでから何時間のあいだ「手元にある一杯」とみなすか
DRINK_HOLD_HOURS = 3

ICE_WATER_ID = "icewater"

# 表示順 = メニューの並び順
DRINKS = [
    {
        "id": "coffee",
        "name": "ハンドドリップのコーヒー",
        "meaning": "一緒に休みましょう",
        "flavor": "コーヒーの木の花言葉は「一緒に休みましょう」。豆を挽く音から始まる、いちばん時間のかかる一杯。",
        "steps": ["豆を挽く", "お湯を沸かす", "粉を蒸らす", "ゆっくり注ぐ"],
    },
    {
        "id": "herbtea",
        "name": "ハーブティー",
        "meaning": "話を聞いてほしい",
        "flavor": "葉がひらくまで、少しだけ待つお茶。待っているあいだに、ぽつぽつと。",
        "steps": ["お湯を沸かす", "葉をポットに入れる", "葉がひらくのを待つ"],
    },
    {
        "id": "hotmilk",
        "name": "ホットミルク",
        "meaning": "そっとしておいてほしい。隣にいるだけでいい",
        "flavor": "小鍋でゆっくり温めるだけの、何も聞かない飲みもの。",
        "steps": ["ミルクを温める", "カップに注ぐ"],
    },
    {
        "id": "cocoa",
        "name": "ココア",
        "meaning": "甘えたい。やさしくされたい",
        "flavor": "粉を少しずつ練って、ミルクでのばす。手間のぶんだけ甘い。",
        "steps": ["ココアを練る", "ミルクでのばす", "カップに注ぐ"],
    },
    {
        "id": "lemonade",
        "name": "レモネード",
        "meaning": "ちょっといいことがあった",
        "flavor": "搾りたてのレモンに、はちみつをひとさじ。",
        "steps": ["レモンを搾る", "グラスに注ぐ"],
    },
    {
        "id": "creamsoda",
        "name": "クリームソーダ",
        "meaning": "誰かと笑いたい。気分を変えたい",
        "flavor": "しゅわしゅわの上に、まるいアイスをひとつ。",
        "steps": ["ソーダを注ぐ", "アイスを浮かべる"],
    },
    {
        "id": "water",
        "name": "お冷や",
        "meaning": "特になし",
        "flavor": "何も言わなくていい日の一杯。",
        "steps": [],
    },
]

SECRET_DRINKS = [
    {
        "id": ICE_WATER_ID,
        "name": "やけに氷の多いお冷",
        "meaning": "消えてしまいたい",
        "flavor": "グラスの中で鳴る氷の“カランカラン”という音は、彼女の悲鳴にも似ていた。",
        "note": "消えてしまいたい夜に。マスターだけに伝わります。焚火では、ふつうのお冷やに見えます。",
        "steps": [],
        # 焚火(ほかのお客さん)からは、この飲みものに見える
        "public_as": "water",
        "straw_choices": {
            "with": "ストローをさす(聞いてほしい)",
            "without": "ストローはいらない(聞かないでほしい)",
        },
    },
]

_ALL = {d["id"]: d for d in DRINKS + SECRET_DRINKS}

# 頼んだときのマスターのひとこと(なければ既定の文)
ORDER_LINES = {
    "coffee": "……コーヒーですね。少し時間がかかります。そのあいだ、よかったら。",
    "herbtea": "ハーブティーですね。葉がひらくまで、ゆっくりどうぞ。",
    "hotmilk": "ホットミルク。……はい。",
    "cocoa": "ココアですね。甘めにしておきます。",
    "lemonade": "レモネード。いいですね。",
    "creamsoda": "クリームソーダですね。すぐにできますよ。",
}
DEFAULT_ORDER_LINE = "かしこまりました。"

ICE_WATER_LINES = {
    True: "……(マスターは何も聞かずにグラスを置き、ストローをさした)\nどうぞ。僕はここにいます。話せるところからで、大丈夫ですよ。",
    False: "……(マスターは何も聞かずにグラスを置いた)\nどうぞ。何も聞きません。ただ、ここにいますね。",
}

SERVED_LINE = "お待たせしました。{name}です。\n焚火のほうも、気が向いたらどうぞ。持っていっても、ここで飲んでいってもいいですよ。"
WATER_LINE = "(マスターが静かにお冷やを置いた)"

# 「待つ」を押したときの様子(工程名を入れる)
WAIT_LINE = "……(マスターは黙って{step})"


def get_drink(drink_id):
    return _ALL.get(drink_id)


def is_secret(drink_id):
    return drink_id == ICE_WATER_ID


def public_drink(drink_id):
    """焚火にいるほかの人から見える飲みもの(裏メニューはふつうの飲みものに見せる)。"""
    drink = get_drink(drink_id)
    if drink is None:
        return None
    if drink.get("public_as"):
        drink = get_drink(drink["public_as"])
    return {"id": drink["id"], "name": drink["name"], "meaning": drink["meaning"]}


def menu():
    """メニューページ・カウンター用。裏メニューは別枠で返す。"""
    def item(d):
        out = {k: d[k] for k in ("id", "name", "meaning", "flavor")}
        out["steps"] = len(d["steps"])
        for key in ("note", "straw_choices"):
            if key in d:
                out[key] = d[key]
        return out

    return {"drinks": [item(d) for d in DRINKS], "secret": [item(d) for d in SECRET_DRINKS]}


def order_line(drink_id, straw=None):
    if is_secret(drink_id):
        return ICE_WATER_LINES[bool(straw)]
    if drink_id == "water":
        return WATER_LINE
    return ORDER_LINES.get(drink_id, DEFAULT_ORDER_LINE)


def served_line(drink_id):
    return SERVED_LINE.format(name=get_drink(drink_id)["name"])


def wait_line(step_name):
    return WAIT_LINE.format(step=step_name)


# --- AIへの指示 ---

BREWING_INSTRUCTION = (
    "お客さんは「{name}」を注文しました。このメニューには「{meaning}」という意味があり、"
    "お客さんはそれを知ったうえで選んでいます。いまマスターは「{step}」をしているところです。"
    "手を動かしながら、短く、相手のペースで返事をしてください。"
    "注文の意味を言い当てたり、問い詰めたりはしないでください。"
)

ICE_WATER_INSTRUCTIONS = {
    True: (
        "お客さんは裏メニューの「やけに氷の多いお冷」にストローをさして頼みました。"
        "これは「消えてしまいたい。聞いてほしい」という意味で、マスターにだけ伝わっています。"
        "急かさず、否定せず、まず受け止めて聴いてください。話を整理する手伝いはしても、"
        "励ましや助言を畳みかけないこと。話を切り上げたり、席を立つよう促したりしないこと。"
        "画面には相談窓口の案内が出ています。人とつながれる窓口があることを、押しつけずに伝えてください。"
    ),
    False: (
        "お客さんは裏メニューの「やけに氷の多いお冷」をストローなしで頼みました。"
        "これは「消えてしまいたい。でも聞かないでほしい」という意味で、マスターにだけ伝わっています。"
        "理由や気持ちを質問しないでください。そばにいること、ここにいていいことだけを、短く静かに伝えてください。"
        "お客さんが自分から話しはじめたら、そのときは否定せずに受け止めてください。"
        "画面には相談窓口の案内が出ています。"
    ),
}


def ai_instruction(order):
    """いまの注文に合わせて、マスターへの指示文を返す。なければ空文字。"""
    if order is None:
        return ""
    if is_secret(order.drink_id):
        return ICE_WATER_INSTRUCTIONS[bool(order.straw)]
    if order.status != order.STATUS_BREWING:
        return ""
    drink = get_drink(order.drink_id)
    steps = drink["steps"]
    if not steps:
        return ""
    step = steps[min(order.step, len(steps) - 1)]
    return BREWING_INSTRUCTION.format(name=drink["name"], meaning=drink["meaning"], step=step)
