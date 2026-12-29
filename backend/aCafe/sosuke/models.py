# =========================================================================
# データベース操作が出来るファイル
# =======================================================================
# sosuke'smodels.py
# =======================================================================

from django.db import models

# ======================================================================= 
# 住人のモデル
# =======================================================================
class characters(models.Model):
    character_id = models.AutoField(primary_key=True)   #自動で1から始まるIDを振る
    name = models.CharField(max_length=20)              #キャラクターの名前   
    age = models.IntegerField()                         #キャラクターの年齢
    gender = models.IntegerField()                      #キャラクターの性別(0:男性, 1:女性, 2:その他)
    birthday = models.DateField()                       #キャラクターの誕生日
    height = models.IntegerField()                      #キャラクターの身長
    occupation = models.CharField(max_length=20)        #キャラクターの職業
    personality = models.CharField(max_length=1000)     #キャラクターの性格
    skill = models.CharField(max_length=1000)           #キャラクターのスキル
    speciality = models.CharField(max_length=1000)      #キャラクターの特技
    individuality = models.CharField(max_length=1000)   #キャラクターの個性
    background = models.CharField(max_length=1000)      #キャラクターの背景
    life = models.CharField(max_length=1000)            #キャラクターの生い立ち
    hobby = models.CharField(max_length=1000)           #キャラクターの趣味
    def __str__(self):
        return self.name

# ========================================================================
# 来談者(ユーザー)のモデル
# =========================================================================
class Users(models.Model):
    user_id = models.AutoField(primary_key=True)                #自動で1から始まるIDを振る
    anon_id = models.CharField(max_length=50)                   #匿名ID(別デバイスからのログインを識別するため)固定で36文字です
    name = models.CharField(max_length=20)                      #ユーザーの名前
    login_key = models.CharField(max_length=100, null=True, blank=True)                #合言葉(別デバイスからのログイン)
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self):
        return self.name


# ========================================================================
# チャットログのモデル
# ========================================================================
class ChatLog(models.Model):
    user = models.ForeignKey(Users, on_delete=models.CASCADE)
    role = models.CharField(max_length=20)  # "user" or "sosuke"
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)






# ========================================================================
# 情報提供書のモデル(下書きの作り方は info_sheet.py、PDFは sheet_pdf.py)
#   AIが会話から下書きを作り、本人が直して「手形」を押したものだけPDFにできる。
#   severity はAIには付けさせず、本人が選ぶ。
# ========================================================================
class InformationSheet(models.Model):
    STATUS_DRAFT = "draft"      # 下書き(直しているところ)
    STATUS_STAMPED = "stamped"  # 本人が確認して、クマが手形を押した
    STATUS_CHOICES = [
        (STATUS_DRAFT, "draft"),
        (STATUS_STAMPED, "stamped"),
    ]

    sheet_id = models.AutoField(primary_key=True)                       #自動で1から始まるIDを振る
    user_id = models.ForeignKey(Users, on_delete=models.CASCADE)        #ユーザーID（外部キー）
    severity = models.IntegerField(null=True, blank=True)               #本人が選んだ困り度(1~5で大きいほど困っている。選んでいなければnull)
    worries = models.TextField()                         #ユーザーの悩み
    sleepStatus = models.TextField()                     #ユーザーの睡眠状況
    appetiteStatus = models.TextField()                  #ユーザーの食欲状況
    functioning = models.TextField()                     #ユーザーの日常機能
    physicalSymptoms = models.TextField()                #ユーザーの身体的症状
    mentalSymptoms = models.TextField()                  #ユーザーの精神的症状
    consultationGoal = models.TextField()                #薬の相談
    duration = models.TextField()                         #ユーザーの症状開始からの期間
    mainComplaint = models.TextField()                   #ユーザーの主訴
    changesFromBefore = models.TextField()               #ユーザーの症状発生以前からの変化
    cues = models.TextField()                            #症状が発生するきっかけ
    timeZone = models.TextField()                        #症状が発生する時間帯
    suicidalIdeation = models.TextField()                #ユーザーの自殺念慮
    questions = models.TextField()                       #ユーザーからの質問
    supportNeeded = models.TextField()                   #ユーザーが次の診察で必要としている支援

    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    person_name = models.CharField(max_length=40, blank=True, default="")  #PDFに載せる名前(本人が書いたときだけ)
    # 元の発言 {項目名: [{"id", "date", "text", "hidden"}]}。hidden=True はPDFに載せない
    quotes = models.JSONField(default=dict, blank=True)
    # くまの読み取り(AIの解釈) [{"id", "text", "quote_ids", "include"}]。include=True だけPDFに載せる
    interpretations = models.JSONField(default=list, blank=True)
    # 店での過ごし方の集計(AIは使わない) {"days", "late_days", "drinks": [...]}
    activity = models.JSONField(default=dict, blank=True)
    include_activity = models.BooleanField(default=False)
    # 死にたい気持ちの欄をPDFに載せるか。null=まだ選んでいない
    include_suicidal = models.BooleanField(null=True, blank=True)
    crisis = models.BooleanField(default=False)          #希死念慮がうかがえたか(画面に相談窓口を出すため)
    made_by = models.CharField(max_length=10, default="ai")  # "ai" / "pickup"(AIにつながらず、発言を拾っただけ)
    truncated = models.BooleanField(default=False)       #会話が多くて古い分を読み切れなかったか
    period_from = models.DateField(null=True, blank=True)
    period_to = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    stamped_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.user_id} - {self.mainComplaint}"

# ========================================================================
# カウンターで頼んだドリンクのモデル(メニューの中身は drinks.py)
# ========================================================================
class DrinkOrder(models.Model):
    STATUS_BREWING = "brewing"  # マスターが淹れている途中
    STATUS_SERVED = "served"    # 出来上がって手元にある
    STATUS_CHOICES = [
        (STATUS_BREWING, "brewing"),
        (STATUS_SERVED, "served"),
    ]

    user = models.ForeignKey(Users, on_delete=models.CASCADE, related_name="drink_orders")
    drink_id = models.CharField(max_length=30)
    # 「やけに氷の多いお冷」だけで使う。True=ストローあり(聞いてほしい) / False=なし(聞かないでほしい)
    straw = models.BooleanField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=STATUS_BREWING)
    step = models.PositiveSmallIntegerField(default=0)  # いま何番目の工程か(0始まり)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    served_at = models.DateTimeField(null=True, blank=True)
    # 焚火に差し入れた時刻。1杯につき1回だけ置ける
    offered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.user_id} - {self.drink_id} ({self.status})"


# ========================================================================
# カウンター(聡介)との1往復の記録 + 採点
#   モデルに送った内容・生出力・自分が付けた点数/模範解答/ダメ出しをまとめて持つ。
#   ここから書き出したJSONLを次の学習に使う(採点→学習→新モデルで会話→採点…の周回)。
#   Ollama が答えたときだけ記録する(mock の返答は学習に使わない)。
# ========================================================================
class CounterTurn(models.Model):
    user = models.ForeignKey(Users, on_delete=models.CASCADE, related_name="counter_turns")
    model_name = models.CharField(max_length=100)       # どのモデルの返答か(sosuke-v5など)
    messages = models.JSONField()                       # モデルに送ったmessages(system・履歴・調べものメモ込み)
    user_message = models.TextField()                   # このターンの来談者の発言
    raw = models.TextField()                            # モデルの生出力(読み・検討・返答込み)
    reading = models.TextField(blank=True, default="")
    deliberation = models.TextField(blank=True, default="")
    reply = models.TextField(blank=True, default="")
    crisis = models.BooleanField(default=False)         # 希死念慮がうかがえたターンか
    drink_id = models.CharField(max_length=30, blank=True, default="")  # そのとき頼んでいたドリンク
    score = models.PositiveSmallIntegerField(null=True, blank=True)     # 1〜5。未採点はnull
    ideal = models.TextField(blank=True, default="")    # 模範解答(生出力と同じ三層の形で書く)
    comment = models.TextField(blank=True, default="")  # なぜダメか/なぜ良いか
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    rated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"{self.model_name} #{self.pk} score={self.score}"
